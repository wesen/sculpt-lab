/* Native state for Chromium's ipcz channel and platform shared regions.
   One Genode entrypoint owns one broker/non-broker connection in this test. */
#ifndef _TRANSPORT_IPCZ_H_
#define _TRANSPORT_IPCZ_H_

#include <base/genode_handle.h>
#include <base/env.h>
#include <transport/channel.h>

namespace mojo::core { class GenodeChannel; }

namespace Transport {

struct Region_info
{
	uint64_t size = 0, high = 0, low = 0, mode = 0;
};

struct Ipcz_session : Session
{
	virtual Region_info describe(Dataspace_capability) = 0;
	virtual void ready() = 0;

	GENODE_RPC(Rpc_describe, Region_info, describe, Dataspace_capability);
	GENODE_RPC(Rpc_ready, void, ready);
	GENODE_RPC_INTERFACE_INHERIT(Session, Rpc_describe, Rpc_ready);
};

struct Link : Genode::Noncopyable
{
	Genode::Env &env;
	Ipcz_session &session;
	bool const broker;
	Genode::Signal_context_capability const progress;
	Channel channel;
	Bundle incoming[WINDOW] { }, outgoing[WINDOW] { };
	mojo::core::GenodeChannel *driver = nullptr;

	Link(Genode::Env &env, Ipcz_session &session, bool broker,
	     Genode::Signal_context_capability progress,
	     Tx::Source &source, Rx::Sink &sink)
	:
		env(env), session(session), broker(broker), progress(progress),
		channel(source, sink)
	{ }

	void schedule() { Genode::Signal_transmitter(progress).submit(); }
	void pump();
	void disconnect();
	bool idle() const;

	/* Exactly the primary ipcz link allocation (node_link_memory.cc),
	   one writable test page and one sealed test page. The owning PD
	   retains the dataspaces through both ipcz nodes' teardown. */
	struct Region
	{
		Genode::Ram_dataspace_capability cap { };
		Region_info info { };
	};
	Region regions[3] { };
	static constexpr size_t LIMIT = 128 * 1024 + 2 * PAGE;
	size_t allocated = 0;

	Region *lookup(Dataspace_capability cap)
	{
		if (cap.valid())
			for (auto &region : regions)
				if (region.cap == cap) return &region;
		return nullptr;
	}

	~Link()
	{
		for (auto &region : regions)
			if (region.cap.valid()) env.ram().free(region.cap, region.info.size);
	}
};

/* base::PlatformSharedMemoryMapper is process-global in this checkout. */
extern Link *active_link;

}

namespace base {

struct GenodeHandle {
  Transport::Link& link;
  Genode::Dataspace_capability dataspace;
};

}

#endif
