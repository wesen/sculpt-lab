---
Title: Implementing sparse executable memory for V8 on Sculpt
Ticket: GENODE-052
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/build/blink/tree/gin/v8_platform_page_allocator.cc
      Note: Chromium embedder operations.
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/base/src/core/include/region_map_component.h
      Note: Nested permission propagation.
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/pool/pool.cc
      Note: Existing native region management.
    - Path: repo://ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/code-range.csv
      Note: Paired constraint measurements.
ExternalSources: []
Summary: Keep the V8 code interval while measuring and reducing its RAM cost.
LastUpdated: 2026-12-19T16:25:52.285919256-05:00
WhatFor: Understand and reproduce explicit commitment in a Blink view.
WhenToUse: Working on executable memory and its guest measurements.
---

# Implementing sparse executable memory for V8 on Sculpt

## The experiment and its supported domain

Open Desktop Notes on the Atlas desktop. The application uses a headless service for its state and a separate graphical component to display its document. The latter process initializes Blink, the HTML rendering engine, and an instance of V8, the JavaScript engine. During startup V8 asks for a contiguous interval for machine code. This guide explains why such a request can cost more RAM than the working program needs and how to change the cost without reducing the interval.

Start in the prepared x86-64 Sculpt Lab checkout. The target is the source-built `blink_window` executable on Genode base-hw. It runs in the Atlas role and in independent Fleet views. The test machine is a two-vCPU KVM guest with 12 GiB, matching GENODE-051. The test document set consists of Relay with its fixture provider, Desktop Notes, Tasks, Files, Notebook and Monitor. The existing packaged Genode libc remains available to other users. The standalone worker build of V8 has its own configuration.

The supported case is one main code reservation per window process in this build, with V8's page-aligned calls on intervals it owns. The ordinary code range has 64 MiB of capacity. One MiB is 1,048,576 bytes. The target MMU page is 4,096 bytes. Keep the normal capacity throughout this experiment. Respect the engine's actual alignment and distinguish a placement hint from an exact mapping requirement. The candidate should handle the code reservation through Gin's V8 allocator. Calls unrelated to that interval keep their existing routing. We are not redesigning WebAssembly, the Internet browser, or the standalone worker.

Three outcomes define success.

- The program receives the complete code interval. Guard pages and unused areas remain inaccessible. Code remains usable when permissions change.
- A recorder can explain the difference between the interval, pages made accessible and RAM obtained. A stop and relaunch must distinguish the two lifetimes.
- The unchanged desktop fixture completes. Record both guest charges and the boundaries of the measurements. Keep an independent record of any additional stress test.

## 1. What the earlier measurement established

A protection domain (PD) is the Genode object that provides a component's address space and resource account. The RAM charged to a PD includes storage beyond its JavaScript heap. A process can also attach a shared executable without allocating private RAM for each byte of text. In the other direction, a component can request RAM and leave most of it unused.

The earlier lab measured each PD after loading the HTML bytes, then again after initializing the engine platform. A native stack identified a 67,108,864-byte request in each graphical component. Changing the isolate constraint to 32 MiB in a second diagnostic boot reduced the increase between those two measurements by 32 MiB within a page for each component. At full desktop, later allocations left a 189.70 MiB difference. These numbers come from the paired recordings in [GENODE-051](https://github.com/wesen/sculpt-lab/blob/main/guides/51-results.md).

| Earlier reading | Original | Smaller constraint |
|---|---:|---:|
| Code interval per process | 64 MiB | 32 MiB |
| All six window charges | 848.00 MiB | 658.30 MiB |
| Workers at full desktop | 254.79 MiB | 254.79 MiB |
| Fleet total | 1,102.79 MiB | 913.09 MiB |

A smaller upper bound is the simplest way to reproduce a saving. It changes what the application can eventually do. No short fixture proves that a program will fit into that bound after sustained execution. Changing when we supply RAM leaves the upper bound available. The experiment must measure the new cost directly. In particular, a subtraction of 384 MiB from the original total would assume that all six programs use zero backing and incur zero metadata.

## 2. Follow one request through the source

The following diagram is a call chain. Each line describes the information available at that point. Source paths for Chromium are relative to `build/blink/tree` in the Genode checkout.

```text
blink_window     document and platform setup
  Blink          create the main isolate
    V8           Heap::SetUp
      CodeRange::InitReservation
        VirtualMemoryCage / VirtualMemory
          gin::PageAllocator::AllocatePages
            PartitionAlloc, PageTag::kV8
              Genode libc mmap
                aligned pool allocation and clear
                  RAM dataspace and region map
```

V8 uses a bounded interval so that machine code can use relative calls. The interval can contain metadata, guards and code. A snapshot may cause work before the application runs its first script. Each process has its own address space. Sharing the read-only executable does not make private generated code common to all views.

Begin with these locations.

1. In `repos/gems/experiments/blink/renderer/document.cc`, find `StartPlatform` and `InstallPage`. Distinguish setting up the engine from installing an application's document.
2. In `v8/src/heap/heap.cc` and `v8/src/common/globals.h`, locate the code range decision and the Genode maximum. In `v8/src/heap/code-range.cc`, inspect reservation, alignment and the optional placement of embedded builtins.
3. In `v8/src/utils/allocation.cc`, follow the JIT permission into `VirtualMemory`. The engine can reserve inaccessible pages it intends to make executable later. Read `v8/src/base/bounded-page-allocator.cc` for smaller operations within the reservation.
4. Compare `v8/include/v8-platform.h` with `gin/v8_platform_page_allocator.cc`. The first specifies the operations. The second translates them into Chromium allocator calls.
5. In `base/allocator/partition_allocator/src/partition_alloc/page_allocator_internals_posix.h`, find the Genode branches. Then inspect `repos/libports/src/lib/libc/file_operations.cc` and `libc_mem_alloc.cc` from the Genode root. The anonymous path can allocate and clear the entire size.

A probe below the permission translation may see an executable flag on the original mapping. A probe above it can tell whether the engine wanted any initial access. Record both the request class and the subsequent operations before choosing the condition that identifies the code range. A test for length alone could intercept a different 64 MiB allocation.

## 3. The Genode memory objects

A dataspace is an object whose capability gives a client the authority to use a range of memory. A RAM dataspace obtains backing from the PD. A region map describes how dataspaces occupy positions in a virtual address space. Genode can also present a region map as a dataspace. This is called a managed dataspace.

Attach the managed dataspace once in the process. Populate its interior with RAM attachments only for accessible pages. An address inside the interval now has two translations to consider. Its offset in the managed dataspace locates an inner attachment. The inner attachment's offset locates the bytes in its RAM dataspace. The hardware uses the translation installed by core. The component never edits hardware page tables itself.

```text
Component address space
  [alignment padding |     V8 interval      | padding]
                     ^ base
Managed map          | p0 | p1 | p2 | p3 | ... |
Attached pages       | RW | -- | RX | -- |
                       |         |
RAM object A         [ 0 ][ 1 ][ 2 ][ 3 ] ...
```

In the example, two pages are accessible, two have no translation, and the RAM object covers all four shown positions. Those holes prevent access but may still cost RAM inside an already allocated object. A fully unused object can be returned. Count backing by allocated objects and accessibility by mapped pages.

The existing `repos/gems/experiments/blink/pool/pool.cc` already implements this idea for the non-executable PartitionAlloc pool. It reserves 512 MiB, uses one backing object per occupied chunk and one attachment per accessible page. On the previous desktop its six instances used 46.5 MiB of backing in total. Each object consumes a capability and each attachment requires region metadata. Using one capability for each of 16,384 pages in a 64 MiB interval would exceed the window's capability budget. A single object for the interval would lose the saving. Use the observed V8 allocation unit and the existing quota measurements to select an intermediate size. Measure sparsity within that unit.

The key difference is execution. The convenience constructor in `repos/base/include/base/attached_dataspace.h` attaches a non-executable outer region. Core combines permissions at every level in `repos/base/src/core/include/region_map_component.h`. An executable inner page inside that outer region would still fault. Construct the code window explicitly with the necessary outer permission and restrict individual inner attachments. Keep the existing data pool non-executable.

## 4. Design the allocator at the existing boundary

The simplest change to libc would special-case one mapping size in a shared library. That would lose the identity of the requester and affect unrelated clients. Gin sees the request before translation. Use a small patch under `repos/gems/experiments/blink/patches/gin/` and keep Genode headers, capabilities and locking on the native side under `blink/pool/`. The existing pool already uses this C linkage convention. Apply patches through `blink/configure.py`. The prepared tree can contain symlinks into the depot. Directly rewriting files under `build/blink/tree` can change other builds.

There are two ways to populate the map. With explicit commitment the allocator observes V8's permission and recommit calls. With demand paging a separate thread receives a fault signal, determines whether the address is legal, attaches backing and resumes the faulting thread. Genode supports the latter, as described in [Foundations, managed dataspaces](https://genode.org/documentation/genode-foundations/25.05/architecture/Core_-_the_root_of_the_component_tree.html). The first implementation should use explicit commitment. It can report allocation failure at an existing API boundary, does not require a pager thread and preserves guard holes. If the trace instead shows the whole interval made accessible immediately, the expected gain from this choice needs to be reconsidered.

### API reference

The following table describes the responsibilities for an owned range. Verify the exact types and requirements in the checked-out headers before editing. Each size in this interface is a byte count.

| V8 method in Gin | Responsibility |
|---|---|
| `AllocatePages(hint, length, alignment, permission)` | Select the observed inaccessible code request, create the virtual window and return the aligned base. |
| `SetPermissions(address, length, permission)` | Make the specified pages accessible with the requested rights or remove access. Preserve contents during an ordinary change of protection. |
| `RecommitPages(address, length, permission)` | Supply accessible storage again, including the zero contents required after decommit. |
| `DecommitPages(address, length)` | Remove access and release empty backing objects. Ensure subsequent commitment cannot expose previous bytes. |
| `DiscardSystemPages(address, length)` | Treat discard as an advisory request. V8 permits retention. A plain detach would break subsequent transparent access. |
| `ReleasePages(address, length, new_length)` | Remove the trailing subrange of the reservation and update its extent. |
| `FreePages(address, length)` | End the reservation, detach the outer mapping and return all remaining resources. |

Read the target version of `v8/src/heap/memory-allocator.cc`, particularly `SetPermissionsOnExecutableMemoryChunk`. A page containing metadata can be writable while the adjacent guard is inaccessible. The engine may request read/write/execute under its current JIT policy. Record exact requested modes. A read/execute request cannot be treated as an instruction to leave a page writable. This prototype is not a general JIT hardening project.

| Native API | File under `repos/base/include` | Use |
|---|---|---|
| `Rm_connection::create` | `rm_session/connection.h` | Create a region map sized for the interval and any alignment padding. |
| `Region_map::dataspace` | `region_map/region_map.h` | Obtain the managed dataspace for the outer attachment. |
| `Region_map::attach` | same header | Set size, offset, position, write and execute rights. |
| `Region_map::detach` | same header | Remove one complete attachment. |
| `Pd_session::alloc_ram`, `free_ram` | `pd_session/pd_session.h` | Acquire and release a RAM dataspace. |
| `Mutex::Guard` | `base/mutex.h` | Serialize access to native bookkeeping. |

### Worked example and pseudocode

For page-aligned request length L and power-of-two alignment A at least one page P, an outer extent of L + A − P suffices. The outer address is already page aligned. Its distance to the next aligned address is therefore at most A − P. Remember both the outer address and aligned base. A page at relative offset x is attached at `base - outer + x` in the nested map. A RAM chunk beginning at offset c supplies the bytes at `x - c`. Mixing these two offsets produces a working test when padding is zero and a misplaced page on a later launch.

```text
reserve(request)
    identify the main code reservation at Gin
    reserve enough virtual space for alignment
    attach the managed map with execution allowed
    publish the aligned interval with all pages absent
    return its base

change(interval, requested_rights)
    lock the reservation
    check ownership and page boundaries before indexing
    for each page in the interval
        find its backing slot and previous rights
        if the rights are unchanged, continue
        if access is needed, acquire missing backing
        if the page was present, remove its old attachment
        if access is needed, attach with the new rights
        record the resulting rights and occupancy
    release every newly empty backing object
    record operation and resulting counts

decommit(interval)
    remove access to the specified pages
    clear retained fragments before they become usable again
    return backing objects with no remaining users
```

Fresh RAM dataspaces are cleared by Genode. A partially occupied object needs separate care. Suppose pages zero and two share an object and page zero contains bytes from a previous compilation. After decommitting zero, page two must remain valid. A subsequent recommit of zero must provide fresh contents. Possible implementations include clearing through a short writable mapping while the page is inaccessible to the caller, or clearing before detaching a writable page. Never write directly through a read-only mapping.

A lock serializes native bookkeeping. It cannot stop a different core executing code. Honor V8's synchronization when changing an existing attachment. Avoid remapping pages whose rights already match. Keep allocator-internal state independent of libc heap allocation. A native call that reenters the allocator under its own lock can deadlock. Keep exceptions inside the native implementation. Once an interval belongs to this allocator, never pass a failed operation on it to the unrelated libc allocator.

## 5. Build and observe the change

The Genode checkout is `sculpt-lab/source`. The research checkout contains sibling docmgr tickets. Keep temporary artifacts in `sources/local` and reproducible commands in `scripts` of GENODE-052. Start long builds and replay sessions in tmux. Do not run concurrent packers against the same depot.

1. **Trace the unmodified behavior.** Compile a diagnostic Gin object using its Ninja command. Instrument reservation, permission changes, recommit, decommit, discard and release. Keep relative offsets and operation sequence numbers. Avoid pointers, document text and model configuration in exported events.
2. **Produce the test image.** Follow GENODE-051's `04-build.sh` and `07-tag-callers.py` for the private translation unit and thin archive technique. Use the existing `blink_window/target.mk` and GENODE-019's `05-pack.sh` to package Atlas and Fleet together. Preserve the regular binary and verify restoration. A complete engine rebuild is unnecessary for a single changed translation unit when the rest of the graph is unchanged.
3. **Establish the native path.** Add the tracked Gin patch, compile the native operations with the lab's Genode toolchain and test an explicit reserve, commit, protect, decommit, recommit and free sequence. Test a shared backing object with a surviving neighbor. Build the ordinary source configuration as well as the diagnostic one.
4. **Exercise the desktop.** Use GENODE-049's `01-replay.py` with `--hold-stop` and the existing GENODE-010 recorder. Launch six applications, edit a note, stop Tasks, observe a held interval and relaunch it. Use the local Relay fixture. Check the display capture and the guest logs for mapping errors. Exercise generated code repeatedly in a controlled fixture.
5. **Compare the accounts.** Count the first six live graphical processes once at the full checkpoint. Associate later Tasks activity with a new lifetime. Keep Atlas separate because its RAM is outside Fleet. Use an equivalent control with the same instrumentation when estimating a delta.

The lab's Chromium overlay is generated by `repos/gems/experiments/blink/configure.py`. Its ordinary build script points Ninja at `third_party/blink/genode:document` and uses the Genode depot build for the final link. To inspect a translation unit, first locate the actual target in the local graph.

```sh
cd build/blink/out
ninja -t commands obj/gin/gin/v8_platform_page_allocator.o | tail -1
ar t obj/third_party/blink/genode/libdocument.a | grep v8_platform_page_allocator
```

## 6. Design the measurement before reading the numbers

For a fixed physical allocation unit B, if n backing objects are currently allocated then their total cost is n × B. The count of accessible bytes is the number of accessible pages times P. Their difference measures internal fragmentation in backing. The PD reading also includes other allocations and region metadata. Host RSS covers the entire QEMU process and may remain high as Genode internally reuses pages.

```text
V8 events ----> guest serial ----> SQLite recorder
                                       |
Fleet child reports -------------------+
                                       |
                            join by process lifetime
                                       |
                          aggregate and export to Tap
```

The new board belongs in the existing `sculpt-mem` store. Preserve the previous board. Give the new one a distinct identifier and a selector for the application. An operator needs a cross-window comparison, a chronological view of backing and a way to inspect individual page operations. Use the recorder sequence for ordering. Batch upload times describe the export. Keep the original observations available under `sources` for an offline review.

Before publishing, check the following relationships.

- Accessible bytes cannot exceed backing. Count an object only once even when many inner pages reference it.
- A guard page must retain no access. A surviving neighbor must preserve its contents through decommit of another page.
- An engine permission change is distinct from allocating fresh physical RAM. Track both.
- A full-desktop difference is meaningful only with corresponding process lifetimes. Use SQLite and the existing child report format to perform this match.
- Both the browser UI and the command-line board validation should be interpreted according to what they actually exercise. A correct data query alone says nothing about real machine-code execution.

## 7. Review order and later work

Begin code review at the Gin condition that accepts the reservation. Follow a nonzero offset through native address translation. Inspect the execute flag at both mapping levels, the clear operation on a retained object and the final teardown. Then check that the saved report uses the same process epochs as the plots. These checks connect a single page to the number a desktop user sees.

### Later

- Fault-driven backing could cover engines that make large areas accessible early. It adds a pager and fault policy beyond this explicit-commit experiment.
- Worker V8, the Internet browser and other architectures need separate traces because they use different builds.
- Long-duration browsing and physical-machine testing need workloads beyond the deterministic desktop replay.
