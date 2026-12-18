// One real ipcz Channel per Genode entrypoint in the two-process guest.
#include "mojo/core/channel.h"

#include <deque>

#include "base/task/single_thread_task_runner.h"
#include "mojo/core/connection_params.h"
#include "mojo/core/platform_handle_in_transit.h"
#include "transport/ipcz.h"

namespace mojo::core {

class GenodeChannel final : public Channel {
 public:
  GenodeChannel(Delegate* delegate, HandlePolicy policy,
                base::ScopedGenodeHandle endpoint)
      : Channel(delegate, policy, DispatchBufferPolicy::kUnmanaged),
        endpoint_(std::move(endpoint)),
        link_(endpoint_.get()->link) {
    CHECK(is_for_ipcz());
    CHECK(!link_.driver && !endpoint_.get()->dataspace.valid());
  }

  void Start() override {
    link_.driver = this;
    // ipcz holds its transport lock during activation. Only notify the
    // delegate from the entrypoint's next signal dispatch.
    link_.schedule();
  }

  void Write(MessagePtr message) override {
    queue_.push_back(std::move(message));
    link_.schedule();
  }

  void ShutDownImpl() override {
    link_.driver = nullptr;
    if (leak_)
      std::ignore = endpoint_.release();
  }

  void LeakHandle() override { leak_ = true; }

  bool queued() const { return !queue_.empty(); }

  void Disconnect() {
    // The RPC session disappeared. The activity handler can drop the last
    // transport reference synchronously while notifying all open portals.
    auto keep_alive = base::WrapRefCounted(this);
    OnError(Error::kDisconnected);
  }

  void Pump() {
    // Dispatch may synchronously deactivate the transport.
    auto keep_alive = base::WrapRefCounted(this);
    auto& channel = link_.channel;
    try {
      channel.retire();
      for (auto& slot : link_.outgoing) {
        ::Transport::require(!slot.staged || slot.serial >= channel.acked,
                             "peer acknowledged before collecting capabilities");
      }
      while (link_.driver && channel.readable()) {
        ::Transport::Message message;
        channel.receive(message, [&](auto& m) { return Collect(m); });
        Dispatch(message);
      }
      while (link_.driver && !queue_.empty() && channel.writable()) {
        Send(*queue_.front());
        queue_.pop_front();
      }
      channel.wakeup();
    } catch (::Transport::Failed const&) {
      OnError(Error::kReceivedMalformedData);
      throw;
    }
  }

 private:
  bool Collect(::Transport::Message& message) {
    auto& h = message.wire.header;
    auto& bundle = link_.incoming[h.serial % ::Transport::WINDOW];
    if (link_.broker && bundle.staged != h.count)
      return false;
    for (unsigned i = 0; i < h.count; ++i) {
      auto cap = link_.broker ? bundle.take(h.serial, i)
                              : link_.session.take(h.serial, i);
      if (!cap.valid() || !link_.session.describe(cap).size)
        return false;
      message.caps[i] = cap;
    }
    return true;
  }

  void Dispatch(const ::Transport::Message& message) {
    const auto& h = message.wire.header;
    const auto* bytes = message.wire.data;
    // TryDispatchMessage expects a complete and aligned ipcz header.
    static_assert(offsetof(::Transport::Wire, data) % alignof(Message::IpczHeader) == 0);
    static_assert(alignof(::Transport::Wire) >= alignof(Message::IpczHeader));
    ::Transport::require(h.length >= sizeof(Message::IpczHeader), "short ipcz header");
    const auto& header = *reinterpret_cast<const Message::IpczHeader*>(bytes);
    ::Transport::require(header.num_bytes == h.length && header.num_handles == h.count,
                         "ipcz packet and channel header disagree");
    for (unsigned i = 0; i < h.count; ++i)
      received_.emplace_back(base::ScopedGenodeHandle(
          new base::GenodeHandle{link_, message.caps[i]}));
    size_t used = 0;
    const auto result = TryDispatchMessage(base::make_span(bytes, h.length), &used);
    ::Transport::require(result == DispatchResult::kOK && used == h.length &&
                         received_.empty(), "Mojo rejected an ipcz packet");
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
    return false;  // No legacy Mojo node on this channel.
  }

  void Send(Message& message) {
    auto& channel = link_.channel;
    auto handles = message.TakeHandles();
    const auto bytes = message.data_num_bytes();
    ::Transport::require(bytes <= ::Transport::MAX_BYTES &&
                         handles.size() <= ::Transport::MAX_HANDLES,
                         "ipcz packet outside this channel's limits");
    ::Transport::Message frame;
    frame.wire.header = {channel.sent, static_cast<uint32_t>(bytes),
                         static_cast<uint32_t>(handles.size())};
    Genode::memcpy(frame.wire.data, message.data(), bytes);
    for (size_t i = 0; i < handles.size(); ++i) {
      auto handle = handles[i].TakeHandle().TakeGenode();
      ::Transport::require(handle.is_valid() && &handle.get()->link == &link_ &&
                           handle.get()->dataspace.valid(),
                           "expected a local Genode dataspace");
      frame.caps[i] = handle.get()->dataspace;
    }
    ::Transport::require(channel.send(frame, [&](uint64_t seq, unsigned i, auto cap) {
      if (!link_.broker)
        return link_.session.offer(seq, i, cap);
      return link_.outgoing[seq % ::Transport::WINDOW].stage(seq, i, cap);
    }), "channel backpressure changed during send");
    Genode::log("Mojo ipcz tx seq=", frame.wire.header.serial,
                " bytes=", bytes, " caps=", handles.size());
  }

  base::ScopedGenodeHandle endpoint_;
  ::Transport::Link& link_;
  std::deque<MessagePtr> queue_;
  std::vector<PlatformHandle> received_;
  bool leak_ = false;
};

scoped_refptr<Channel> Channel::Create(
    Delegate* delegate, ConnectionParams params, HandlePolicy policy,
    scoped_refptr<base::SingleThreadTaskRunner> io_task_runner) {
  auto handle = params.TakeEndpoint().TakePlatformHandle().TakeGenode();
  CHECK(handle.is_valid());
  return base::MakeRefCounted<GenodeChannel>(delegate, policy, std::move(handle));
}

}  // namespace mojo::core

namespace Transport {

void Link::pump() {
  if (driver)
    driver->Pump();
}

void Link::disconnect() {
  if (driver)
    driver->Disconnect();
}

bool Link::idle() const {
  return driver && !driver->queued() && channel.idle() && !channel.in.packet_avail();
}

}  // namespace Transport
