/* Sparse backing for the Genode x86-64 PartitionAlloc regular pool. */
#ifndef GENODE_CHROMIUM_POOL_H
#define GENODE_CHROMIUM_POOL_H

namespace Genode { struct Env; }

/* Prepare the managed region and its quota before entering Chromium. */
void init_chromium_pool(Genode::Env &);

/* Log actual backing and occupied superpages at a presentation boundary. */
void report_chromium_pool();
#ifdef FLEET_RECLAIM_TEST
void test_chromium_reclaim(Genode::Env &);
#endif

/* A reservation returns its aligned base, or zero on failure. Other
 * operations return 1 for success, 0 for unrelated memory, -1 for failure. */
extern "C" {
    unsigned long genode_pa_reserve(unsigned long length);
    int genode_pa_set(unsigned long address, unsigned long length, int accessible);
    int genode_pa_zero(unsigned long address, unsigned long length);
    int genode_pa_release(unsigned long address, unsigned long length);
}

#endif
