# A sparse PartitionAlloc pool on Genode and seL4

The experiment tests the [native pool](../../../../../../../genode/repos/gems/experiments/blink/pool/pool.cc) at Genode commit `34684a56a18d2a83457570211ba2bd427716416e`. It builds a small C++ component from source, links a private diagnostic core and boots a seL4 guest in QEMU/KVM. The component's PD label is `browser` so the existing [core RAM tracer](../../../GENODE-006--blink-in-a-native-genode-window/scripts/10-ram-dataspaces/README.md) recognizes it. The guest contains no Chromium, V8 or Qt. The [earlier desktop trace](../../../GENODE-006--blink-in-a-native-genode-window/sources/10-desktop.txt) showed a 512 MiB dataspace in each of two graphical processes. This control isolates the proposed replacement so its behavior can be verified before repeating the desktop trial.

## Supported calls and address layout

This backend serves one regular 512 MiB PartitionAlloc reservation per x86-64 process. A system page is 4 KiB. Each PA superpage spans 2 MiB or 512 system pages. This profile covers writable, non-executable memory and inaccessible holes. The caller must coordinate access with mapping changes, particularly before decommit and release. The pool mutex serializes operations on its records. It cannot serialize ordinary application loads from memory about to be unmapped.

[The header](../../../../../../../genode/repos/gems/experiments/blink/pool/pool.h) defines a small interface. Call `init_chromium_pool(env)` outside PA locks before entering Chromium. It constructs an RM session, creates a managed region, attaches its dataspace to the process and transfers quota. A single `genode_pa_reserve(512UL << 20)` returns an aligned address on success, zero otherwise. For range operations, 1 means handled, 0 means unrelated and −1 means a failure or an invalid overlap. A failed in-pool mapping must not be sent down an unrelated allocator path.

| Operation | Supported range | Effect |
| --- | --- | --- |
| `genode_pa_set(a,n,1)` | Whole 4 KiB pages inside the reservation | Map new pages RW and NX. Keep existing pages and their data. |
| `genode_pa_set(a,n,0)` | Whole 4 KiB pages | Clear retained data, detach each selected page and free any empty backing. |
| `genode_pa_zero(a,n)` | Whole 2 MiB superpages | Remove all their mappings and return the backing to the PD. Core clears each new dataspace before use. |
| `genode_pa_release(base,512UL << 20)` | Entire reservation | Detach the outer window, close the RM session and return the transferred quota. Reinitialize before reserving again. |

The initial RM window covers `2 × 512 MiB − 4 KiB`. Its first address is page-aligned, so the next 512 MiB boundary is at most `512 MiB − 4 KiB` away. One whole aligned reservation fits even at that offset. This uses Genode's existing `Attached_dataspace` and `Region_map_client`. A simple 512 MiB RAM dataspace would acquire all its backing at reservation time.

```text
Process address space       [padding | aligned 512 MiB pool | padding]
                                    |
Managed region map          [holes | 4 KiB attachments | holes]
                                       |
PD RAM dataspaces           backing[0 .. 255], one 2 MiB object per used index

p = (address - aligned_base) / 4096
dataspace index = p / 512
dataspace offset = (p % 512) * 4096
region offset = aligned_base - window_start + p * 4096
```

Genode's [detach](../../../../../../../genode/repos/base/src/core/region_map_component.cc) removes an entire attachment. A large attachment would make a partial shrink remove neighboring pages while a smaller mapping was being installed. One attachment per accessible system page avoids that interval. Each touched superpage receives a single physical backing object. A fixed `Bit_array<131072>` consumes 16 KiB and complements the 256 capability slots. No dynamic list of spans is required.

[Pool::enable](../../../../../../../genode/repos/gems/experiments/blink/pool/pool.cc#L97) publishes bits after every requested attachment succeeds. Until then, each clear bit in the successful prefix identifies an attachment made by this request. On a denied PD allocation or RM attachment the pool detaches that prefix's new pages and frees newly empty dataspaces. [Pool::disable](../../../../../../../genode/repos/gems/experiments/blink/pool/pool.cc#L114) clears a partially retained page before detaching it so a future recommit sees zeros. Whole-superpage disposal skips the per-page clear because every backing is returned to the PD.

## How much memory is charged?

[trace.txt](trace.txt) is the checked output of [check.py](check.py) for `pool-stress02.log`. Its digest covers the original full build and guest log. `PD_used` and `PD_limit` come from `Pd_session_client::stats` in the test component. `RDS_live` is the sum of successful allocations less recorded frees at the same serial line, replayed using [ram_trace.py](../../../GENODE-006--blink-in-a-native-genode-window/scripts/10-ram-dataspaces/ram_trace.py). It includes other PD dataspaces. The final column counts only live objects exactly 2 MiB long.

Reserving left PD use at 712,704 bytes. The fixed C++ storage is already part of the program at the first checkpoint. The available limit fell by 4,259,840 bytes and 516 caps, reflecting 64 KiB of initial RM quota plus 4 MiB of extra quota and session costs. This transfer limits the PD's remaining budget even if the RM uses only a fraction of it. Releasing the outer window restored the RAM limit. After exercising the test's fault handler and mapping machinery, 12,288 bytes and three used caps remained above the initial PD reading. The cap limit was two below the initial reading. A second init, allocation and complete release reproduced the same final balance.

[The dense workload](src/test/region_pool/main.cc#L236) uses the ordinary 16 KiB PA partition page at each superpage boundary. It maps one metadata page at index 1 and 504 payload pages at indices 4 through 507. Guard indices are 0, 2, 3 and 508 through 511. Chromium's `partition_bucket.cc` in `PartitionBucket::InitializeSuperPage` and `partition_alloc_constants.h` in `PartitionPageShift` and `kSuperPageShift` define the corresponding layout under `build/blink/tree/base/allocator/partition_allocator/src/partition_alloc/`. This synthetic workload omits optional bitmap layouts and deliberately fills the available payload. It may have many more accessible pages per superpage than an ordinary browser workload.

| Backing | Live 2 MiB objects | Accessible 4 KiB pages | Guard reads so far | PD used bytes | RDS live bytes |
| --- | ---: | ---: | ---: | ---: | ---: |
| Empty with test observer | 0 | 0 | 0 | 757,760 | 733,184 |
| 30 MiB | 15 | 7,575 | 105 | 33,128,448 | 32,632,832 |
| 40 MiB | 20 | 10,100 | 140 | 43,921,408 | 43,266,048 |
| 50 MiB | 25 | 12,625 | 175 | 54,710,272 | 53,899,264 |
| Shrink to 30 MiB | 15 | 7,575 | 175 | 33,140,736 | 32,636,928 |
| Release all backing | 0 | 0 | 175 | 761,856 | 733,184 |

At the largest data checkpoint 49.3164 MiB was accessible. The test read and verified a tag in each of the 12,625 accessible pages. A separate [test-only entrypoint](src/test/region_pool/main.cc#L11) received the actual read fault for each guard and checked the type and address. To let the blocked load return, it briefly attached that page. The test immediately detached it again. At most one additional guard page was accessible during this check. Test code includes `pool.cc` directly to install this observer on the private map. The regular backend publishes no fault-repair API.

## Limits and deliberate failures

The [RM connection](../../../../../../../genode/repos/base/include/rm_session/connection.h) can request quota during setup. Inside PA operations, `Pd_session_client` and `Region_map_client` return allocation errors directly. Avoiding a parent quota request in that path matters when a caller already holds an allocator lock. The underlying [AVL allocator](../../../../../../../genode/repos/base/include/base/allocator_avl.h#L31) uses slab blocks sized to fit in 8 KiB on this target including sliced-heap overhead.

[Calibration](src/test/region_pool/main.cc#L70) repeatedly maps one 2 MiB dataspace to isolate the RM cost. Beyond initial quota the first 512, 765 and 1,536 page attachments required 24,576, 65,536 and 172,032 bytes of incremental donation and 7, 12 and 25 caps respectively. It then fixes the total extra funding at two slab blocks per possible superpage, 512 blocks of 8 KiB and 512 caps. It stops touching additional pages and measures only attachment capacity. The first failure was `OUT_OF_CAPS` after 30,321 contiguous attachments. This amounts to 118.44 MiB of dense address coverage, enough for the 12,625-page trial. Sparse intervals can consume additional AVL nodes. This quota cannot back every page of the 512 MiB reservation at once.

Two failures deliberately exercise independent resource limits.

- [PD memory denial](src/test/region_pool/main.cc#L177) holds a 58,744,832-byte test dataspace to leave less than one superpage available. A request includes a tagged page, a hole beside it and the first page of the next superpage. Allocation fails in the second superpage. The original tag survives and the temporary neighbor again faults. This control inflates the whole-log RAM peak. Use the phased readings above to measure the actual data workload.
- [RM metadata denial](src/test/region_pool/main.cc#L279) exhausts the managed map with 30,318 aliases inside unused alignment padding, then removes four aliases to permit partial progress. The next request crosses into a new superpage. Core events 612 and 613 allocate and release that 2 MiB object. The original data survives, the neighboring hole faults and the PD reports the same 2,859,008 bytes and 31 caps before and after the failed request. After removing the pressure, the same request succeeds and the test releases both superpages.

The guest logged no mapping-cache warning. The control measures backing costs and read faults. The native attachments explicitly request `executable = false`. There is no instruction-fetch test or web rendering latency measurement here.

## Reproduce

Start in the project's prepared Genode checkout at the pinned commit. The project supplies the Genode 25.05 cross compiler, x86-64 build utilities, QEMU/KVM, a prepared seL4 kernel and loader from `base-sel4-x86/2026-12-16`, `init/2026-10-26`, and GRUB and Bender boot files. Build the private core using [GENODE-006](../../../GENODE-006--blink-in-a-native-genode-window/scripts/10-ram-dataspaces/README.md#build-and-run-the-control) if needed. Its staged SHA-256 for this run was `1cfeb6c6f33f7d797741e49b3e5ad03d0ebe6b23c930556254f93f9a1548c79c`.

```bash
ticket=/home/manuel/code/wesen/2026-12-15--genode-falkon-sel4/ttmp/2026/12/17/GENODE-012--sparse-backing-for-chromium-memory-pools-on-genode
probe="$ticket/scripts/02-region-map"
mkdir -p "$ticket/sources/local"
tmux -L sculpt-lab new-session -d -s svcpoolcheck -c "$(pwd -P)" \
    "$probe/build.sh >$ticket/sources/local/pool-check.log 2>&1 && \
     python3 -B $probe/check.py $ticket/sources/local/pool-check.log >$ticket/sources/local/pool-check.txt"
```

[The build script](build.sh) uses two jobs and a private source-rooted build in `sources/local/region-map`. It used 26 MiB locally. The [run file](run/region_pool.run) grants the test component 64 MiB and 2,048 caps. Its 50 MiB step retained roughly 8 MiB of PD RAM headroom after donation and metadata. The per-page pressure test is therefore constrained by RM quota separately from the component's physical budget. Inspect the new `pool-check.txt` against [the recorded milestones](trace.txt). Host paths, full-log SHA-256, line numbers, some overhead and calibration results can vary with the exact build.

## Later

- Measure integrated Folio and browser workloads to determine whether page-granular attachment cost is acceptable and how much RM quota each process needs.
- Revisit additional PA pools and access modes only if a future Chromium build enables them.
