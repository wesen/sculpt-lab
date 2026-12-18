// The Genode entrypoint moves packet-stream data and delegates capabilities.
// Chromium's I/O runner owns delivery and ipcz callbacks.
#include "mojo/core/channel.h"

#include <atomic>
#include <deque>
#include <sys/stat.h>

#include "base/functional/bind.h"
#include "base/task/single_thread_task_runner.h"
#include "mojo/core/configuration.h"
#include "mojo/core/platform_handle_in_transit.h"
#include "mojo/public/cpp/platform/platform_channel_endpoint.h"
#include "transport/ipcz.h"

namespace mojo::core {

class GenodeChannel final : public Channel {
 public:
  GenodeChannel(Delegate* delegate, base::ScopedGenodeHandle endpoint,
                scoped_refptr<base::SingleThreadTaskRunner> runner)
      : Channel(delegate, HandlePolicy::kAcceptHandles,
                DispatchBufferPolicy::kUnmanaged),
        endpoint_(std::move(endpoint)),
        link_(endpoint_.get()->link),
        runner_(std::move(runner)) {
    CHECK(is_for_ipcz() && runner_ && !endpoint_.get()->dataspace.valid());
  }

  void Start() override {
    Genode::Mutex::Guard guard(link_.driver_mutex);
    CHECK(!link_.driver);
    link_.driver = this;
    link_.schedule();
  }

  void Write(MessagePtr message) override {
    {
      Genode::Mutex::Guard guard(mutex_);
      const size_t size = message->data_num_bytes();
      if (size > GetConfiguration().max_message_num_bytes - queued_bytes_) {
        overflow_ = true;
      } else {
        queued_bytes_ += size;
        queue_.push_back(std::move(message));
      }
    }
    link_.schedule();
  }

  void ShutDownImpl() override {
    Genode::Mutex::Guard guard(link_.driver_mutex);
    stopped_ = true;
    link_.driver = nullptr;
    if (leak_)
      std::ignore = endpoint_.release();
  }

  void LeakHandle() override { leak_ = true; }

  void Disconnect(Error error) {
    if (failed_.exchange(true))
      return;
    runner_->PostTask(FROM_HERE, base::BindOnce(
        &GenodeChannel::FailOnIO, base::WrapRefCounted(this), error));
  }

  void Pump() {
    if (stopped_ || failed_)
      return;
    auto& channel = link_.channel;
    try {
      channel.retire();
      for (const auto& bundle : link_.outgoing)
        ::Transport::require(!bundle.staged || bundle.serial >= channel.acked,
                             "peer acknowledged uncollected capabilities");
      while (channel.readable()) {
        ::Transport::Message frame;
        channel.receive(frame, [&](auto& message) { return Collect(message); });
        Append(frame);
      }
      while (channel.writable() && Pending())
        SendFragment();
      channel.wakeup();
    } catch (::Transport::Failed const&) {
      Disconnect(Error::kReceivedMalformedData);
    }
  }

 private:
  struct Received {
    std::vector<char> bytes;
    std::vector<PlatformHandle> handles;
    size_t expected = 0;
  };

  bool Collect(::Transport::Message& frame) {
    const auto& h = frame.wire.header;
    auto& slot = link_.incoming[h.serial % ::Transport::WINDOW];
    if (link_.broker && slot.staged != h.count)
      return false;
    for (unsigned i = 0; i < h.count; ++i) {
      auto cap = link_.broker ? slot.take(h.serial, i)
                              : link_.session.take(h.serial, i);
      if (!cap.valid() || !link_.session.describe(cap).size)
        return false;
      frame.caps[i] = cap;
    }
    return true;
  }

  // One ipcz message may span multiple bounded packet-stream slots. Its
  // header already supplies the total length. Only the first slot carries
  // capabilities. Grow from bytes actually received, never from a length
  // taken on trust from a remote process.
  void Append(const ::Transport::Message& frame) {
    const auto& h = frame.wire.header;
    const auto* bytes = frame.wire.data;
    if (pending_.bytes.empty()) {
      Message::IpczHeader header;
      ::Transport::require(h.length >= sizeof(header), "short ipcz header");
      Genode::memcpy(&header, bytes, sizeof(header));
      ::Transport::require(header.num_handles == h.count &&
                            header.size >= sizeof(header) &&
                            header.num_bytes >= header.size &&
                            header.num_bytes <= GetConfiguration().max_message_num_bytes,
                            "invalid ipcz header");
      pending_.expected = header.num_bytes;
      for (unsigned i = 0; i < h.count; ++i)
        pending_.handles.emplace_back(base::ScopedGenodeHandle(
            new base::GenodeHandle{link_, frame.caps[i]}));
    } else {
      ::Transport::require(!h.count, "unexpected continuation handles");
    }
    ::Transport::require(h.length && h.length <= pending_.expected - pending_.bytes.size(),
                         "invalid ipcz fragment extent");
    pending_.bytes.insert(pending_.bytes.end(), bytes, bytes + h.length);
    if (pending_.bytes.size() != pending_.expected)
      return;
    {
      Genode::Mutex::Guard guard(mutex_);
      ::Transport::require(pending_.expected <=
                               GetConfiguration().max_message_num_bytes - posted_bytes_,
                           "input queue limit");
      posted_bytes_ += pending_.expected;
    }
    runner_->PostTask(FROM_HERE, base::BindOnce(
        &GenodeChannel::Dispatch, base::WrapRefCounted(this), std::move(pending_)));
    pending_ = {};
  }

  void FailOnIO(Error error) {
    if (!stopped_)
      OnError(error);
  }

  void Dispatch(Received frame) {
    {
      Genode::Mutex::Guard guard(mutex_);
      posted_bytes_ -= frame.expected;
    }
    if (stopped_ || failed_)
      return;
    received_ = std::move(frame.handles);
    size_t used = 0;
    auto result = TryDispatchMessage(base::make_span(frame.bytes), &used);
    if (result != DispatchResult::kOK || used != frame.expected || !received_.empty())
      Disconnect(Error::kReceivedMalformedData);
  }

  bool GetReadPlatformHandlesForIpcz(
      size_t count, std::vector<PlatformHandle>& handles) override {
    if (received_.size() != count)
      return false;
    handles.swap(received_);
    return true;
  }

  bool GetReadPlatformHandles(const void*, size_t, size_t, const void*, size_t,
                              std::vector<PlatformHandle>*, bool*) override {
    return false;
  }

  bool Pending() {
    if (sending_)
      return true;
    Genode::Mutex::Guard guard(mutex_);
    ::Transport::require(!overflow_, "output queue limit");
    if (queue_.empty())
      return false;
    sending_ = std::move(queue_.front());
    queue_.pop_front();
    queued_bytes_ -= sending_->data_num_bytes();
    offset_ = 0;
    return true;
  }

  void SendFragment() {
    auto& channel = link_.channel;
    const size_t total = sending_->data_num_bytes();
    const size_t count = std::min(total - offset_, ::Transport::MAX_BYTES);
    ::Transport::Message frame;
    frame.wire.header = {channel.sent, static_cast<uint32_t>(count), 0};
    Genode::memcpy(frame.wire.data,
                   static_cast<const char*>(sending_->data()) + offset_, count);
    if (!offset_) {
      auto handles = sending_->TakeHandles();
      ::Transport::require(handles.size() <= ::Transport::MAX_HANDLES,
                           "too many ipcz attachments");
      frame.wire.header.count = handles.size();
      for (size_t i = 0; i < handles.size(); ++i) {
        auto attachment = handles[i].TakeHandle();
        if (attachment.is_valid_fd()) {
          struct stat file = {};
          const int rc = fstat(attachment.GetFD().get(), &file);
          Genode::error("Content rejected POSIX attachment, frame bytes=", total,
                        " index=", i, " stat=", rc, " size=", file.st_size);
        }
        auto handle = attachment.TakeGenode();
        ::Transport::require(handle.is_valid() && &handle.get()->link == &link_ &&
                             handle.get()->dataspace.valid(), "unsupported Mojo attachment");
        frame.caps[i] = handle.get()->dataspace;
      }
      if (!channel.sent || total > ::Transport::MAX_BYTES)
        Genode::log("Content ipcz send bytes=", total, " caps=", handles.size());
    }
    ::Transport::require(channel.send(frame, [&](uint64_t seq, unsigned i, auto cap) {
      if (!link_.broker)
        return link_.session.offer(seq, i, cap);
      return link_.outgoing[seq % ::Transport::WINDOW].stage(seq, i, cap);
    }), "packet backpressure changed while sending");
    offset_ += count;
    if (offset_ == total)
      sending_.reset();
  }

  base::ScopedGenodeHandle endpoint_;
  ::Transport::Link& link_;
  scoped_refptr<base::SingleThreadTaskRunner> runner_;
  Genode::Mutex mutex_;
  std::deque<MessagePtr> queue_;
  size_t queued_bytes_ = 0, posted_bytes_ = 0;
  bool overflow_ = false;
  std::atomic<bool> stopped_{false}, failed_{false}, leak_{false};
  MessagePtr sending_;
  size_t offset_ = 0;
  Received pending_;
  std::vector<PlatformHandle> received_;
};

scoped_refptr<Channel> CreateGenodeChannel(
    Channel::Delegate* delegate, PlatformChannelEndpoint endpoint,
    scoped_refptr<base::SingleThreadTaskRunner> io_task_runner) {
  auto handle = endpoint.TakePlatformHandle().TakeGenode();
  CHECK(handle.is_valid());
  return base::MakeRefCounted<GenodeChannel>(
      delegate, std::move(handle), std::move(io_task_runner));
}

}  // namespace mojo::core

namespace Transport {

static scoped_refptr<mojo::core::GenodeChannel> current(Link& link) {
  Genode::Mutex::Guard guard(link.driver_mutex);
  return link.driver;
}

void Link::pump() {
  if (auto channel = current(*this))
    channel->Pump();
}

void Link::disconnect() {
  if (auto channel = current(*this))
    channel->Disconnect(mojo::core::Channel::Error::kDisconnected);
}

}  // namespace Transport
