/* Deterministic payloads for the two-PD test only. */
#ifndef _TRANSPORT_PROBE_H_
#define _TRANSPORT_PROBE_H_

#include <transport/channel.h>

namespace Transport::Probe {

	static constexpr uint64_t INITIAL = 0x123456789abcdef0ULL;
	static constexpr uint64_t UPDATED = ~INITIAL;

	/* Fill the two available slots, recycle them for capability transfers,
	   then send an empty final packet. Both queues must wrap. */
	static constexpr unsigned FIRST_TRANSFER = WINDOW;
	static constexpr unsigned LAST = 2 * WINDOW;
	static constexpr size_t LENGTHS[] = { 1, MAX_BYTES, MAX_BYTES - 1, sizeof(uint64_t), 0 };
	static_assert(sizeof(LENGTHS) / sizeof(*LENGTHS) == LAST + 1);

	inline char byte(uint64_t serial, unsigned i, bool reply)
	{
		return char((serial + i) ^ (reply ? 0xff : 0));
	}

	inline void fill(Message &m, uint64_t serial, bool reply)
	{
		require(serial <= LAST, "unexpected send after final message");
		m.wire.header = { serial, uint32_t(LENGTHS[serial]), 0 };
		for (unsigned i = 0; i < m.wire.header.length; ++i)
			m.wire.data[i] = byte(serial, i, reply);
	}

	inline void verify(Message const &m, bool reply)
	{
		auto const &h = m.wire.header;
		require(h.serial <= LAST && h.length == LENGTHS[h.serial], "wrong message size");
		for (unsigned i = 0; i < h.length; ++i)
			require(m.wire.data[i] == byte(h.serial, i, reply), "payload mismatch");
	}
}

#endif
