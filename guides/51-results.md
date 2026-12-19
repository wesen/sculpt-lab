# Tracing a 64 MiB allocation from Blink to Genode

A small HTML document in Sculpt can have a JavaScript heap smaller than 3 MiB and a component RAM charge above 140 MiB. When the window first appears, the natural questions are which subsystem asked for that memory, how much of it is backed by RAM, and how much is holding useful application data. The answers depend on where one takes the measurement.

I instrumented the six application windows of the Atlas desktop. Each window made **one 67,108,864-byte request** while its main V8 isolate started. This request is for the V8 code range. It arrives before the renderer installs the application's document. The JavaScript source in the application did not ask for an array of that size. The allocation came from V8's own heap setup while it initialized the isolate from a snapshot.

The initial clue was a 64 MiB mapping in an object file from PartitionAlloc. The important result was identifying the caller above PartitionAlloc. V8 asks for a contiguous region of virtual addresses. The Chromium embedder directs that request through a page allocator whose Genode implementation can obtain physical backing for the whole region. This article describes the evidence, a controlled change to the size of the reservation, and the distinction between saving memory by limiting capacity and saving memory by changing how that capacity is provided.

![The Observatory allocation inspector showing a Relay process and the path to its largest mapping](../ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/screenshots/allocations.png)

*Figure 1. A single startup request appears in several measurements. The lower panel groups intercepted calls by origin. The inspector shows the surviving call frames for one request. The horizontal bars near the top show child account charges in a later report. Each has its own reporting boundary.*

## 1. A window, a worker and an isolate

The desktop in this experiment runs Sculpt on the Genode base-hw kernel inside an x86-64 QEMU guest using KVM. The guest has two virtual CPUs and 12 GiB of RAM. Atlas is a window manager whose shell uses Blink. Fleet is the supervisor responsible for application launches. It starts each graphical application as two children. One runs application logic in a standalone V8 process named `js_service`. The other runs a Blink document in `blink_window`, which embeds Chromium's V8. The two communicate through Genode services.

An isolate holds an independent V8 runtime. It owns the state needed to execute JavaScript, including its heap and runtime metadata. V8 can host multiple contexts inside one isolate. Here each application view is a separate operating-system component, with an independent address space and a newly initialized isolate. Sharing an executable in the ROM service lets multiple windows map the same instructions. It does not merge the runtime instances or share their heaps. Even identical addresses in two address spaces can refer to different memory objects.

A full replay starts six windows and eight workers. The indexer and credential vault are headless. Atlas, the executable cache and the other Sculpt services are outside this count. The experiment uses fixture responses for Relay. The workload includes a Desktop Notes edit, an input action, timed idle periods, closing Tasks, a period while Tasks remains closed and a fresh Tasks launch. The browser used to visit arbitrary remote sites is outside the experiment.

```mermaid
flowchart TD
    A[Atlas shell] --> F[Fleet manager and nested init]
    F --> W[Relay worker]
    F --> V[Relay window]
    W --> S[Standalone V8 isolate]
    V --> B[Blink main thread]
    B --> G[Gin isolate holder]
    G --> E[Embedded V8 isolate]
    E --> R[Code range]
    E --> J[JavaScript heap pages]
    B --> C[Garbage-collected C++ heap]
    V --> P[Private pixel buffer]
    V --> D[GUI framebuffer mapping]
```

The measurements below are from `stack51` unless another recording is named. PD means protection domain. RAM is the charge reported for the child account. Caps counts capabilities in use. The two heap columns describe engine observations at the first presentation. The PA column describes backing in the patched native PartitionAlloc pool at that same point. The PD and capability columns use the full desktop report several seconds later.

| View | PD MiB | Caps | JS used MiB | C++ GC used MiB | PA backing MiB |
|---|---:|---:|---:|---:|---:|
| Relay | 158.39 | 198 | 3.85 | 1.57 | 13.00 |
| Monitor | 147.51 | 168 | 2.59 | 1.13 | 7.50 |
| Notebook | 141.12 | 151 | 2.62 | 1.13 | 7.50 |
| Files | 140.75 | 150 | 2.59 | 1.13 | 7.50 |
| Tasks | 140.61 | 148 | 2.59 | 1.13 | 7.50 |
| Desktop Notes | 119.63 | 121 | 1.54 | 1.13 | 3.50 |

A measurement of 3.85 MiB of used JavaScript heap in Relay is compatible with a much larger RAM charge. The heap statistic counts used space in the V8 heap. The child account includes loader allocations, runtime state, stacks and buffers. The allocator can also retain pages that contain no live objects. Adding the last three columns to the PD column would count some bytes twice and mix sampling times.

## 2. Distinguishing allocation mechanisms

The word allocation describes several operations in this system. An engine can request a virtual address interval. An allocator can satisfy that request from storage it already owns or obtain another dataspace from Genode. A region map can attach all or part of an object. A subsystem can allocate smaller objects within the range. Each step has a different lifetime.

The code in `repos/base/src/lib/ldso/include/file.h` maps eligible read-only segments directly from ROM. For each writable segment it obtains a private RAM dataspace, copies the file contents and clears any remaining memory. In the original `wired49` image the principal writable segment of `blink_window` occupied 19,121,188 bytes before rounding. Including five direct runtime libraries gives 22,405,120 bytes of page-rounded writable segments per process. This is an ELF estimate using the packaged inputs, not a complete census of the loader.

The program then constructs the GUI connection and a private software raster. A single opaque pixel occupies four bytes. Relay needs 1,440 × 900 × 4 bytes, or 4.94 MiB. Each of the other five windows needs 800 × 768 × 4 bytes, or 2.34 MiB. The renderer draws into the private buffer and compares rows for selective presentation. It also maps a buffer supplied by the GUI service. A mapping alone cannot establish which party pays for a dataspace.

The native PartitionAlloc pool is a third mechanism. The port reserves a virtual interval and acquires smaller RAM dataspaces when pages become accessible. One backing chunk for a window is 512 KiB. The configured 512 MiB pool size and the actual backing are quite different. This implementation handles a specific reservation for PartitionAlloc's own core pools. The code checks the allocation tag, size, accessibility and hint. A V8 request tagged `kV8` can pass through the same page allocator while bypassing this special case entirely.

There is also the ordinary C heap. `Libc::Kernel` constructs a Genode heap for `init_malloc`. Small allocations can use slabs built on that heap. Anonymous `mmap` uses a separate allocator whose expansion path acquires a RAM dataspace. Instrumenting the two POSIX entry points `mmap` and `munmap` observes an important subset of the work. It misses allocations made directly through native RAM APIs, pooling inside an allocator, and calls made internally by an independently linked library.

## 3. From the first frame back to platform startup

A useful phase boundary is a point where the component can read its own resource account. The diagnostic build takes readings at the window entry point and after the major operations in the existing startup procedure. It obtains `env.pd().stats()` outside the allocator wrappers. The wrapper only accumulates counts and bounded stack observations. Synchronous logging inside every memory request would change the timing of subsequent work and could reenter the allocator.

| Relay checkpoint | Charged MiB | Change MiB | Anonymous requests so far MiB |
|---|---:|---:|---:|
| Window entry | 30.86 | — | 0.00 |
| GUI ready | 31.03 | 0.17 | 0.00 |
| Raster allocated | 35.97 | 4.95 | 0.00 |
| HTML read | 38.48 | 2.50 | 0.00 |
| Platform initialized | 117.91 | 79.43 | 67.125 |
| Document installed | 157.14 | 39.23 | 74.00 |
| Frame 1 | 157.67 | 0.53 | 74.50 |
| Frame 12 | 160.98 | 3.31 | 76.26 |

Differences use raw observations before rounding. The first row already includes bootstrap activity. The raster step closely matches the predicted pixel payload and occurs without an intercepted mapping. The largest increase occurs between reading the HTML and installing the document. This is a useful location because it excludes the individual document's initial script activity.

The platform checkpoint recorded 19 successful mappings, 70,385,664 anonymous bytes, 10,960,896 file-mapping bytes and zero successful unmaps. Repeating the measurement in the other five windows produced the same request sizes at that checkpoint. The sum of the two request volumes is 77.578125 MiB. The PD increase for Relay was 79.43 MiB. The agreement in scale helped select the next probe. The two values describe different mechanisms, so the remaining difference cannot be assigned to a specific allocator from this comparison alone.

## 4. Why a mapping from PartitionAlloc is a V8 request

To identify the requesting code, I first used the linker to intercept references to `mmap` and `munmap` in the final executable. I then enumerated undefined `mmap` symbols in the prepared Blink archive. Twenty members referred to the function. For each of these members I constructed a copy with the symbol renamed to a group-specific wrapper. I assembled a temporary thin archive with those copies and the unchanged remaining objects. The ordinary GN object files retained their original symbols.

This experiment established that all 67.125 MiB of anonymous mapping volume at platform initialization passed through the PartitionAlloc page allocator. Chromium base issued the 10.453125 MiB of file mapping requests. No direct V8 object issued an anonymous mapping at that checkpoint. That last observation can easily lead to a wrong conclusion. The code in the V8 library delegates page allocation to an interface provided by the embedder.

To identify the caller of the interface, I captured return addresses using Genode's x86-64 `for_each_return_address`. The instrumented process retained only instruction offsets within the image. It did not record arguments, stack contents or mapped memory addresses. The host reconstructed names by adding the ELF image base to each offset and running `addr2line` on the unstripped file. The program subtracts one byte from the return PC so that the lookup identifies the calling instruction rather than the next source location. Before resolving symbols the host reproduced the strip and debug-link steps and checked their output against the SHA-256 manifest of the image.

The largest request retained the following frames, ordered from the outermost surviving caller toward the mapping. Adjacent overloads are condensed.

```text
gin::IsolateHolder::IsolateHolder
  v8::Isolate::Initialize
    v8::internal::Snapshot::Initialize
      v8::internal::Isolate::InitWithSnapshot
        v8::internal::Isolate::Init
          v8::internal::Heap::SetUp
            v8::internal::CodeRange::InitReservation
              v8::internal::VirtualMemoryCage::InitReservation
                v8::internal::VirtualMemory::VirtualMemory
                  v8::internal::AllocatePages
                    gin::PageAllocator::AllocatePages
                      partition_alloc::AllocPages
                        partition_alloc::AllocPagesWithAlignOffset
                          SystemAllocPages
                            SystemAllocPagesInternal
                              mmap
```

The earlier Blink frames are reconstructed from the compiled source. The lab's `StartPlatform` calls `blink::Initialize`. In `third_party/blink/renderer/controller/blink_initializer.cc` that procedure initializes the main thread and calls `V8Initializer::InitializeMainThread`. The latter enters `V8PerIsolateData::Initialize`. The per-isolate data constructs the Gin isolate holder. This distinction matters because the diagnostic record ends after 18 image offsets. The trace shows the V8 and Gin frames directly. The route from the Blink entry point to Gin is source evidence.

The complete trace recorded 359 mappings in seven window lifetimes, counting the Tasks relaunch. Of those, 331 reached the stack-depth limit. A clipped chain can still identify the requesting routine near the mapping. In this build every request in the six original lifetimes matched a known symbol. This gives coverage of the intercepted interface. It gives no count of native allocations that never invoked that interface.

## 5. What the 64 MiB interval is for

V8 stores executable code separately from ordinary JavaScript objects. The code space needs a placement policy. On platforms that use a code range the runtime groups related code in a bounded address interval so that calls between code objects can use relative addressing within a limited distance. The V8 source in `src/heap/heap.cc` states the purpose directly, “so that they can call each other with near calls.”

In this port, `v8/src/common/globals.h` selects `kMaximalCodeRangeSize = 64 * MB` for x86-64 Genode. `Heap::SetUp` consults both the isolate's requirement and the configured code range size. The embedder may supply an explicit size. With no explicit size and a required range, the default is the platform maximum. `CodeRange::InitReservation` establishes the interval. A bounded page allocator can then allocate smaller parts of it as code is needed. A reservation of this size gives no evidence that V8 generated 64 MiB of machine instructions.

This is a property of the current process architecture. Each `blink_window` constructs its own main isolate. Even when an engine configuration offers a process-wide code range shared by isolates, these six processes have separate address spaces. The same numerical address may be reserved in each one. They do not automatically share writable or dynamically generated code. The original six requests therefore amount to exactly 384 MiB of requested intervals. The seventh request belongs to the replacement Tasks lifetime. Adding it to the simultaneous desktop would be incorrect.

The separate `js_service` build links a standalone V8 archive and sets the jitless and lite-mode build flags. We did not intercept the worker in this experiment. The fact that its source tree contains the POSIX fallback does not identify its actual mapping traffic. The distinction between compiled fallback code and the dynamically observed path is the central reason to collect call stacks.

## 6. How the virtual reservation becomes expensive

The public V8 interface in `v8/include/v8-isolate.h` describes `code_range_size_in_bytes` as “The amount of virtual memory reserved for generated code.” A reservation constrains the addresses available for other mappings. A separate question is whether obtaining the range also requires memory for all of its pages.

In `v8/src/utils/allocation.cc` the initial reservation requests either `kNoAccess` or `kNoAccessWillJitLater`. The latter expresses the intent to use pages for generated code later. Gin translates these permissions into PartitionAlloc's configuration. In our compiled version of `page_allocator_internals_posix.h`, after checking for the special native pool, the Genode branch performs this operation.

```cpp
access_flag |= PROT_EXEC;
```

The accompanying comment explains that this port cannot change the access type later using the ordinary `mprotect` path. This line changes what an observer at the C interface can see. Our original experiment counted successful anonymous requests where `prot == PROT_NONE`. It counted zero. A higher-level no-access request can still reach this site with a nonzero flag after translation. The counter is correct for its location and insufficient to answer the question about V8's original intent.

Genode libc's anonymous mapping path selects a pool, allocates an aligned block and calls `bzero` for the rounded length. The block allocator first tries its free ranges. If these cannot satisfy the request, `Dataspace_pool::expand` acquires backing memory and attaches it. The cost has two aspects. The allocation can consume more RAM than the engine has populated with objects, and clearing the memory can require work proportional to the entire request. A later logical free makes a range reusable by this allocator. No immediate release of every underlying dataspace follows from that operation.

A smaller code range is a useful intervention because it changes the size of a specific, identified request. We can compare the PD charge immediately around the call instead of inferring it from aggregate Linux memory readings. Another useful control is the raster allocation. That increase takes place in the same component but does not pass through the mapping wrapper.

## 7. Sorting the other calls by purpose

Memory diagnostics are most useful when they name both the immediate API and the subsystem that requested the service. A single counter called PartitionAlloc would combine V8 heap pages, C++ garbage-collection metadata and the code range. The table below groups the 310 intercepted requests through first presentation in the six initial window lifetimes of `stack51`. These are cumulative requested lengths. The Tasks relaunch is excluded.

| Requester | Calls | MiB | Function of the storage |
|---|---:|---:|---|
| V8 code range | 6 | 384.00 | Contiguous executable address interval |
| ICU | 6 | 61.34 | Internationalization data from a file |
| FreeType | 72 | 32.30 | Font file reads during face discovery |
| V8 heap pages | 117 | 29.25 | Chunks supplied to V8's memory allocator |
| C++ GC pages | 64 | 8.00 | Normal pages for garbage-collected C++ objects |
| Skia | 17 | 7.58 | Files mapped by the stream reader |
| C++ GC metadata | 6 | 3.00 | Type information for tracing and finalization |
| V8 read-only pages | 6 | 1.50 | Read-only heap initialization from the snapshot |
| Resource packs | 12 | 1.38 | Blink resources and localized strings |
| Discardable cache | 4 | 0.58 | Storage requested by Chromium's discardable allocator |

The shape of the initial request sequence offers additional evidence about the platform phase. One trace has a 524,288-byte C++ GC information table, seven requests for 131,072-byte normal pages, one 64 MiB code range and seven 262,144-byte V8 pages. Together these account for the 67.125 MiB of anonymous requests before document installation. The three file mappings are 10,719,232 bytes for ICU and 8,192 and 233,472 bytes for the resource packs. Their sum is 10,960,896 bytes. The figures agree with the independent aggregate counters.

Each classification is based on a symbol in the captured chain. For example, the read-only page contains `MemoryAllocator::AllocateReadOnlyPage` and `ReadOnlyDeserializer::DeserializeIntoIsolate`. A normal C++ heap request contains `PageBackend::TryAllocateNormalPageMemory`. A FreeType trace contains `FT_Stream_Open` above Fontconfig's scan functions. This last group illustrates the danger of interpreting allocation volume as residency. Repeatedly opening and releasing the same font file can produce substantial mapping traffic without leaving all those mappings alive at once.

## 8. A controlled test of the code range

For a first experiment the simplest independent variable is the size that the embedder passes to the isolate. The baseline had a measured 64 MiB request. The comparison sets half that value in a private copy of Gin's `isolate_holder.cc` immediately after the standard constraints initialization. The purpose of halving the value is to obtain an unambiguous 32 MiB signal per view, large relative to normal fluctuations. It is not a proposed production limit.

```cpp
params->constraints.ConfigureDefaults(
    base::SysInfo::AmountOfPhysicalMemory(),
    base::SysInfo::AmountOfVirtualMemory());
params->constraints.set_code_range_size_in_bytes(32ULL << 20);
```

I built the modified translation unit with the flags from the existing Ninja command, inserted it into a separate thin archive, and linked the same measurements into the executable. All six windows obtain that executable. The shell uses it as well, so the predicted change in the inner Fleet accounts is distinct from the predicted effect on the entire guest. A direct change of the allocator in libc would have modified every caller and obscured the source of the effect.

Define the platform growth of a window as the PD reading after `StartPlatform` minus the reading after loading the HTML. Compute that quantity independently in each run, then subtract the comparison growth from the baseline growth. If the whole code range contributes to the account, we expect a 32 MiB difference for a single view. If backing is completely sparse and both views use the same pages, the predicted difference is close to zero. A difference in cumulative request volume by itself would not distinguish these cases.

Across six windows the observed reduction during platform initialization was **191.996 MiB**. The table uses MiB for the two platform growth columns and the two full-desktop PD columns. The residual is the measured reduction in platform growth minus the predicted 32 MiB, in bytes. These are two boots with the same fixture on base-hw under KVM, each with two virtual CPUs and 12 GiB of guest memory.

| View | Growth at 64 | Growth at 32 | Residual (B) | Full at 64 | Full at 32 |
|---|---:|---:|---:|---:|---:|
| Desktop Notes | 79.422 | 47.426 | −4,096 | 119.63 | 87.63 |
| Files | 81.922 | 49.918 | +4,096 | 140.75 | 108.75 |
| Monitor | 81.918 | 49.922 | −4,096 | 147.51 | 117.76 |
| Notebook | 81.922 | 49.922 | 0 | 141.12 | 109.12 |
| Relay | 79.430 | 47.426 | +4,096 | 158.39 | 126.37 |
| Tasks | 81.918 | 49.922 | −4,096 | 140.61 | 108.68 |

Every view began with exactly the same byte count at the HTML checkpoint in both runs. The subsequent change agreed with the size of the code reservation to within one 4 KiB page per window. Meanwhile, first-frame JavaScript heap usage changed by at most 33,560 bytes in either direction. The two measurements separate the cost of reserving space for executable code from the size of the live JavaScript objects in a newly opened document.

| Measurement in MiB | Original range | Half range | Reduction |
|---|---:|---:|---:|
| Six views at full desktop | 848.00 | 658.30 | 189.70 |
| Remaining Fleet children | 254.79 | 254.79 | 0.00 |
| Fleet at full desktop | 1,102.79 | 913.09 | 189.70 |
| Fleet with Tasks held stopped | 929.11 | 771.09 | 158.02 |
| Fleet after Tasks relaunched | 1,100.89 | 911.13 | 189.76 |
| QEMU RSS near full desktop | 1,964.02 | 1,743.15 | 220.87 |

The full desktop includes work after the platform checkpoint. Monitor accounts for most of the difference between the predicted and observed savings at that later instant. Its charge fell by 29.75 MiB. These samples do not identify the allocation that caused the remaining variation. Holding Tasks stopped removed close to one view's differential. Relaunch restored it. The host RSS measurement covers the whole VM, including Atlas, which also uses the modified executable outside Fleet. Assigning the entire RSS difference to the six views would therefore overstate the effect.

![The smaller code-range request in Relay during the comparison boot](../ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/screenshots/half.png)

Both images completed the independent-window checks, edit, stop, hold and relaunch sequence. This is a single paired experiment. It demonstrates that decreasing the reservation reduces charged memory in this build. It gives no estimate of the largest code footprint of a long-running application or a large web page. The original image retains its 64 MiB setting. The comparison modifies only the experimental executable.

## 9. Separating guest reuse from host residency

A running virtual machine introduces a second allocator below the guest. The QEMU process owns a mapping for guest RAM. In the measured configuration that mapping is backed by a memfd. Linux accounts for pages that have become resident. Genode can put a page back on its own free lists while QEMU still has a resident host page at that guest physical address.

In the earlier `alloc51` recording the sum of Fleet child charges fell from 1,097.79 MiB to 925.39 MiB when Tasks stopped. The replay waited until the worker and view were both absent and held that state for the same ten-second interval used in the other idle phases. Across the ten stopped-state Linux samples, guest memory in the memfd remained at 1,901.19 MiB. A second report while still stopped showed 923.94 MiB for Fleet. Relaunching Tasks increased the amount of guest memory resident on the host by much less than the new child charge.

There are two observations here. The guest stopped charging the retired children, and the host still counted the guest memory as resident. The measurements cannot identify which physical pages a subsequent child received. That would require tracing the lifetimes of the underlying dataspaces or observing equivalent native object identities. In particular, an unchanged Linux RSS does not prove that a component leaked its allocation.

## 10. What replacing the libc path would require

The narrowest implementation change that preserves a 64 MiB address interval is to support separate reservation and commitment for V8's code pages. A single native `pd.alloc_ram(64 MiB)` request would still obtain a large backing object, and the base-hw RAM dataspace creation path clears new storage. Removing the POSIX call would change the interface. Reducing backing depends on changing when pages are acquired and released.

The natural integration point is Gin's implementation of `v8::PageAllocator` in `gin/v8_platform_page_allocator.cc`. It already receives V8's original alignment and permissions. The existing Genode pool supplies a working example of a managed region map with smaller backing objects, a bitmap of present pages and release of empty backing chunks. The native pool in this lab is designed for non-executable data. Its chunk size, permissions and lifetime rules cannot simply be applied unchanged to generated code.

```text
reserve(length, alignment)
    obtain an aligned virtual interval in a managed region map
    remember ownership and the current access policy

commit(range, permission)
    validate that the operation belongs to the reservation
    obtain RAM for absent pages
    attach with the requested rights
    record newly backed bytes

change_access(range, permission)
    coordinate the transition with engine users of these pages
    update mappings while preserving their contents

decommit(range)
    remove access and return unused backing
    preserve the required zero-on-reuse semantics

release(reservation)
    remove the interval and discharge its remaining backing
```

This sketch leaves several real implementation obligations. `SetPermissions`, `RecommitPages`, `DiscardSystemPages`, `DecommitPages`, `ReleasePages` and `FreePages` must agree on the owner of each interval. A write-to-execute transition must preserve code bytes and apply the current platform's required synchronization. A tail release differs from discarding a range that the engine may recommit. Backing granularity must balance wasted space against capability and mapping costs. The application must continue to obey the engine's executable-memory requirements. None of these functions is a request to discard arbitrary data pages.

The next measurement should be a page-state timeline for just the code range. Count the original requested alignment, access transitions, distinct pages made accessible, high-water backing and actual releases. Compare this against PD growth for the same launch. Then run workloads that generate substantially more code, including extended interactive sessions. An experiment that only boots the desktop can establish the cost of startup. It cannot establish the maximum code capacity an application will need over its lifetime.

## 11. Reading the same experiment in two dashboards

The local [Observatory allocation inspector](http://127.0.0.1:8749/?view=allocations&run=stack51) starts with the nested resource reports. Select **Full** and **Relay**. The window startup table shows how much the component held after loading the HTML and after initializing the platform. Select a row to see the recorded event. The adjacent mapping table is a different projection. Its entries classify the compiled object containing the direct call. Changing the mapping checkpoint from Platform to Frame 1 shows new file mappings from the font and drawing libraries.

The allocation sites panel groups the first-frame calls by the first identified requesting subsystem. Select **V8 code range** to see the call sequence. Select **C++ GC pages** to inspect individual allocations in that group. For a clipped trace the UI says that the outer frames were truncated. The original binary and raw serial stream stay local. The published CSV contains symbolized function names and request sizes.

The [private Tap board](https://apps.slop.f.scapegoat.dev/sculpt-mem/#/b/sculpt-memory) provides a second way to inspect the recordings. Its selected run determines the timeline and startup tables. Its application selector chooses the instance present in the full desktop report. Two comparison tables use that same selection across recordings. **The host chart uses seconds since recorder start.** Batch import times describe the transfer to Tap and cannot be used to infer startup durations.

The board uses six event types. They have deliberately different granularity.

| Event | One row means | Relevant fields |
|---|---|---|
| `host.mem` | One Linux sample | elapsed seconds, QEMU RSS, resident memfd |
| `fleet.report` | One completed operator query | step, label, windows, workers, nearest preceding RSS |
| `window.sample` | One window in the full report | app, epoch, PD, caps, first-frame engine counters |
| `window.phase` | One internal checkpoint | phase order, charged bytes, cumulative mapping lengths |
| `window.caller` | One group of direct calls at first frame | owner, file volume, anonymous volume, largest anonymous request |
| `window.request` | One intercepted request through frame 1 | kind, site, bytes, abbreviated call path |

A request record identifies a call that succeeded. It does not indicate that the region was still mapped when the first frame appeared. Even a series of `munmap` successes cannot be subtracted from cumulative requests by length alone unless the recorder follows the original mapping identity. The functional distinction is visible in the dashboard. The selected application's PD value comes from the most recent applicable account report. The site table aggregates the original request events. The two measurements answer different questions.

### Reproduction

To inspect the results without a toolchain, start with the [baseline run](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/stack51.ndjson), [paired measurements](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/code-range.csv), [symbolized stacks](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/mapping-stacks.csv) and [Tap board](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/scripts/10-memory.js). These files are available independently of the private server. The following example reads the six initial code-range requests and checks their total. It uses the integer byte field rather than the rounded MiB shown on the board.

```python
import json
from pathlib import Path

requests = []
for line in Path("stack51.ndjson").read_text().splitlines():
    event = json.loads(line)
    if event["type"] == "window.request":
        row = event["data"]
        if row["site"] == "V8 code range":
            requests.append((row["app"], row["bytes"]))
assert len(set(name for name, _ in requests)) == 6
assert sum(size for _, size in requests) == 384 * 2**20
```

The scripts assume the prepared x86-64 lab tree, a local GN build, staged Fleet packages and the companion ticket tree. Run the following from the Genode checkout with `T` set to the absolute ticket directory. Use an idle build tree, a fresh output directory for images and unique run names. Each invocation of the build script restores the normal executable and recording patch on exit. Keep the backing image for any overlay still in use.

```sh
bash "$T/scripts/04-build.sh" stack
bash "$T/scripts/05-capture.sh" stack51 stack
python3 -B "$T/scripts/08-symbolize.py" stack51 stack
python3 -B "$T/scripts/09-events.py" stack51 > "$T/sources/stack51.ndjson"

bash "$T/scripts/04-build.sh" half
bash "$T/scripts/05-capture.sh" half51 half
python3 -B "$T/scripts/08-symbolize.py" half51 half
python3 -B "$T/scripts/09-events.py" half51 > "$T/sources/half51.ndjson"
python3 -B "$T/scripts/11-compare.py" stack51 half51
```

The symbolizer needs the unstripped ELF from the matching run. It verifies the identity of the image inputs before installing resolved rows in the closed database. The event exporter checks that the anonymous and file-backed sums each equal the matching phase and caller counters. A mismatch interrupts export. The board source declares the fields it reads. Anyone with access to the private store can inspect its contract and validate its panels without creating a new run.

```sh
slop --server https://slop.f.scapegoat.dev on sculpt-mem board contract sculpt-memory
slop --server https://slop.f.scapegoat.dev on sculpt-mem board check sculpt-memory --data
```

## 12. Source and evidence map

The evidence for the measured behavior is the instrumented Genode desktop. The source paths below refer to the local version used to build it. The lab uses prepared Chromium and V8 trees containing port-specific changes. The 64 MiB constant in particular describes the x86-64 Genode branch of this build.

- [GENODE-051 intern guide](https://github.com/wesen/sculpt-lab/blob/main/guides/51.md) covers the initial account model and native object tracing plan. [GENODE-049](https://github.com/wesen/sculpt-lab/blob/main/guides/49.md) supplies the previous Fleet recorder and executable-sharing experiment.
- [The source overlay](https://github.com/wesen/sculpt-lab/tree/main/genode/repos/gems/experiments/blink) contains the window host, document adapter, pool implementation and patches. `renderer/document.cc` contains `StartPlatform` and `InstallPage`. `pool/pool.cc` contains the existing native page backing scheme.
- [The instrumentation patch](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/scripts/03-probe.patch) adds checkpoints and stack collection. [The object rewriter](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/scripts/07-tag-callers.py) prepares the alternative link. [The symbolizer](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/scripts/08-symbolize.py) verifies artifact identity and resolves return sites.
- In `build/blink/tree`, read `third_party/blink/renderer/controller/blink_initializer.cc`, `bindings/core/v8/v8_initializer.cc` under that renderer, `platform/bindings/v8_per_isolate_data.cc` and `gin/isolate_holder.cc` for the path from Blink startup to the isolate. `gin/v8_platform_page_allocator.cc` implements the V8 page allocator.
- In `build/blink/tree/v8`, read `include/v8-isolate.h` for the public resource constraint, `src/common/globals.h` for the platform constant, `src/heap/heap.cc` for the setup decision, `src/heap/code-range.cc` for the range and `src/utils/allocation.cc` for the reservation. The native allocator fallback lives in `src/base/platform/platform-posix.cc`.
- The Genode implementation sites are `repos/libports/src/lib/libc/file_operations.cc`, `libc_mem_alloc.cc` in the same directory, `repos/base/src/core/ram_dataspace_factory.cc` and `repos/base-hw/src/core/ram_dataspace_support.cc`. The backtrace walker is `repos/os/include/os/backtrace.h` with its x86-64 specialization.
- [The measured artifacts](https://github.com/wesen/sculpt-lab/tree/main/ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/) include the original loader analysis, host samples, per-request frame names, run exports and screenshots. The [console](https://github.com/wesen/sculpt-lab/tree/main/ttmp/2026/12/18/GENODE-013--whole-system-profiling-for-sculpt-on-sel4-and-qemu/scripts/console) uses read-only queries against the recorder. Code offsets, model credentials, raw console logs, build outputs and VM images are excluded from these published data files.
