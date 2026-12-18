/* The broker owns the stream buffers and the transferable RAM objects. */
#include <base/component.h>
#include <base/heap.h>
#include <base/allocator_avl.h>
#include <base/attached_ram_dataspace.h>
#include <root/component.h>
#include <packet_stream_tx/rpc_object.h>
#include <packet_stream_rx/rpc_object.h>
#include <transport/probe.h>

namespace Transport {

struct Broker : Genode::Rpc_object<Session>
{
	Genode::Env &env;
	Genode::Attached_ram_dataspace tx_ds { env.ram(), env.rm(), PAGE };
	Genode::Attached_ram_dataspace rx_ds { env.ram(), env.rm(), PAGE };
	Genode::Attached_ram_dataspace sealed { env.ram(), env.rm(), PAGE };
	Genode::Attached_ram_dataspace shared { env.ram(), env.rm(), PAGE };

	Genode::Allocator_avl allocator;
	Packet_stream_tx::Rpc_object<Tx> requests { tx_ds.cap(), env.rm(), env.ep().rpc_ep() };
	Packet_stream_rx::Rpc_object<Rx> replies  { rx_ds.cap(), env.rm(), allocator,
	                                           env.ep().rpc_ep() };
	Channel channel { *replies.source(), *requests.sink() };
	Genode::Signal_handler<Broker> progress { env.ep(), *this, &Broker::pump };
	Bundle incoming[WINDOW] { }, outgoing[WINDOW] { };
	bool failed = false, finished = false;

	Broker(Genode::Env &env, Genode::Allocator &heap) : env(env), allocator(&heap)
	{
		requests.sigh_packet_avail(progress);
		requests.sigh_ready_to_ack(progress);
		replies.sigh_ready_to_submit(progress);
		replies.sigh_ack_avail(progress);
		*sealed.local_addr<uint64_t>() = Probe::INITIAL;
		*shared.local_addr<uint64_t>() = Probe::INITIAL;
		/* The owner keeps its existing writer mapping. */
		env.pd().seal_ram(sealed.cap());
		Genode::log("broker ready, slot=", SLOT_BYTES, " payload=", MAX_BYTES);
	}

	Genode::Capability<Tx> tx() override { return requests.cap(); }
	Genode::Capability<Rx> rx() override { return replies.cap(); }

	bool offer(uint64_t seq, unsigned i, Dataspace_capability cap) override
	{
		if (failed || finished || seq < channel.received || seq - channel.received >= WINDOW)
			return false;
		/* Accept only references to the two objects issued by this session.
		   Never call an RPC on an arbitrary object sent by the peer. */
		if (!(cap == sealed.cap() || cap == shared.cap())) return false;
		return incoming[seq % WINDOW].stage(seq, i, cap);
	}

	Dataspace_capability take(uint64_t seq, unsigned i) override
	{
		if (failed || finished || seq < channel.acked || seq >= channel.sent)
			return { };
		return outgoing[seq % WINDOW].take(seq, i);
	}

	bool collect(Message &m)
	{
		auto const &h = m.wire.header;
		Bundle &bundle = incoming[h.serial % WINDOW];
		if (bundle.staged != h.count) return false;
		for (unsigned i = 0; i < h.count; ++i) {
			m.caps[i] = bundle.take(h.serial, i);
			if (!m.caps[i].valid()) return false;
		}
		return true;
	}

	void respond(Message const &request)
	{
		Probe::verify(request, false);
		auto const &h = request.wire.header;
		Message reply;
		Probe::fill(reply, h.serial, true);
		if (h.serial == Probe::FIRST_TRANSFER) {
			require(h.count == 2 && request.caps[0] == sealed.cap()
			                     && request.caps[1] == shared.cap(), "wrong returned pair");
			require(*shared.local_addr<uint64_t>() == Probe::UPDATED, "peer write missing");
			*sealed.local_addr<uint64_t>() = Probe::UPDATED;
			reply.wire.header.count = 1;
			reply.caps[0] = sealed.cap();
			Genode::log("broker verified returned pair and peer write");
		} else if (h.serial == Probe::FIRST_TRANSFER + 1) {
			require(h.count == 1 && request.caps[0] == shared.cap(), "wrong returned handle");
		} else {
			require(!h.count, "unexpected attachment");
			if (!h.serial) {
				reply.wire.header.count = 2;
				reply.caps[0] = sealed.cap();
				reply.caps[1] = shared.cap();
			}
		}
		require(channel.send(reply, [&] (uint64_t seq, unsigned i, Dataspace_capability cap) {
			return outgoing[seq % WINDOW].stage(seq, i, cap);
		}), "reply queue unexpectedly full");
	}

	void pump()
	{
		if (failed || finished) return;
		try {
			channel.retire();
			for (auto const &bundle : outgoing)
				require(!bundle.staged || bundle.serial >= channel.acked,
				        "peer acknowledged uncollected attachments");
			while (channel.readable() && channel.writable()) {
				Message m;
				channel.receive(m, [&] (Message &msg) { return collect(msg); });
				respond(m);
			}
			channel.wakeup();
		} catch (Failed const &) { failed = true; }
	}

	bool finish() override
	{
		pump();
		if (failed || finished || !channel.idle() || channel.in.packet_avail()
		    || channel.received != Probe::LAST + 1 || channel.sent != channel.received)
			return false;
		for (unsigned i = 0; i < WINDOW; ++i)
			if (incoming[i].staged || outgoing[i].staged) return false;
		Genode::log("broker drained packets=", channel.acked, " staged=0");
		finished = true;
		return true;
	}
};

struct Root : Genode::Root_component<Broker, Genode::Single_client>
{
	Genode::Env &env;
	Root(Genode::Env &env, Genode::Allocator &heap)
	: Root_component(env.ep(), heap), env(env) { }

	void usage(char const *when)
	{
		auto const stats = env.pd().stats();
		Genode::log("broker ", when, " RAM=", stats.ram.used.value,
		            " caps=", stats.caps.used.value);
	}

	Create_result _create_session(char const *) override
	{
		usage("before open");
		return *new (md_alloc()) Broker(env, *md_alloc());
	}

	void _destroy_session(Broker &broker) override
	{
		bool const clean = broker.finished;
		usage("before close");
		Root_component::_destroy_session(broker);
		usage("after close");
		if (clean) Genode::log("broker released session and dataspaces");
		else Genode::error("transport session closed before draining");
	}
};

struct Main
{
	Genode::Sliced_heap heap;
	Root root;

	Main(Genode::Env &env) : heap(env.ram(), env.rm()), root(env, heap)
	{
		env.parent().announce(env.ep().manage(root));
	}
};

}

void Component::construct(Genode::Env &env) { static Transport::Main main(env); }
