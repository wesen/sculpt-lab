/*
 * Ordered data and a per-session capability channel on Genode/seL4.
 * The stream directions are named from the client's perspective.
 */
#ifndef _TRANSPORT_SESSION_H_
#define _TRANSPORT_SESSION_H_

#include <session/session.h>
#include <packet_stream_rx/packet_stream_rx.h>
#include <packet_stream_tx/packet_stream_tx.h>

namespace Transport {

	using Genode::Dataspace_capability;
	using Genode::uint64_t;

	/* Two outstanding messages expose ordering and backpressure. The
	   packet-stream ring also needs an unused slot to distinguish full. */
	static constexpr unsigned WINDOW = 2;
	using Policy = Genode::Packet_stream_policy<Genode::Packet_descriptor,
	                                            WINDOW + 1, WINDOW + 1, char>;
	using Tx = Packet_stream_tx::Channel<Policy>;
	using Rx = Packet_stream_rx::Channel<Policy>;

	/* The pinned Mojo driver sends a pair for a writable shared region. */
	static constexpr unsigned MAX_HANDLES = 2;
	static constexpr Genode::size_t PAGE = 1UL << Genode::AT_PAGE.log2;

	struct Session : Genode::Session
	{
		static char const *service_name() { return "Transport"; }

		/* The seL4 broker's cold open consumed 778240 - 733184 bytes
		   and 38 - 26 capabilities, including the first session setup. */
		static constexpr unsigned CAP_QUOTA = 12;
		static constexpr Genode::size_t RAM_QUOTA = 11 * PAGE;

		virtual Genode::Capability<Tx> tx() = 0;
		virtual Genode::Capability<Rx> rx() = 0;

		/* base-sel4/src/lib/base/ipc.cc permits one capability per RPC.
		   A sequence and an index bind that capability to a data packet. */
		virtual bool offer(uint64_t, unsigned, Dataspace_capability) = 0;
		virtual Dataspace_capability take(uint64_t, unsigned) = 0;
		virtual bool finish() = 0;

		GENODE_RPC(Rpc_tx, Genode::Capability<Tx>, tx);
		GENODE_RPC(Rpc_rx, Genode::Capability<Rx>, rx);
		GENODE_RPC(Rpc_offer, bool, offer, uint64_t, unsigned, Dataspace_capability);
		GENODE_RPC(Rpc_take, Dataspace_capability, take, uint64_t, unsigned);
		GENODE_RPC(Rpc_finish, bool, finish);
		GENODE_RPC_INTERFACE(Rpc_tx, Rpc_rx, Rpc_offer, Rpc_take, Rpc_finish);
	};
}

#endif
