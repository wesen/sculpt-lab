/* Genode provisioned the two protection domains. Content supplies the
   renderer command line and the Mojo invitation once the browser is ready. */
#include <base/allocator_avl.h>
#include <base/attached_ram_dataspace.h>
#include <base/connection.h>
#include <base/heap.h>
#include <base/thread.h>
#include <libc/component.h>
#include <packet_stream_rx/client.h>
#include <packet_stream_rx/rpc_object.h>
#include <packet_stream_tx/client.h>
#include <packet_stream_tx/rpc_object.h>
#include <root/component.h>
#include <transport/ipcz.h>

#include <limits.h>
#include <pthread.h>
#include <unistd.h>

#include "base/memory/platform_shared_memory_region.h"
#include "mojo/core/configuration.h"
#include "native_launch.h"

namespace Transport {

/* Keep the Genode entrypoint free to dispatch session calls and stream
   notifications while ContentMain owns the browser or renderer main loop. */
struct Worker
{
	Link &link;
	std::vector<std::string> args { };

	static void *run(void *data)
	{
		auto &worker = *static_cast<Worker *>(data);
		int const result = genode_renderer::Run(worker.link.broker, std::move(worker.args));
		Genode::log("ContentMain returned ", result);
		worker.link.env.parent().exit(result);
		return nullptr;
	}

	void start()
	{
		active_link = &link;
		pthread_t id;
		pthread_attr_t attr;
		require(!pthread_attr_init(&attr), "thread attributes");
		/* Same limit as libc's pthread_attr_setstacksize in pthread.cc. */
		require(!pthread_attr_setstacksize(&attr, Genode::Thread::stack_virtual_size() -
		                                           4 * PAGE), "ContentMain stack");
		require(!pthread_create(&id, &attr, run, this), "ContentMain thread");
		pthread_attr_destroy(&attr);
	}
};

struct Broker;
static Broker *broker = nullptr;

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
	Worker worker { link };
	Genode::Signal_context_capability launch { };
	Genode::Mutex args_mutex { };
	Genode::Constructible<Genode::Attached_ram_dataspace> args { };

	Broker(Genode::Env &env, Genode::Allocator &heap) : env(env), allocator(&heap)
	{
		requests.sigh_packet_avail(progress);
		requests.sigh_ready_to_ack(progress);
		replies.sigh_ready_to_submit(progress);
		replies.sigh_ack_avail(progress);
	}

	Genode::Capability<Tx> tx() override { return requests.cap(); }
	Genode::Capability<Rx> rx() override { return replies.cap(); }

	bool ready(int pid, Genode::Signal_context_capability signal) override
	{
		if (launch.valid() || !signal.valid() || pid != genode_renderer::kRendererPid)
			return false;
		launch = signal;
		Genode::Signal_transmitter(initialize).submit();
		return true;
	}

	void start()
	{
		Libc::with_libc([&] {
			broker = this;
			try { worker.start(); }
			catch (Failed const &) { env.parent().exit(1); }
		});
	}

	/* Exactly one launch. Serialize the generated argv strings in order,
	   prefixed with the number of payload bytes in the page-rounded grant. */
	bool launch_renderer(base::CommandLine const &command)
	{
		Genode::Mutex::Guard guard(args_mutex);
		if (args.constructed() || !launch.valid() || command.argv().empty()) return false;
		size_t bytes = 0;
		for (auto const &arg : command.argv()) {
			if (arg.size() >= ARG_MAX - bytes) return false;
			bytes += arg.size() + 1;
		}
		args.construct(env.ram(), env.rm(), bytes + sizeof(size_t));
		*args->local_addr<size_t>() = bytes;
		char *out = args->local_addr<char>() + sizeof(size_t);
		for (auto const &arg : command.argv()) {
			Genode::memcpy(out, arg.c_str(), arg.size() + 1);
			out += arg.size() + 1;
		}
		env.pd().seal_ram(args->cap());
		Genode::log("Content dispatching renderer argc=", command.argv().size(),
		            " bytes=", bytes);
		Genode::Signal_transmitter(launch).submit();
		return true;
	}

	Dataspace_capability launch_args() override
	{
		Genode::Mutex::Guard guard(args_mutex);
		if (args.constructed()) return args->cap();
		return { };
	}

	/* The broker holds the backing RAM for this one-document session.
	   Bound aggregate retention to the configured maximum Mojo message.
	   Capability equality identifies a grant in this PD. */
	using Mode = base::subtle::PlatformSharedMemoryRegion::Mode;
	struct Region {
		Genode::Ram_dataspace_capability cap;
		Region_info info;
		Region *next;
	};
	Genode::Heap heap { env.ram(), env.rm() };
	Genode::Mutex regions_mutex { };
	Region *regions = nullptr;
	size_t allocated = 0;

	Region *lookup(Dataspace_capability cap)
	{
		if (cap.valid())
			for (auto *item = regions; item; item = item->next)
				if (item->cap == cap) return item;
		return nullptr;
	}

	Region_info describe(Dataspace_capability cap) override
	{
		Genode::Mutex::Guard guard(regions_mutex);
		auto *region = lookup(cap);
		return region ? region->info : Region_info { };
	}

	Dataspace_capability allocate(Region_info info) override
	{
		Genode::Mutex::Guard guard(regions_mutex);
		const auto limit = mojo::core::GetConfiguration().max_message_num_bytes;
		if (!info.size || info.size > limit - allocated || !(info.high || info.low) ||
		    (info.mode != uint64_t(Mode::kWritable) && info.mode != uint64_t(Mode::kUnsafe)))
			return { };
		size_t const bytes = Genode::align_addr(info.size, Genode::AT_PAGE);
		if (bytes > limit - allocated) return { };
		Dataspace_capability result { };
		env.ram().try_alloc(bytes).with_result([&] (auto &a) {
			try { regions = new (heap) Region { a.cap, info, regions }; }
			catch (...) { return; }
			allocated += bytes;
			a.deallocate = false;
			result = a.cap;
		}, [] (auto) { });
		return result;
	}

	bool convert(Dataspace_capability cap, uint64_t mode) override
	{
		Genode::Mutex::Guard guard(regions_mutex);
		auto *region = lookup(cap);
		if (!region || region->info.mode != uint64_t(Mode::kWritable)) return false;
		if (mode == uint64_t(Mode::kReadOnly)) env.pd().seal_ram(region->cap);
		else if (mode != uint64_t(Mode::kUnsafe)) return false;
		region->info.mode = mode;
		return true;
	}

	bool offer(uint64_t seq, unsigned i, Dataspace_capability cap) override
	{
		auto const received = link.channel.received;
		if (!launch.valid() || seq < received || seq - received >= WINDOW ||
		    !describe(cap).size) return false;
		return link.incoming[seq % WINDOW].stage(seq, i, cap);
	}

	Dataspace_capability take(uint64_t seq, unsigned i) override
	{
		if (seq < link.channel.acked || seq >= link.channel.sent) return { };
		return link.outgoing[seq % WINDOW].take(seq, i);
	}

	void pump() { Libc::with_libc([&] { link.pump(); }); }
	bool finish() override { return link.channel.idle(); }
};

struct Root : Genode::Root_component<Broker, Genode::Single_client>
{
	Genode::Env &env;
	Genode::Constructible<Broker> session { };

	Root(Genode::Env &env, Genode::Allocator &heap)
	: Root_component(env.ep(), heap), env(env)
	{
		env.parent().announce(env.ep().manage(*this));
	}

	Create_result _create_session(char const *) override
	{
		if (session.constructed()) return Create_error::DENIED;
		session.construct(env, *md_alloc());
		return *session;
	}

	void _destroy_session(Broker &s) override
	{
		/* Keep the endpoint and allocations alive while outstanding I/O
		   tasks unwind. Genode reclaims all grants at PD teardown. */
		Libc::with_libc([&] { s.link.disconnect(); });
	}
};

struct Peer : Genode::Connection<Ipcz_session>, Genode::Rpc_client<Ipcz_session>
{
	Genode::Capability<Tx> tx() override { return call<Rpc_tx>(); }
	Genode::Capability<Rx> rx() override { return call<Rpc_rx>(); }

	bool offer(uint64_t seq, unsigned index, Dataspace_capability cap) override
	{
		return call<Rpc_offer>(seq, index, cap);
	}

	Dataspace_capability take(uint64_t seq, unsigned index) override
	{
		return call<Rpc_take>(seq, index);
	}

	bool ready(int pid, Genode::Signal_context_capability signal) override
	{
		return call<Rpc_ready>(pid, signal);
	}

	bool finish() override { return call<Rpc_finish>(); }
	Dataspace_capability launch_args() override { return call<Rpc_launch_args>(); }
	Region_info describe(Dataspace_capability cap) override { return call<Rpc_describe>(cap); }
	Dataspace_capability allocate(Region_info i) override { return call<Rpc_allocate>(i); }

	bool convert(Dataspace_capability cap, uint64_t mode) override
	{
		return call<Rpc_convert>(cap, mode);
	}

	Genode::Allocator_avl allocator;
	Packet_stream_tx::Client<Tx> requests { tx(), _env.rm(), allocator };
	Packet_stream_rx::Client<Rx> replies  { rx(), _env.rm() };
	Genode::Signal_handler<Peer> initialize { _env.ep(), *this, &Peer::start };
	Genode::Signal_handler<Peer> progress { _env.ep(), *this, &Peer::pump };
	Link link { _env, *this, false, progress, *requests.source(), *replies.sink() };
	Worker worker { link };
	bool started = false;

	Peer(Genode::Env &env, Genode::Allocator &heap)
	:
		Connection(env, Label(), Genode::Ram_quota { Session::RAM_QUOTA }, Args()),
		Rpc_client(Connection::cap()), allocator(&heap)
	{
		requests.sigh_ack_avail(progress);
		requests.sigh_ready_to_submit(progress);
		replies.sigh_packet_avail(progress);
		replies.sigh_ready_to_ack(progress);
		require(ready(getpid(), initialize), "renderer registration refused");
	}

	void start()
	{
		if (started) return;
		started = true;
		Libc::with_libc([&] {
			try {
				_env.rm().attach(launch_args(), { .writeable = false }).with_result(
					[&] (auto &a) {
						require(a.num_bytes >= sizeof(size_t), "missing argument length");
						auto const *in = reinterpret_cast<size_t const *>(a.ptr);
						size_t const n = *in;
						require(n > 0 && n <= ARG_MAX && n <= a.num_bytes - sizeof(size_t),
						        "invalid renderer argument length");
						char const *data = reinterpret_cast<char const *>(in + 1);
						size_t start = 0;
						for (size_t i = 0; i < n; ++i)
							if (!data[i]) {
								worker.args.emplace_back(data + start, i - start);
								start = i + 1;
							}
						require(start == n, "incomplete renderer argument");
					}, [] (auto) { require(false, "missing argument dataspace"); });
				worker.start();
			} catch (Failed const &) { _env.parent().exit(1); }
		});
	}

	void pump() { Libc::with_libc([&] { link.pump(); }); }
};

}  // namespace Transport

namespace genode_renderer {

base::Process Launch(base::CommandLine const &command)
{
	if (!Transport::broker || !Transport::broker->launch_renderer(command))
		return base::Process();
	return base::Process(kRendererPid);
}

mojo::PlatformChannelEndpoint Endpoint()
{
	auto *handle = new base::GenodeHandle { *Transport::active_link, { } };
	return mojo::PlatformChannelEndpoint(mojo::PlatformHandle(base::ScopedGenodeHandle(handle)));
}

}  // namespace genode_renderer

void Libc::Component::construct(Libc::Env &env)
{
	static Genode::Sliced_heap heap(env.ram(), env.rm());
	bool browser = false;
	env.with_config([&] (Genode::Node const &config) {
		browser = config.attribute_value("browser", false);
	});
	Libc::with_libc([&] {
		Genode::log("Content native endpoint pid=", getpid());
		if (browser) {
			static Transport::Root root(env, heap);
		} else {
			static Transport::Peer peer(env, heap);
		}
	});
}
