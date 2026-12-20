/*
 * \brief  Kernel-specific part of the PD-session interface
 * \author Stefan Kalkowski
 * \date   2017-06-13
 */

/*
 * Copyright (C) 2017 Genode Labs GmbH
 *
 * This file is part of the Genode OS framework, which is distributed
 * under the terms of the GNU Affero General Public License version 3.
 */

#include <pd_session_component.h>
#include <native_pd_component.h>

using namespace Core;


Native_pd_component::Upgrade_result Native_pd_component::upgrade_cap_slab()
{
	return _pd_session._pd.upgrade_slab(_pd_session._sliced_heap);
}


size_t Native_pd_component::avail_cap_slab()
{
	return _pd_session._pd.avail_slab();
}


Native_pd_component::Native_pd_component(Pd_session_component &pd, char const *)
:
	_pd_session(pd)
{
	_pd_session._ep.manage(this);
}


Native_pd_component::~Native_pd_component()
{
	_pd_session._ep.dissolve(this);
}

#ifdef FLEET_PAGE_ACTIVITY
Native_pd_component::Activity Native_pd_component::activity(addr_t cursor, bool reset)
{
	return _pd_session._pd.activity(cursor, reset);
}

Native_pd_component::Activity Platform_pd::activity(addr_t cursor, bool reset)
{
	using A = Native_pd_component::Activity;
	using D = Hw::Descriptor;
	A out { };
	auto const user = Hw::Mm::user();
	addr_t const end = user.base + user.size;
	constexpr size_t span = 512 * 4096;
	if (cursor >= end || (cursor & (span-1))) return out;

	Mutex::Guard guard(_mutex);
	bool changed = false;
	_table.obj([&] (Hw::Page_table &table) {
		table.visit_leaves(cursor, _table_alloc, [&] (size_t i, size_t unit, auto &entry, size_t count = 1) {
			size_t const step = unit > span ? unit : span;
			out.next = Genode::min(end, (cursor & ~(step-1)) + step*count);
			addr_t const at = unit > 4096 ? (cursor & ~(unit-1)) : cursor + i*unit;
			auto bits = __atomic_load_n(&entry, __ATOMIC_RELAXED);
			if (at < user.base || at >= end || unit > end-at ||
			    !D::P::get(bits) || !D::Us::get(bits)) return;
			out.granule = unit;
			auto const ad = D::A::bits(1) | D::D::bits(1);
			if (reset && (bits & ad)) {
				bits = __atomic_fetch_and(&entry, ~ad, __ATOMIC_RELAXED);
				changed = true;
			}
			out.state[i] = A::PRESENT | (D::A::get(bits) ? A::ACCESSED : A::EMPTY)
			             | (D::D::get(bits) ? A::DIRTY : A::EMPTY)
			             | (D::Rw::get(bits) ? A::WRITE : A::EMPTY)
			             | (D::Xd::get(bits) ? A::EMPTY : A::EXEC);
		});
	});
	if (changed && _kobj.constructed())
		Kernel::pd_invalidate_tlb(*_kobj, cursor, out.next - cursor);
	if (out.next >= end) out.next = 0;
	return out;
}
#endif
