/* Single renderer per browser in this process-launch experiment. */
#ifndef _GENODE_RENDERER_IPCZ_H_
#define _GENODE_RENDERER_IPCZ_H_

#include <base/env.h>
#include <base/genode_handle.h>
#include <base/mutex.h>
#include <transport/channel.h>

namespace mojo::core { class GenodeChannel; }

namespace Transport {

struct Region_info
{
	uint64_t size = 0, high = 0, low = 0, mode = 0;
};

/* Capabilities stay on the Genode RPC path. The sealed argument dataspace
   contains command-line strings only. */
struct Ipcz_session : Session
{
	virtual Region_info describe(Dataspace_capability) = 0;
	virtual Dataspace_capability allocate(Region_info) = 0;
	virtual bool convert(Dataspace_capability, uint64_t) = 0;
	virtual bool ready(int, Genode::Signal_context_capability) = 0;
	virtual Dataspace_capability launch_args() = 0;

	GENODE_RPC(Rpc_describe, Region_info, describe, Dataspace_capability);
	GENODE_RPC(Rpc_allocate, Dataspace_capability, allocate, Region_info);
	GENODE_RPC(Rpc_convert, bool, convert, Dataspace_capability, uint64_t);
	GENODE_RPC(Rpc_ready, bool, ready, int, Genode::Signal_context_capability);
	GENODE_RPC(Rpc_launch_args, Dataspace_capability, launch_args);
	GENODE_RPC_INTERFACE_INHERIT(Session, Rpc_describe, Rpc_allocate, Rpc_convert,
	                             Rpc_ready, Rpc_launch_args);
};

struct Link : Genode::Noncopyable
{
	Genode::Env &env;
	Ipcz_session &session;
	bool const broker;
	Genode::Signal_context_capability const progress;
	Channel channel;
	Bundle incoming[WINDOW] { }, outgoing[WINDOW] { };
	Genode::Mutex driver_mutex { };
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
};

extern Link *active_link;

}

namespace base {

struct GenodeHandle {
  Transport::Link& link;
  Genode::Dataspace_capability dataspace;
};

}

#endif
