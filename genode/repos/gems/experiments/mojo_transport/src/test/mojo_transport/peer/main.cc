/* The peer receives and returns broker-issued capabilities over real RPC. */
#include <base/component.h>
#include <base/heap.h>
#include <base/connection.h>
#include <base/allocator_avl.h>
#include <base/attached_dataspace.h>
#include <packet_stream_tx/client.h>
#include <packet_stream_rx/client.h>
#include <transport/probe.h>

namespace Transport {

struct Peer : Genode::Connection<Session>, Genode::Rpc_client<Session>
{
	Genode::Capability<Tx> tx() override { return call<Rpc_tx>(); }
	Genode::Capability<Rx> rx() override { return call<Rpc_rx>(); }

	bool offer(uint64_t seq, unsigned i, Dataspace_capability cap) override
	{
		return call<Rpc_offer>(seq, i, cap);
	}

	Dataspace_capability take(uint64_t seq, unsigned i) override
	{
		return call<Rpc_take>(seq, i);
	}

	bool finish() override { return call<Rpc_finish>(); }

	Genode::Allocator_avl allocator;
	Packet_stream_tx::Client<Tx> requests { tx(), _env.rm(), allocator };
	Packet_stream_rx::Client<Rx> replies  { rx(), _env.rm() };
	Channel channel { *requests.source(), *replies.sink() };
	Genode::Constructible<Genode::Attached_dataspace> read_only { };
	Genode::Constructible<Genode::Attached_dataspace> shared { };

	Peer(Genode::Env &env, Genode::Allocator &heap, Genode::Signal_context_capability progress)
	:
		Connection(env, Label(), Genode::Ram_quota { Session::RAM_QUOTA }, Args()),
		Rpc_client(Connection::cap()), allocator(&heap)
	{
		requests.sigh_ack_avail(progress);
		requests.sigh_ready_to_submit(progress);
		replies.sigh_packet_avail(progress);
		replies.sigh_ready_to_ack(progress);
	}

	bool collect(Message &m)
	{
		auto const &h = m.wire.header;
		for (unsigned i = 0; i < h.count; ++i) {
			m.caps[i] = take(h.serial, i);
			if (!m.caps[i].valid()) return false;
		}
		return true;
	}

	void inspect(Message const &reply)
	{
		Probe::verify(reply, true);
		auto const &h = reply.wire.header;
		if (!h.serial) {
			require(h.count == 2, "expected a dataspace pair");
			read_only.construct(_env.rm(), reply.caps[0]);
			shared.construct(_env.rm(), reply.caps[1]);
			require(read_only->size() == PAGE && shared->size() == PAGE, "wrong extent");
			require(*read_only->local_addr<uint64_t const>() == Probe::INITIAL &&
			        *shared->local_addr<uint64_t>() == Probe::INITIAL, "wrong initial data");
			*shared->local_addr<uint64_t>() = Probe::UPDATED;
			Genode::log("peer mapped two dataspaces and wrote the shared object");
		} else if (h.serial == Probe::FIRST_TRANSFER) {
			require(h.count == 1 && reply.caps[0] == read_only->cap(), "wrong sealed object");
			Genode::Attached_dataspace fresh(_env.rm(), reply.caps[0]);
			require(*read_only->local_addr<uint64_t const>() == Probe::UPDATED &&
			        *fresh.local_addr<uint64_t const>() == Probe::UPDATED,
			        "owner update not visible");
			Genode::log("peer observed owner update on existing and fresh mappings");
		} else {
			require(!h.count, "unexpected reply attachment");
		}
	}

	bool pump()
	{
		channel.retire();
		while (channel.readable()) {
			Message reply;
			channel.receive(reply, [&] (Message &m) { return collect(m); });
			inspect(reply);
		}
		while (channel.writable() && channel.sent <= Probe::LAST) {
			Message request;
			Probe::fill(request, channel.sent, false);
			if (channel.sent == Probe::FIRST_TRANSFER) {
				if (!read_only.constructed()) break;
				request.wire.header.count = 2;
				request.caps[0] = read_only->cap();
				request.caps[1] = shared->cap();
			} else if (channel.sent == Probe::FIRST_TRANSFER + 1) {
				request.wire.header.count = 1;
				request.caps[0] = shared->cap();
			}
			require(channel.send(request, [&] (uint64_t seq, unsigned i, Dataspace_capability cap) {
				return offer(seq, i, cap);
			}), "request queue unexpectedly full");
		}
		channel.wakeup();
		if (channel.received != Probe::LAST + 1 || !channel.idle()) return false;
		require(finish(), "broker still has pending data");
		Genode::log("peer drained packets=", channel.acked, " replies=", channel.received);
		return true;
	}
};

struct Main
{
	Genode::Env &env;
	Genode::Heap heap { env.ram(), env.rm() };
	Genode::Signal_handler<Main> progress { env.ep(), *this, &Main::pump };
	Genode::Constructible<Peer> peer { };
	bool reopened = false;

	void open()
	{
		peer.construct(env, heap, progress);
		require(!peer->pump() && peer->channel.sent == WINDOW && !peer->channel.writable(),
		        "expected initial backpressure");
		Genode::log("peer reached backpressure after ", WINDOW, " messages");
	}

	void pump()
	{
		if (!peer.constructed()) return;
		try {
			if (!peer->pump()) return;
			peer.destruct();
			if (!reopened) {
				reopened = true;
				Genode::log("peer reopening a fresh session");
				open();
				return;
			}
			Genode::log("transport test passed");
			env.parent().exit(0);
		} catch (Failed const &) {
			peer.destruct();
			env.parent().exit(1);
		}
	}

	Main(Genode::Env &env) : env(env)
	{
		/* Exercise local bounds predicates without submitting invalid packets. */
		require(!Channel::valid({0, MAX_BYTES + 1, 0}, 0) &&
		        !Channel::valid({0, 0, MAX_HANDLES + 1}, 0) &&
		        !Channel::valid({1, 0, 0}, 0) &&
		        !Channel::fits({0, SLOT_BYTES}, PAGE) &&
		        !Channel::fits({-1, SLOT_BYTES}, PAGE) &&
		        !Channel::fits({PAGE - SLOT_BYTES + 1, SLOT_BYTES}, PAGE),
		        "invalid local bounds accepted");
		Genode::log("peer verified payload, handle, order and extent bounds");
		open();
	}
};

}

void Component::construct(Genode::Env &env) { static Transport::Main main(env); }
