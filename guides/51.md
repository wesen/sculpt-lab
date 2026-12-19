---
Title: Measuring the memory cost of a Blink window from Genode to V8
Ticket: GENODE-051
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/pool/pool.cc
      Note: Chromium pool backing
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/src/app/blink_window/main.cc
      Note: Native raster and GUI ownership
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/libports/src/lib/libc/libc_mem_alloc.cc
      Note: Anonymous allocator capacity
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/os/src/lib/sandbox/child.cc
      Note: PD resource accounting
    - Path: repo://ttmp/2026/12/17/GENODE-010--integrated-browsing-and-service-recovery/scripts/10-serial/fleet_db.py
      Note: Recorder lifetimes and snapshots
    - Path: repo://ttmp/2026/12/18/GENODE-013--whole-system-profiling-for-sculpt-on-sel4-and-qemu/scripts/console/server.py
      Note: Console SQLite reader
    - Path: repo://ttmp/2026/12/19/GENODE-049--profiling-fleet-applications-with-the-sqlite-observability-console/sources/resident-children.csv
      Note: Nested init resource samples
    - Path: repo://ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/scripts/01-baseline.py
      Note: Local baseline extractor
    - Path: repo://ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/elf-loads.csv
      Note: Verified ELF program headers
    - Path: repo://ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/window-baseline.csv
      Note: Per-window matched measurements
ExternalSources: []
Summary: Measure Fleet RAM and distinguish native backing from engine and allocator counters.
LastUpdated: 2026-12-19T15:32:25.073364564-05:00
WhatFor: Explain the private cost of a window and inspect recorded allocation evidence.
WhenToUse: Use when measuring memory across Fleet launches and shutdowns.
---

# Measuring the memory cost of a Blink window from Genode to V8

## 1. What we want to measure

Open Tasks on the Atlas desktop. There is a standalone JavaScript service, `tasks`, and a second process, `tasks_ui`, running a Blink document with its own V8 isolate. In recording `wired49` the service used 31.88 MiB and the window used 140.61 MiB at the full desktop checkpoint. A single opaque 800 × 768 image requires only 2.34 MiB. Which parts of the renderer account for the rest? If I close Tasks, how much capacity becomes available for another application?

These questions need two kinds of observation. Genode knows which component obtained backing memory. A component knows which subsystem asked for it and what fraction contains useful data. Observe both. A small JavaScript heap can coexist with a large private allocation. A large mapping can also have very little backing.

**Supported experiment.** Use the x86-64 base-hw Fleet desktop, the prepared Blink and standalone V8 builds, two KVM virtual CPUs, guest RAM of 12,288 MiB backed by demand-allocated memfd, and the fixture replay from GENODE-049. Compare completed nested init reports for the six windowed applications, the two headless workers and their recorded epochs. Use one manager lifetime per recording. Keep Atlas and other Sculpt services separate from Fleet totals. For older runs use only the signals present in their recorder schema. This experiment answers questions about this particular workload. A different engine, kernel, screen geometry or launch order needs its own baseline.

**Reading order.** Sections 2 and 3 establish the evidence and units. Sections 4 and 5 connect the public C++ entry points to the native allocator. Sections 6 through 9 describe the recorder, presentation, experiment and acceptance tests. The source map at the end includes both repository roots.

## 2. Reproduce a result before instrumenting anything

One MiB is 1,048,576 bytes. Keep integers in the recorder and divide only when rendering. A capability is an authority to use an object. A capability count has no fixed conversion to bytes. A protection domain (PD) is the component's resource and address-space context. Its RAM account reports an amount charged to that account. The quota is the budget for that charge.

The following values come from the same boot. The first two numeric columns use the nested init report collected from 74.909334 to 75.062899 seconds on the recorder clock. The private pixel column is computed from the dimensions logged at startup. PA means Chromium PartitionAlloc. The last column is an earlier observation at each window's first presentation.

| Window | PD MiB | Caps | Pixel MiB | First PA MiB |
|---|---:|---:|---:|---:|
| Relay | 158.37 | 198 | 4.94 | 13.00 |
| Monitor | 142.36 | 164 | 2.34 | 7.50 |
| Notebook | 141.12 | 151 | 2.34 | 7.50 |
| Files | 140.81 | 150 | 2.34 | 7.50 |
| Tasks | 140.61 | 148 | 2.34 | 7.50 |
| Desktop Notes | 119.62 | 121 | 2.34 | 3.50 |

- Six `blink_window` children use 842.88 MiB. Eight `js_service` children use 254.79 MiB. Their sum is 1,097.67 MiB. The window share is 76.8 percent.
- The six private pixel arrays need 16.66 MiB of payload. A GUI framebuffer is another mapping. Find its owner before charging it to the client. The current renderer hands Skia existing storage with `SkSurfaces::WrapPixels`.
- The first PA observations sum to 46.50 MiB. Relay's observation is at 20.702264 seconds. Monitor's is at 64.508323 seconds. These numbers cannot be subtracted from the later report to infer a precise remaining heap.
- The loader model gives 21.37 MiB per window and 128.20 MiB over six windows. It covers writable segments of the executable and five direct libraries. It omits the interpreter, dynamically loaded plugins, allocator overhead and actual runtime observations of loader allocations.

A useful comparison is Tasks versus Desktop Notes. They have identical pixel dimensions and use the same executable. The difference in reported RAM is 20.99 MiB. The first-frame PA difference is 4 MiB. Fixed dimensions and the executable alone cannot explain this variation. Start by comparing the two during platform startup and document installation.

### Rebuild the evidence

Run the commands below at the Genode source root. Here `T` denotes the absolute ticket directory and `D` denotes the research checkout's `ttmp/2026/12` directory. The original SQLite database and package manifest are local artifacts. A reader without the build can examine the two CSV files under this ticket's `sources` and the row-level GENODE-049 `sources/resident-children.csv`.

```sh
python3 "$T/scripts/01-baseline.py" \
  "$D"/18/GENODE-030--*/sources/local/pack/fleet49-shared.img.sha256 \
  "$D"/17/GENODE-010--*/sources/local/serial/wired49.db

for tree in build/blink/tree build/native-v8/chromium
do
  g++ -std=c++20 -I"$tree/v8/include" \
    -fsyntax-only "$T/scripts/02-v8-api.cc"
done
```

The extractor verifies SHA-256 against the packaged inputs before parsing ELF program headers with `readelf -lWd`. It matches the launch by name and epoch, then finds the first PA observation after presentation within that lifetime. It writes `window-baseline.csv` and `elf-loads.csv`. This is a reproduction of the named recording. For an instrumented run retain a new manifest with its image. Both V8 header trees accepted the syntax probe. That checks declarations only. The final target link and guest call need separate verification.

## 3. What each measurement includes

```text
Linux host
  QEMU process RSS
    guest RAM memfd resident pages
    QEMU's own mappings and other resident pages

Genode inside the VM
  Sculpt runtime
    Atlas shell and other services
    Fleet nested init
      relay           js_service    epoch 2
      relay_ui        blink_window  epoch 2
      tasks           js_service    epoch 4, later 9
      tasks_ui        blink_window  epoch 4, later 9
      ...

One window
  PD account    charged RAM and capabilities
  RAM objects   backing acquired by or for the window
  Mappings      ranges attached to the address space
  Consumers     V8, Blink, PA, libc, loader, GUI
```

Follow `policy.js` in `repos/gems/experiments/workspace/studio/fleet`. Its graph assigns each window 704 MiB and 2,048 caps and asks init to report IDs and per-child resource use. `manager.js` returns the nested state report through `inspect`. The replay requests that report through a running package and records the complete set of children. A report obtained through the vault worker contains other children too.

In `repos/os/src/lib/sandbox/child.cc` the sandbox reads `pd.stats()`. In core, `repos/base/src/core/include/pd_session_component.h` reads the RAM account. That reading can include costs beyond user allocations. Look for quota transfers to service sessions, kernel metadata and differences in sampling time when reconciling a total. The shell's outer report and the nested child report cover different levels of the same hierarchy. Summing a parent donation with the child's charge counts resources twice.

A dataspace is a memory object. A region map attaches a range of that object into an address space. Multiple attachments can refer to one object. Removing an attachment, freeing an allocator block, releasing a dataspace and reducing Linux RSS are four different events. The host can retain a page in QEMU's guest RAM after Genode makes it reusable. Linux `VmLck` and `VmPin` describe reported locking and pinning. Neither field identifies useful V8 data.

## 4. Who uses mmap and which calls bypass it?

```text
Blink V8 or standalone V8
  OS::Allocate -> base::Allocate -> libc mmap
                                      |
anonymous        Mem_alloc_impl::alloc / local range reuse
                                      |
                 Dataspace_pool::expand on demand
                                      |
libc malloc -> slab or heap ----------+--- RAM allocator
                                            |
Blink PA regular pool -> pd.alloc_ram ------+
Window private raster -> env.ram() ---------+
Loader writable ELF -> pd.alloc_ram --------+
                                            v
                            Core RAM dataspace factory
                            allocate / clear / return
                                            |
                            client attaches via RM

Read-only ELF -> ROM dataspace -> RM attachment
GUI buffer    -> GUI server   -> RM attachment
```

### The virtual memory interface

Both prepared V8 trees contain `v8/src/base/platform/platform-posix.cc`. Under `V8_OS_GENODE`, `OS::Allocate` asks `base::Allocate` for a private mapping and checks its alignment. That helper calls `mmap`. The port avoids trimming an alignment prefix because anonymous mappings are registered by their original base. The Genode branch of `OS::Release` skips a tail shrink. The later whole-mapping free is a separate operation. Trace the requested size, protection, mapping type, ownership and eventual whole release. A call intercepted at the executable's link boundary may come from another library compiled into that executable. Use a V8-specific counter at `OS::Allocate` before assigning it to V8.

The anonymous branch in `repos/libports/src/lib/libc/file_operations.cc` selects a memory allocator by the executable permission, allocates the range with `config().mmap_align` and clears it with `bzero`. The path also applies to anonymous requests without access permissions. A file mapping instead goes through a filesystem plugin. Count its mode separately. Verify these paths against the libc packaged in the diagnostic image. The baseline used the depot's `cproc` libc dated `2026-10-27-a`. Source inspection identifies the relevant mechanism and cannot establish the number of requests that reached that binary.

In `libc_mem_alloc.cc`, `Mem_alloc_impl::alloc` first asks an existing range allocator. On a miss it allows space for alignment and metadata, grows a chunk subject to the implementation's limit, and calls `Dataspace_pool::expand`. Expansion obtains RAM and attaches it. `Mem_alloc_impl::free` returns space to the local allocator. The pool can therefore have free ranges while its dataspaces remain charged. Measure both live requests and retained capacity. Track `malloc` separately. The libc kernel constructs a `Genode::Heap` and hands it to `init_malloc`, which builds the small-object slabs. A wrapper around `mmap` alone misses this path.

### Native paths

Chromium's `page_allocator_internals_posix.h.patch` directs the matching inaccessible core pool reservation to `genode_pa_reserve`. Other requests can still reach the POSIX path. The window build defines `BLINK_WINDOW_POOL`. In `blink/pool/pool.cc` the 512 MiB regular pool is virtual. A touched region can obtain a 512 KiB dataspace, with individual 4 KiB attachments. `Pool::free_unused` releases a chunk after its final mapped page disappears. A pool with fifteen chunks has 7.5 MiB of backing even if the mapped pages occupy less. The logged `whole_kib` is a comparison with whole superpages. Never add it to `backing_kib`.

`Local::Window` requests GUI storage during member initialization. In the constructor body, Studio windows create an independent `Attached_ram_dataspace` for the raster using `env.ram()` and `env.rm()`. Measure immediately before window construction to include the GUI request. A point inside the constructor already includes the initialized members.

Finally `repos/base/src/lib/ldso/include/file.h` maps the read-only executable from ROM. For a writable segment it allocates `p_memsz`, copies `p_filesz` and zeroes the remainder. Our executable alone has a 121,651,588-byte executable segment and a 19,121,188-byte writable segment. Round the latter to the target's 4 KiB page boundary to obtain 19,124,224 bytes. Add the similarly rounded writable segments of expat, libc, libm, nss3 and stdcxx to reach 22,405,120 bytes. GENODE-049 separately observed seven references to one Blink ROM object including Atlas. Multiplying the executable file size by the number of processes would misstate the cost of code sharing.

## 5. Instrument the native boundary and identify callers

Start with the existing `env.pd().stats()` API. It is cheap to add at phase boundaries and gives a reference for more detailed probes. For precise object lifetimes instrument core's `Ram_dataspace_factory::alloc_ram` and `free_ram`. The simplest alternative is to wrap a component's `Ram_allocator`. It misses direct PD calls, bootstrap work before the component starts, and allocations in separate GUI services. A core probe sees the backing objects. It still needs component observations to identify consumers.

| Layer | Site | Data to record |
|---|---|---|
| Account | `env.pd().stats()` | `ram.used.value` and `caps.used.value` |
| Core | `ram_dataspace_factory.cc` | Owner, object, request, rounded bytes, allocation or release |
| Loader | `ldso/include/file.h` | Segment kind, file size, memory size, owner |
| C library | `file_operations.cc` and `libc_mem_alloc.cc` | Anonymous requests, successful unmaps, pool growth and retention |
| PA | `Pool::attach`, `disable` and `free_unused` | Mapped pages, backed chunks and virtual pool size |
| Renderer | `document.cc` | Platform, document, isolate and presentation checkpoints |
| Worker | `js_service/main.cc` | Isolate, context and application ready checkpoints |
| GUI | `Window::buffer` and `raster.construct` | Dimensions, stride, requested bytes and server owner |

### Native object lifetimes

Read GENODE-006 `scripts/10-ram-dataspaces/trace.patch` first. The existing RDS lines give an operation, size and serial order. Two equal-sized objects can be freed in either order. A sequence number on an operation does not identify the object. Enable an optional diagnostic build. Give each PD session an instance number and each successful RAM dataspace a monotonically assigned local ID. Store that ID with the existing dataspace metadata, so an explicit free and session teardown can refer to the same object. Use core's existing session labels internally to establish the owner. Export only the reviewed child identity.

```text
on successful creation after backing exists
    assign object id within the owner session
    retain the original request and rounded allocation
    increase live backing and update peak
    record create(owner, object, bytes, sequence)

on destruction through the common reclaim path
    read the object's identity and size before destruction
    after actual release decrease live backing
    record release(owner, object, bytes, sequence)

on checkpoint
    export live bytes, peak, event count and lost count
    export the checkpoint's last included sequence
```

Do not log from the allocator while holding its mutex. A logging path can allocate and serial output can dominate the benchmark. Use preallocated storage and a separate drain, or just aggregate counters in a first build. Size the trace buffer from the measured peak events between drains times the fixed record size. Record overflow even if a record itself cannot fit. If there is loss, suppress reconstructed object totals across the gap until a complete census is available. Never manufacture a release because a report stopped listing a child.

The native clearing operation on this platform runs through `repos/base-hw/src/core/ram_dataspace_support.cc`. If startup time matters, count bytes cleared separately from time spent in metadata allocation, clearing and client mapping. A libc clear can write pages already cleared by core. Two clears of one range increase work without creating two backing objects.

### Component checkpoints

Take the first reading in `Libc::Component::construct`, then another immediately before constructing `Local::Window`. Sample after GUI setup, private raster allocation, HTML loading, `StartPlatform`, `InstallPage` and the first presentation. Use the presentation counters already in the window. Frame 12 is a useful later checkpoint only when actually reached. Capture an idle checkpoint independent of frame count for static pages. Sample standalone services before and after `v8::Isolate::New` and context creation. Take a final matched report while the component is still alive.

```cpp
auto const s = env.pd().stats();
record(phase, s.ram.used.value, s.caps.used.value);
```

Here `record` denotes the proposed recorder. The concrete PD idiom already exists in `mojo_transport/src/test/mojo_transport/broker/main.cc`. Keep reporting code out of the engine boundary. For example, pass counters from the renderer to the window through a small C interface next to `blink_paint`. The renderer is built by GN and the window by the Genode toolchain. Avoid passing C++ library objects between these builds.

On the isolate's owning thread, obtain the main-world isolate from the active script state, as the document code does for script execution. The complete API probe is `scripts/02-v8-api.cc`. Record these fields together, with the same phase and scope.

- `GetHeapStatistics` supplies `used_heap_size()`, `total_heap_size()`, `total_physical_size()` and `external_memory()`. The physical field is the engine's accounting. It does not measure Linux RSS.
- If `GetCppHeap()` supplies a heap, use `CollectStatistics(cppgc::HeapStatistics::kBrief)` and read the used, committed and resident fields. This covers garbage-collected C++ objects such as those used by Blink. It does not cover all native allocations.
- Keep the JS and C++ statistics as separate observations. The port can account for some memory at multiple levels. Avoid forced garbage collection during ordinary measurement because it changes the retained state.

For a low-cost experiment, wrap the final executable's direct `mmap` and `munmap` references at link time, counting successful calls and request lengths by phase. Guard any live-byte counter with the original mapping identity and actual release semantics. Label cumulative requests as cumulative. Interposition at that point misses calls internal to shared libraries and cannot by itself distinguish V8 from all other callers. A source probe at the libc expansion point and a separate V8 caller counter provide a stronger next test.

## 6. Record one consistent experiment

The host recorder in GENODE-010 `scripts/10-serial` owns the SQLite database for a boot. `profile.py` samples QEMU. `serial_db.py` inserts console events. `fleet_db.py` associates manager transitions with epochs in `Fleet.observe(event_id, us, line)`. `snapshot` records a nested init report in `fleet_samples` and `fleet_children`. Extend that ingestion path. An independent writer duplicating the serial stream would need another clock alignment and can block the existing writer.

```text
guest observations -> serial_db -> events.id, events.us
                                  |
                                  +-> fleet_events -> fleet_launch
                                  +-> proposed memory samples / objects

operator inspect -> fleet_samples -> fleet_children
Linux sampler    -> host           -> QEMU RSS over recorder time
                                  |
                                  v
                      read-only console transaction
                                  |
                      run -> checkpoint -> instance
```

Use the existing host monotonic origin. The `us` on a serial event measures arrival. Store guest-local timestamps separately when available. Preserve the begin and end of each operator request. An event that arrived inside the request interval cannot be ordered more precisely from that evidence alone.

A minimal extension has the following relationships. The run is implicit in the database. `session` is the native PD instance, which is distinct from Fleet's epoch. Bind them using an explicit instance record. If a launch has ambiguous ownership, leave the event unattributed.

```text
fleet_samples(id, label, begin_us, end_us)
fleet_children(sample, name, binary, epoch, child_id, used_bytes, used_caps)
memory_phase(event_id, session, name, epoch, phase, pd_bytes, caps,
             js_used, js_total, cpp_used, pa_backed, raster_bytes, lost)
memory_object(event_id, session, object_id, sequence, action,
              requested_bytes, backing_bytes, origin)
```

The first two tables exist. The last two are the design for full instrumentation. Store byte counts as integers. Preserve NULL for absent signals. Keep a short enumerated set of origins, including unknown. A per-object category may be assigned only by a demonstrated association. Matching objects by size or temporal proximity is inadequate when threads allocate concurrently. Use exact identifiers within the trusted diagnostic build or retain the evidence as separate views.

```sql
SELECT s.id, s.label, s.end_us,
       SUM(CASE WHEN c.binary='blink_window' THEN c.used_bytes ELSE 0 END) AS ui,
       SUM(CASE WHEN c.binary='js_service' THEN c.used_bytes ELSE 0 END) AS workers
FROM fleet_samples AS s JOIN fleet_children AS c ON c.sample=s.id
GROUP BY s.id ORDER BY s.id;
```

For an instance at a complete checkpoint, sum backing bytes of distinct objects still live for the owner. Compare to its reported PD charge. Show the signed difference and the measurement interval. This difference can include session transfers, metadata, an incomplete lifetime trace or observations taken at different times. Do not label it fragmentation by default. For a pool, compare obtained capacity with bytes in use **within that pool**. The same bytes can appear once as a core dataspace, once as a libc mapping and once as V8 heap capacity.

## 7. Build the Allocations view in Observatory

Extend GENODE-013 `scripts/console/server.py` and the existing React, TypeScript and RTK Query console. A second standalone dashboard would duplicate run selection, read-only database access, polling and event navigation. Use a dedicated tab so large allocation results need only be read while it is visible. Keep the existing loopback binding, host validation, name allowlist and SQL parameters.

```text
Allocations                   Run [wired49]   [Pause updates]

Fleet RAM       Windows        Workers        Change since prior report
   1097.67        842.88         254.79                    ...

Checkpoints    vault   relay   notes   ...   full   stopped   relaunch
                                            ^ selected
Components ordered by RAM                 | Selected instance
Relay       [window         ][worker]     | relay_ui   epoch 2
Monitor     [window       ][worker]       | PD RAM, caps, image dimensions
...                                       | Last PA observation and time
                                          | Open source events
```

Show a common scale for comparable measurements. A stack is appropriate for disjoint child charges in one report. Keep host RSS, PA backing, pixel payload, estimated writable segments and heap statistics outside that stack. Show the time of each supporting observation. A missing sample should be visibly different from a measured zero. Give keyboard users labeled controls and numeric values. Let a user pin a checkpoint during a replay and return to following the latest report. For recordings that only contain older RDS events, keep their operation counts distinct from a complete lifetime trace.

In `server.py` read through the existing `mode=ro` database connection and transaction. Use the same lifecycle bounds as the replay. For archived data, match a `blink starting` or `PA backing_kib` event to the active epoch only. Resolve the last available observation by the selected checkpoint. For new measurements, use the typed event rows keyed to their original `events.id`. Expose no arbitrary SQL or filesystem path from the browser. Only counts and whitelisted technical labels belong in a published capture.

## 8. Run experiments that distinguish causes

1. **Control.** Keep the packaged binary hashes, CPU count, guest RAM, launch order and display geometry fixed. Use a fresh private disk overlay and fixture data. Record boot, each launch, full desktop, held stop and relaunch. Compare the same builds with diagnostics enabled and disabled. Use the unmodified capture to detect instrumentation overhead.
2. **Known allocation.** In a test child acquire one page and then one PA-sized chunk directly through its PD. These sizes come from the target page and pool implementation. Query before allocation, after allocation, after attachment, after writing each page, after detach and after free. The object trace should count one rounded allocation each time. A second mapping of the same object should leave the object count unchanged. Report any PD difference separately.
3. **Libc reuse.** Repeat an aligned anonymous request, whole unmap and identical request. Observe the logical mapping count, `Dataspace_pool::expand`, and native live backing. Reuse is supported if the second request succeeds without another expansion. Compare with an equal-sized native allocation. This separates the cost of allocator retention from the cost of page clearing.
4. **Window comparison.** Compare Desktop Notes and Tasks from the same build. Start with the earliest phase at which PD growth differs. Hold dimensions fixed, then vary only the raster area using a controlled test document. The predicted change for one opaque buffer is four times the difference in pixel count. Measure the GUI server separately.
5. **Release.** In the archived run the Fleet total falls from 1,097.67 to 925.59 MiB when Tasks stops. Other children can change too. Wait for confirmed disappearance and at least two complete host readings inside the stopped interval before relaunch. Two readings establish an interval between samples. They cannot prove equilibrium. Report variation across repeated paired runs. The original replay resumed too quickly for a stable host comparison.
6. **Cost of observation.** Compare first presentation, CPU time, dropped observations and peak RAM with the same replay. Alternate build order to expose host-load effects. Retain CPU pressure and backup activity. Report sample counts, paired differences and the observed spread. If run-to-run variation masks the effect, say so.

### Acceptance checks

- Reproduce the integer baseline from the two CSVs. Confirm that Tasks epoch 4 disappears and epoch 9 has no inherited readings.
- Reconcile create and release events with the known-allocation control. Report missing observations, unknown origins and any signed difference explicitly.
- Test simultaneous launches, an empty recorder, partial sampling, absent PA data, a historic recording and a live WAL database. Inspect the desktop and narrow layouts with the existing Playwright harness.
- Preserve only counters, build provenance and sanitized screenshots in version control. Keep raw local logs and VM images under ignored ticket storage. Use fixture traffic throughout.

## 9. File and command reference

Use the Genode checkout for guest code. Paths starting with a ticket number refer to the corresponding directory in the research repository under `ttmp/2026/12`.

| Location | Purpose |
|---|---|
| `repos/gems/experiments/workspace/studio/fleet/{policy,manager}.js` | Child identity, graph, quotas and inspection |
| `repos/os/src/lib/sandbox/child.cc` | Source of the child RAM and capability report |
| `repos/base/src/core/ram_dataspace_factory.cc` | Native backing creation, clearing and destruction |
| `repos/base/src/lib/ldso/include/file.h` | ROM and writable ELF segments |
| `repos/libports/src/lib/libc/{file_operations,libc_mem_alloc,kernel,malloc}.cc` | Mappings, pools and ordinary heap allocation |
| `repos/gems/experiments/blink/src/app/blink_window/{main.cc,target.mk}` | GUI, raster, first frame and final link |
| `repos/gems/experiments/blink/{pool/pool.cc,renderer/document.cc}` | PA backing and Blink lifecycle |
| `repos/gems/experiments/js_services/src/app/js_service/main.cc` | Standalone service isolate |
| `17/GENODE-010…/scripts/10-serial/{profile,serial_db,fleet_db}.py` | Recorder and schema |
| `18/GENODE-013…/scripts/console` | Existing TypeScript UI and Python read API |
| `19/GENODE-042…/scripts/04-frame.sh` | Recompile the prepared document object and relink the thin archive |
| `19/GENODE-049…/scripts/{01-replay,05-extract,07-resident}.py` | Replay, extraction and Linux residency sampling |
| `19/GENODE-051…/scripts` | Baseline extractor, V8 probe and validation work |

Use `pnpm run build` in the console directory for type checking and bundling. Run the loopback server under tmux. Use a new capture name for each replay. Keep the live SQLite writer and the console reader separate. A recompiled component also needs to be staged into a freshly packaged image. Record the actual image input hashes before interpreting a difference.

## Later

- Compare seL4 and physical hardware after establishing a complete base-hw trace.
- Add native call-stack sampling only if the measured unknown allocation origins justify its cost.
- Evaluate allocator or sharing changes in a separate paired experiment so observation and optimization remain distinguishable.
