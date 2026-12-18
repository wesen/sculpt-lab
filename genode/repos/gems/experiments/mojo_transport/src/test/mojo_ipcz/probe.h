/* The application uses Chromium's public Mojo types for both directions. */
#ifndef _MOJO_IPCZ_PROBE_H_
#define _MOJO_IPCZ_PROBE_H_

#include "mojo/core/core_ipcz.h"
#include "mojo/core/ipcz_api.h"
#include "mojo/public/cpp/platform/platform_channel_endpoint.h"
#include "mojo/public/cpp/system/buffer.h"
#include "mojo/public/cpp/system/invitation.h"
#include "mojo/public/cpp/system/message_pipe.h"
#include "transport/ipcz.h"

namespace Transport {

struct Ipcz_probe
{
	using Access = mojo::SharedBufferHandle::AccessMode;
	using Buffer = mojo::ScopedSharedBufferHandle;
	using Mapping = mojo::ScopedSharedBufferMapping;

	Link &link;
	mojo::ScopedMessagePipeHandle data { }, control { }, observer { };
	Mapping writable { }, sealed { };
	bool received = false, done = false;

	static unsigned char &last_byte(Mapping &map)
	{
		require(bool(map), "buffer mapping failed");
		return static_cast<unsigned char *>(map.get())[PAGE - 1];
	}

	void write(char const *text, Buffer first, Buffer second)
	{
		require(first.is_valid() && second.is_valid(), "missing shared buffer handle");
		MojoHandle const handles[] { first.release().value(), second.release().value() };
		auto status = mojo::WriteMessageRaw(data.get(), text, strlen(text), handles,
		                                    2, MOJO_WRITE_MESSAGE_FLAG_NONE);
		require(status == MOJO_RESULT_OK, "Mojo write failed");
	}

	Ipcz_probe(Link &link) : link(link)
	{
		active_link = &link;
		require(mojo::core::InitializeIpczNodeForProcess({
		            .is_broker = link.broker, .use_local_shared_memory_allocation = true }),
		        "could not initialize Chromium ipcz node");
		MojoEmbedderSetSystemThunks(mojo::core::GetMojoIpczImpl());
		mojo::PlatformChannelEndpoint endpoint { mojo::PlatformHandle {
			base::ScopedGenodeHandle { new base::GenodeHandle { link, { } } } } };
		if (link.broker) {
			mojo::OutgoingInvitation invitation;
			data = invitation.AttachMessagePipe(uint64_t{0});
			control = invitation.AttachMessagePipe(uint64_t{1});
			observer = invitation.AttachMessagePipe(uint64_t{2});
			mojo::OutgoingInvitation::Send(std::move(invitation), base::kNullProcessHandle,
			                               std::move(endpoint));
			Genode::log("Mojo broker sent invitation with three message pipes");
			auto first = mojo::SharedBufferHandle::Create(PAGE);
			auto second = mojo::SharedBufferHandle::Create(PAGE);
			require(first && second, "Mojo shared buffer creation failed");
			writable = first->Map(PAGE);
			sealed = second->Map(PAGE);
			last_byte(writable) = 'A';
			last_byte(sealed) = 'B';
			write("broker request", first->Clone(Access::READ_WRITE),
			      second->Clone(Access::READ_ONLY));
		} else {
			auto invitation = mojo::IncomingInvitation::Accept(std::move(endpoint));
			require(invitation.is_valid(), "Mojo invitation failed");
			data = invitation.ExtractMessagePipe(uint64_t{0});
			control = invitation.ExtractMessagePipe(uint64_t{1});
			observer = invitation.ExtractMessagePipe(uint64_t{2});
			Genode::log("Mojo peer accepted invitation and extracted three pipes");
		}
		require(data && control && observer && link.driver, "missing pipe or Genode channel");
	}

	MojoResult observer_status()
	{
		std::vector<uint8_t> payload;
		std::vector<mojo::ScopedHandle> handles;
		return mojo::ReadMessageRaw(observer.get(), &payload, &handles,
		                            MOJO_READ_MESSAGE_FLAG_NONE);
	}

	void message(std::vector<uint8_t> const &payload, std::vector<mojo::ScopedHandle> &handles)
	{
		auto const text = link.broker ? "peer reply" : "broker request";
		require(payload.size() == strlen(text) && !memcmp(payload.data(), text, payload.size()),
		        "unexpected Mojo payload");
		require(handles.size() == 2, "expected both Mojo shared buffers");
		auto first = Buffer::From(std::move(handles[0]));
		auto second = Buffer::From(std::move(handles[1]));
		auto a = first->Map(PAGE);
		auto b = second->Map(PAGE);
		require(last_byte(b) == 'B' && !second->Clone(Access::READ_WRITE),
		        "read-only Mojo buffer failed its mode check");
		if (link.broker) {
			require(last_byte(a) == 'C' && last_byte(writable) == 'C',
			        "peer mutation not visible in both mappings");
			Genode::log("Mojo broker verified returned handles and peer mutation");
		} else {
			require(last_byte(a) == 'A', "wrong Mojo buffer content");
			last_byte(a) = 'C';
			write("peer reply", std::move(first), std::move(second));
			Genode::log("Mojo peer verified sealed page and updated writable page");
			data.reset();
		}
		received = true;
	}

	void pump()
	{
		link.pump();
		while (!done) {
			std::vector<uint8_t> payload;
			std::vector<mojo::ScopedHandle> handles;
			auto pipe = (link.broker || !received) ? data.get() : control.get();
			auto result = mojo::ReadMessageRaw(pipe, &payload, &handles,
			                                   MOJO_READ_MESSAGE_FLAG_NONE);
			if (result == MOJO_RESULT_SHOULD_WAIT) break;
			if (!received) {
				require(result == MOJO_RESULT_OK, "Mojo read failed");
				message(payload, handles);
				continue;
			}
			require(result == MOJO_RESULT_FAILED_PRECONDITION,
			        "missing Mojo peer disconnect");
			Genode::log("Mojo observed remote pipe close (FAILED_PRECONDITION)");
			data.reset();
			control.reset();
			done = true;
		}
	}

	~Ipcz_probe()
	{
		writable.reset();
		sealed.reset();
		data.reset();
		control.reset();
		/* Keep a pipe open through node shutdown. Its remote end must
		   observe a lost session, independent of any close parcel. */
		mojo::core::DestroyIpczNodeForProcess();
		observer.reset();
		active_link = nullptr;
	}
};

}

#endif
