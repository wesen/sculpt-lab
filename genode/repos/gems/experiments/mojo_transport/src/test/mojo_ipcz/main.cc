/* Run the same Chromium code in two independently configured Genode PDs. */
#include <base/allocator_avl.h>
#include <base/attached_ram_dataspace.h>
#include <base/connection.h>
#include <base/heap.h>
#include <libc/component.h>
#include <packet_stream_rx/client.h>
#include <packet_stream_rx/rpc_object.h>
#include <packet_stream_tx/client.h>
#include <packet_stream_tx/rpc_object.h>
#include <root/component.h>

#include "probe.h"

namespace Transport {

struct Broker : Genode::Rpc_object<Ipcz_session>
{
	Genode::Env &env;
	Genode::Attached_ram_dataspace tx_ds { env.ram(), env.rm(), PAGE };
	Genode::Attached_ram_dataspace rx_ds { env.ram(), env.rm(), PAGE };
	Genode::Allocator_avl allocator;
	Packet_stream_tx::Rpc_object<Tx> requests { tx_ds.cap(), env.rm(), env.ep().rpc_ep() };
	Packet_stream_rx::Rpc_object<Rx> replies  { rx_ds.cap(), env.rm(), allocator,
	                                           env.ep().rpc_ep() };
	Genode::Signal_handler<Broker> initialize { env.ep(), *this, &Broker::start };
	Genode::Signal_handler<Broker> progress { env.ep(), *this, &Broker::pump };
	Link link { env, *this, true, progress, *replies.source(), *requests.sink() };
	Genode::Constructible<Ipcz_probe> probe { };
	bool requested = false, connected = false, finished = false, failed = false;

	Broker(Genode::Env &env, Genode::Allocator &heap) : env(env), allocator(&heap)
	{
		requests.sigh_packet_avail(progress);
		requests.sigh_ready_to_ack(progress);
		replies.sigh_ready_to_submit(progress);
		replies.sigh_ack_avail(progress);
	}

	Genode::Capability<Tx> tx() override { return requests.cap(); }
	Genode::Capability<Rx> rx() override { return replies.cap(); }

	void ready() override
	{
		if (requested) return;
		requested = true;
		Genode::Signal_transmitter(initialize).submit();
	}

	/* Creating the node can block in libc for randomness. The peer's
	   initial packet may signal progress during that wait. Keep those
	   signals separate and pump once when all setup has completed. */
	void start()
	{
		Libc::with_libc([&] {
			try {
				probe.construct(link);
				connected = true;
				link.schedule();
			} catch (Failed const &) {
				failed = true;
				env.parent().exit(1);
			}
		});
	}

	Region_info describe(Dataspace_capability cap) override
	{
		auto *region = link.lookup(cap);
		return region ? region->info : Region_info { };
	}

	bool offer(uint64_t seq, unsigned i, Dataspace_capability cap) override
	{
		auto const received = link.channel.received;
		if (!connected || failed || finished || seq < received || seq - received >= WINDOW ||
		    !link.lookup(cap)) return false;
		return link.incoming[seq % WINDOW].stage(seq, i, cap);
	}

	Dataspace_capability take(uint64_t seq, unsigned i) override
	{
		if (!connected || failed || finished ||
		    seq < link.channel.acked || seq >= link.channel.sent) return { };
		return link.outgoing[seq % WINDOW].take(seq, i);
	}

	void pump()
	{
		if (!connected || failed || finished) return;
		Libc::with_libc([&] {
			try {
				probe->pump();
			} catch (Failed const &) {
				failed = true;
				env.parent().exit(1);
			}
		});
	}

	bool finish() override
	{
		if (failed || finished || !probe.constructed() || !probe->done) return false;
		try { link.channel.retire(); }
		catch (Failed const &) { failed = true; return false; }
		for (unsigned i = 0; i < WINDOW; ++i)
			if (link.incoming[i].staged || link.outgoing[i].staged) return false;
		finished = link.idle();
		return finished;
	}

	~Broker()
	{
		Libc::with_libc([&] {
			if (!probe.constructed()) return;
			bool const open = probe->observer_status() == MOJO_RESULT_SHOULD_WAIT;
			link.disconnect();
			if (open && probe->observer_status() == MOJO_RESULT_FAILED_PRECONDITION)
				Genode::log("Mojo session disconnect closed the third pipe");
			else finished = false;
			probe.destruct();
		});
		if (finished && !link.driver)
			Genode::log("Mojo broker node shut down, allocated=", link.allocated,
			            " packets=", link.channel.acked, " replies=", link.channel.received);
		else
			Genode::error("Mojo broker teardown incomplete");
	}
};

struct Root : Genode::Root_component<Broker, Genode::Single_client>
{
	Genode::Env &env;

	Root(Genode::Env &env, Genode::Allocator &heap)
	: Root_component(env.ep(), heap), env(env)
	{
		env.parent().announce(env.ep().manage(*this));
	}

	Create_result _create_session(char const *) override
	{
		return *new (md_alloc()) Broker(env, *md_alloc());
	}
};

struct Peer : Genode::Connection<Ipcz_session>, Genode::Rpc_client<Ipcz_session>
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

	void ready() override { call<Rpc_ready>(); }
	bool finish() override { return call<Rpc_finish>(); }

	Region_info describe(Dataspace_capability cap) override
	{
		return call<Rpc_describe>(cap);
	}

	Genode::Allocator_avl allocator;
	Packet_stream_tx::Client<Tx> requests { tx(), _env.rm(), allocator };
	Packet_stream_rx::Client<Rx> replies  { rx(), _env.rm() };
	Link link;
	Genode::Constructible<Ipcz_probe> probe { };

	Peer(Genode::Env &env, Genode::Allocator &heap, Genode::Signal_context_capability progress)
	:
		Connection(env, Label(), Genode::Ram_quota { Session::RAM_QUOTA }, Args()),
		Rpc_client(Connection::cap()), allocator(&heap),
		link(env, *this, false, progress, *requests.source(), *replies.sink())
	{
		requests.sigh_ack_avail(progress);
		requests.sigh_ready_to_submit(progress);
		replies.sigh_packet_avail(progress);
		replies.sigh_ready_to_ack(progress);
		probe.construct(link);
		ready();
	}
};

struct Client
{
	Genode::Env &env;
	Genode::Signal_handler<Client> progress { env.ep(), *this, &Client::pump };
	Genode::Constructible<Peer> peer { };

	Client(Genode::Env &env, Genode::Allocator &heap) : env(env)
	{
		peer.construct(env, heap, progress);
	}

	void pump()
	{
		if (!peer.constructed()) return;
		Libc::with_libc([&] {
			try {
				peer->probe->pump();
				if (!peer->probe->done || !peer->link.idle()) return;
				require(peer->finish(), "broker has pending packets");
				peer->probe.destruct();
				require(!peer->link.driver, "channel still alive on peer");
				peer.destruct();
				Genode::log("Mojo peer node shut down, transport test passed");
				env.parent().exit(0);
			} catch (Failed const &) {
				env.parent().exit(1);
			}
		});
	}
};

}

void Libc::Component::construct(Libc::Env &env)
{
	static Genode::Sliced_heap heap(env.ram(), env.rm());
	bool broker = false;
	env.with_config([&] (Genode::Node const &config) {
		broker = config.attribute_value("broker", false);
	});
	Libc::with_libc([&] {
		if (broker) {
			static Transport::Root root(env, heap);
		} else {
			static Transport::Client client(env, heap);
		}
	});
}
