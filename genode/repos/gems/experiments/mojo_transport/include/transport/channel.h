/* One independent channel endpoint per peer, driven by Genode signals. */
#ifndef _TRANSPORT_CHANNEL_H_
#define _TRANSPORT_CHANNEL_H_

#include <transport/session.h>

namespace Transport {

	using Genode::size_t;
	using Genode::uint32_t;
	using Genode::Packet_descriptor;

	/* Genode::Packet_stream_base aligns the bulk area to 64 bytes. Use
	   one page per direction and equal-sized allocations to avoid holes. */
	static constexpr size_t METADATA = Genode::align_addr(
		sizeof(Policy::Submit_queue) + sizeof(Policy::Ack_queue), { .log2 = 6 });
	static constexpr size_t SLOT_BYTES = (PAGE - METADATA) / WINDOW;

	struct Header
	{
		uint64_t serial;
		uint32_t length;
		uint32_t count;
	};

	static constexpr size_t MAX_BYTES = SLOT_BYTES - sizeof(Header);

	struct Wire
	{
		Header header { };
		char   data[MAX_BYTES] { };
	};
	static_assert(sizeof(Wire) == SLOT_BYTES);

	struct Message
	{
		Wire                 wire { };
		Dataspace_capability caps[MAX_HANDLES] { };
	};

	/* At most one bundle per outstanding packet in each direction. Take the
	   references one at a time, in order, before acknowledging that packet. */
	struct Bundle
	{
		uint64_t serial = 0;
		unsigned staged = 0, taken = 0;
		Dataspace_capability caps[MAX_HANDLES] { };

		bool stage(uint64_t seq, unsigned index, Dataspace_capability cap)
		{
			if (!cap.valid() || index != staged || staged == MAX_HANDLES || taken)
				return false;
			if (staged && serial != seq) return false;
			serial = seq;
			caps[staged++] = cap;
			return true;
		}

		Dataspace_capability take(uint64_t seq, unsigned index)
		{
			if (seq != serial || index != taken || taken == staged) return { };
			auto const cap = caps[taken];
			caps[taken++] = { };
			if (taken == staged) taken = staged = 0;
			return cap;
		}
	};

	struct Failed { };

	inline void require(bool ok, char const *message)
	{
		if (ok) return;
		Genode::error("transport ", message);
		throw Failed();
	}

	struct Channel : Genode::Noncopyable
	{
		Tx::Source &out;
		Rx::Sink   &in;

		Channel(Tx::Source &out, Rx::Sink &in) : out(out), in(in)
		{
			require(out.constructed.ok() && out.bulk_buffer_size() >= WINDOW * sizeof(Wire),
			        "unexpected packet-stream layout");
		}

		uint64_t sent = 0, acked = 0, received = 0;
		Packet_descriptor pending[WINDOW] { };

		bool idle() const { return sent == acked; }
		bool writable() { return sent - acked < WINDOW && out.ready_to_submit(); }
		bool readable() { return in.packet_avail() && in.ready_to_ack(); }

		void wakeup() { out.wakeup(); in.wakeup(); }

		static bool valid(Header const &h, uint64_t serial)
		{
			return h.serial == serial && h.length <= MAX_BYTES && h.count <= MAX_HANDLES;
		}

		static bool fits(Packet_descriptor p, size_t mapped)
		{
			return p.size() == sizeof(Wire) && p.offset() >= Genode::off_t(METADATA)
			    && mapped >= sizeof(Wire) && size_t(p.offset()) <= mapped - sizeof(Wire);
		}

		void retire()
		{
			while (out.ack_avail()) {
				require(!idle(), "unexpected acknowledgement");
				auto const ack = out.try_get_acked_packet();
				auto const own = pending[acked % WINDOW];
				require(ack.offset() == own.offset() && ack.size() == own.size(),
				        "acknowledgement does not match the oldest packet");
				out.release_packet(own);
				++acked;
			}
		}

		/* Leave the message with its caller under backpressure. A failed
		   capability transfer aborts the session, never publishing a prefix. */
		bool send(Message const &message, auto const &stage)
		{
			if (!writable()) return false;
			auto const &h = message.wire.header;
			require(valid(h, sent), "invalid outbound header");
			for (unsigned i = 0; i < h.count; ++i)
				require(message.caps[i].valid() && stage(sent, i, message.caps[i]),
				        "could not stage attachment");

			auto const packet = out.alloc_packet(sizeof(Wire));
			char *dst = out.packet_content(packet);
			size_t const used = sizeof(Header) + h.length;
			Genode::memcpy(dst, &message.wire, used);
			Genode::bzero(dst + used, sizeof(Wire) - used);
			if (!out.try_submit_packet(packet)) {
				out.release_packet(packet);
				require(false, "submit queue changed during send");
			}
			pending[sent++ % WINDOW] = packet;
			return true;
		}

		/* The peer can mutate shared storage. Copy one bounded snapshot
		   before inspecting the header or delivering bytes to a consumer. */
		void receive(Message &message, auto const &collect)
		{
			auto const packet = in.try_get_packet();
			require(fits(packet, in.ds_size()) && in.packet_valid(packet),
			        "packet outside the receive buffer");
			Genode::memcpy(&message.wire, in.packet_content(packet), sizeof(Wire));
			require(valid(message.wire.header, received), "invalid inbound header");
			require(collect(message), "missing or mismatched attachments");
			require(in.try_ack_packet(packet), "ack queue changed during receive");
			++received;
		}
	};
}

#endif
