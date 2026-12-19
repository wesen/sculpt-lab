# How six Blink windows use 2.5 MiB of RAM for 384 MiB of V8 code space

When Monitor opened on the Sculpt desktop, a blue bar labelled `monitor` reached 464 MiB. The process table inside the guest gave Monitor a much smaller number. At this particular instant Monitor's graphical process used 76.35 MiB. The bar summed the charges of all six graphical processes after the action named on the horizontal axis. It rounded 463.71484375 MiB to the nearest whole MiB.

The distinction matters because it changes the engineering question. If Monitor alone had used 464 MiB, we might have studied its document or the cost of drawing a large table. The process breakdown instead showed that every open application had a substantial memory cost. Even the smallest application started an independent Blink engine and a V8 isolate. An earlier experiment had identified one particular allocation that occurred in every single process, before the application installed its HTML.

This article follows that allocation from the address range V8 requests through the pages that Genode makes accessible. The implementation is now part of the source-built Blink window component. The six views still obtain **384 MiB of combined virtual code capacity**. They required **2.50 MiB of RAM dataspaces for that capacity** at the full desktop checkpoint. The corresponding reduction in the RAM charged to Fleet was **376.45 MiB** in a paired run. The experiment also exposed an ordering problem in the recorder and a distinction between memory retained by a guest and memory resident in its host.

![The ordinary release boot. Monitor shows 14 children and 724.5 MiB charged to Fleet.](../ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/screenshots/release52.png)

*Figure 1. The release image runs without the code-range probes. Monitor shows the six graphical components, their six corresponding services, the indexer and the credential service. The Atlas shell that draws the desktop is outside this group.*

## 1. The unit of measurement is a process lifetime

The desktop has a separate application service and document for each visible application. A service runs the application's logic under the standalone V8 runtime. A document process embeds Blink and uses its own V8 instance for page scripts. Both can use JavaScript while having different builds, heaps, memory policies and lifetimes. A headless service can run without a document. A new document has a fresh address space even when another instance of exactly the same binary is already open.

Atlas hosts the window management interface. Fleet manages the application children and reports their resources. The control used Relay, Desktop Notes, Tasks, Notebook, Files and Monitor as the six graphical applications. The credential service and background indexer are additional headless processes. Relay used a fixture for the model service. This workload exercises a complete desktop without making the result depend on the availability or latency of a model provider.

```mermaid
flowchart TD
    S[Sculpt on base-hw] --> A[Atlas shell]
    S --> F[Fleet child accounts]
    F --> W[Six document processes]
    F --> J[Six application services]
    F --> H[Vault and indexer]
    W --> B[Blink and Gin]
    B --> V[V8 code range per process]
    J --> I[Standalone V8 per service]
    V --> R[Genode managed region map]
    R --> D[RAM dataspaces for active blocks]
```

A protection domain, abbreviated PD, contains a process address space and participates in Genode resource accounting. In the lab, `used_bytes` comes from the RAM field for the child in the nested init report. Assigned quota is the capacity available to the child. The used amount records charges against that account. A byte count taken from a memory allocator inside the child describes one mechanism that can contribute to those charges. Adding it to the PD reading generally counts some bytes twice.

The recorder captures a child report around each named operation. The first report at which Monitor is present is named `monitor`. The one after the desktop has run through the idle observation interval is named `full`. The labels `stopped` and `held` describe the immediate and later readings after stopping Tasks. The final `repeat` report contains a replacement Tasks instance. Reusing a name does not preserve the former instance's address space. A launch epoch is the identifier that lets us join the right code requests to each observation.

### Reconstructing the blue bar

For a given checkpoint, select the children whose binary is `blink_window` and sum their used RAM in bytes. Divide once by 1,048,576 for MiB. Independently sum the `js_service` rows to obtain the orange bar. This calculation also supplies a consistency check. Every Fleet child in this fixture belongs to one of those groups.

| Graphical process | After opening Monitor (MiB) | After idle (MiB) | Private paint buffer (MiB) |
|---|---:|---:|---:|
| Desktop Notes | 55.754 | 55.754 | 2.344 |
| Files | 77.121 | 77.121 | 2.344 |
| Monitor | 76.348 | 81.645 | 2.344 |
| Notebook | 77.496 | 77.496 | 2.344 |
| Relay | 99.754 | 99.754 | 4.944 |
| Tasks | 77.242 | 77.242 | 2.344 |
| **All six** | **463.715** | **469.012** | **16.663** |

The difference between those two blue bars is 5.296875 MiB. In this run Monitor accounts for the entire change at the resolution of the reports. The other five readings were unchanged. The measurement identifies a process and a time interval. It does not establish which of Monitor's internal allocators expanded.

The eight workers accounted for 254.7890625 MiB at both checkpoints. At `monitor`, the corresponding Fleet total was 718.50390625 MiB. At `full`, it was 723.80078125 MiB. All four quantities are visible on the [executable memory board](https://apps.slop.f.scapegoat.dev/sculpt-mem/#/b/sparse-code) in the private Tap store. The [public recording](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/sparse52.ndjson) contains the input rows to reproduce them offline.

## 2. How much of that memory contains pixels?

The window host in `repos/gems/experiments/blink/src/app/blink_window/main.cc` declares its area before it asks for a GUI buffer. Relay's workbench uses 1,440 by 900 pixels. The other five applications in this fixture use 800 by 768. Their startup records confirm those dimensions. For each of these windows the host computes a byte count by multiplying the width, height and size of a 32-bit pixel.

There are two distinct storage objects in the presentation path. A private raster receives Blink's software paint. A GUI framebuffer receives changed pixels. The process obtains the framebuffer through the GUI session and attaches its dataspace. It obtains the private raster from its own RAM allocator. These two operations make the same amount of pixel storage accessible to the process but involve different resource accounts.

```text
Blink paint record
    |
    v
Skia wraps a writable XRGB buffer
    |
    v
Private raster in the window PD
    |
    | compare and copy changed rows
    v
Framebuffer supplied through the GUI session
    |
    | refresh the affected region
    v
Desktop composition and display
```

The window requests a framebuffer with alpha disabled. Genode's GUI quota calculation includes two additional bytes for alpha and input masks when alpha is enabled. They do not apply to these framebuffers. Stride in the host paint call is width times four. The resulting private raster calculation in bytes is

```text
Relay                 1440 × 900 × 4     =  5,184,000
Five smaller windows  5 × 800 × 768 × 4  = 12,288,000
Total private raster                        17,472,000
Total in MiB                                16.66259765625
```

This is 3.59% of the 463.71 MiB charge. Counting the full payload of the second set of buffers as well gives 33.3251953125 MiB of pixel content. One should not subtract the second set automatically from the blue bar. The GUI connection transfers session quota and receives an attachment to a server-provided dataspace. Counting attached bytes and identifying the owner of physical RAM are different operations.

An independent check comes from the earlier `stack51` instrumented boot. The six process accounts summed to 185.09375 MiB at the initial checkpoint. They had reached 186.1015625 MiB after GUI setup and 202.765625 MiB after the raster allocations. The second difference, 16.6640625 MiB, agrees with the payload calculation to within a page. The extra 1,536 bytes follow from rounding Relay's 5,184,000-byte request up to a multiple of 4,096. That earlier recording provides a way to verify the accounting interpretation without assuming that every byte visible to the window was charged to it.

There can also be images, fonts, paint records, transient surfaces and other graphics data inside the renderer. The experiment did not measure all of these individually. What it resolves is a narrower and useful question. The two explicit sets of window pixel buffers have a combined payload far below the total process charge.

### Costs already present before painting

The earlier initial reading averages 30.85 MiB per view. The executable itself has both read-only text and a writable load segment. The read-only portion can come from a shared ROM dataspace. The loader has to establish private writable state for each process. In the tested release the writable load segment has 19,260,772 bytes of in-memory extent, including the zero-initialized part. That is about 18.37 MiB per instance before considering libraries. Segment lengths are useful for calculating an expected contribution. They do not constitute a direct count of the unique RAM objects at runtime.

A second measurement, from the live native PartitionAlloc data pool, gave 46.5 MiB across the six views at first paint. This pool backs ordinary Chromium allocations. Its figure can already contain data attributed to other categories by higher-level tools. The total taken before the GUI, the first-frame pool observation and the later process charge occur at different checkpoints. A pie chart assembled from those observations would imply that all the categories were measured at one instant and were disjoint. Neither condition has been established.

## 3. Why a JavaScript runtime reserves executable addresses

V8 stores generated instructions in areas that need executable permission. On the x86-64 configuration used here, it groups code in a bounded address interval so that related code objects can use relative calls. In the port's `v8/src/common/globals.h`, the maximum code range for this configuration is 64 MiB. The main isolate in each of our views uses that maximum when the embedder has not supplied a smaller constraint.

The word *range* describes a set of addresses. It says nothing about how many of those addresses contain instructions. An allocator can choose an interval at startup, leave most of the pages inaccessible, and later assign portions to the compiler. It must preserve the positions on which the engine relies. A later call can also release pages while keeping the larger interval available for reuse.

The original stack trace identified the following path in the local Chromium tree.

```text
Blink initializes its main-world V8 isolate
    Heap::SetUp
    CodeRange::InitReservation
    VirtualMemoryCage and VirtualMemory
    gin::PageAllocator::AllocatePages
    partition_alloc::AllocPages with PageTag::kV8
    Genode libc anonymous mmap
    aligned allocation and zeroing
```

The last software layer recognized an anonymous mapping request and supplied memory for its whole extent. The page allocator in Gin had received a more specific instruction, `kNoAccessWillJitLater`. V8 had enough information to describe future executable use while requesting no immediate access. Once the translation into the Genode POSIX path had occurred, the original distinction was harder to recover.

The [earlier constraint experiment](https://github.com/wesen/sculpt-lab/blob/main/guides/51-results.md) reduced the range from 64 to 32 MiB. The increase in charged RAM during platform setup fell by 32 MiB per view to within one page. That experiment confirmed the cost of reserving the range by changing its size. This experiment instead restores the original capacity and changes the supply of RAM.

### Which programs use the new allocator?

The supported input is the first matching main code reservation of the 64-bit Genode Blink window executable. The gate checks both the permission class and the exact code-range capacity. Registration of the native environment is restricted to the window build. Reservations for ordinary heap data continue through the previously selected allocator. The native data pool for PartitionAlloc remains independent. The separate browser and the standalone worker engine have not been converted by this change.

The scope follows the measured workload. A universal replacement for anonymous mapping would affect file data, ordinary allocations, browser processes and code ranges with other constraints. That would make it difficult to establish why a given charge had changed. The selected intervention keeps the accepted API surface small enough to check every observed request.

The current build shares the `blink_window` executable between Atlas and the Fleet documents. Atlas therefore uses the allocator when it creates its own code range. Its readings are recorded separately. This explains why the entire virtual machine can show a larger change in host residency than the six Fleet views can explain.

## 4. Constructing a virtual interval with Genode

Genode provides physical backing through RAM dataspaces. A capability authorizes a client to refer to such an object. A region map records where objects are attached and which accesses each attachment permits. Genode also allows a region map to be represented by a dataspace capability. The [Genode Foundations chapter on core](https://genode.org/documentation/genode-foundations/25.05/architecture/Core_-_the_root_of_the_component_tree.html) calls these objects “managed dataspaces”.

This last capability supplies the missing operation. A process can attach an entire region map into its address space, leaving the map's interior empty. A second attachment inside the map can later give a page real contents. Unpopulated intervals still occupy their intended positions. The component can detach a page without moving adjacent pages.

Genode can also deliver a fault signal when an access cannot be satisfied. A pager can then determine whether the fault should be resolved, supply backing and let execution continue. This is useful when an application has no explicit way to announce which parts of its region it will use. Here V8 has exactly such a mechanism. It calls the page allocator when the available part changes. The implemented policy is **explicit commitment**. The code does not install a service that satisfies arbitrary first-touch faults. Leaving this distinction intact is particularly important for guard pages.

The memory management mechanism belongs to the guest. The base-hw pager passes mapping rights into the underlying page table implementation. The same Genode interfaces are available without a Linux host process. All the results reported here were obtained under KVM. They establish the behavior of the guest implementation on that platform. Booting a physical machine would be a separate hardware validation.

### Establishing the address

Let P be the smallest page size, A the required alignment and L the length of the requested interval. A is a power of two and at least P. A page-aligned address can be at most A − P bytes below the next multiple of A. Consequently the allocator can reserve L + A − P bytes, attach the managed dataspace, and align the usable base within it. The additional bytes reserve address space for alignment. They do not need RAM backing.

For the actual request P equals 4,096, A equals 262,144 and L equals 67,108,864. The outer map therefore spans 67,366,912 bytes. Its usable interior always has room for the 64 MiB interval. The raw outer address never needs to be exported.

```text
outer address                    aligned base
      |                                |
      v                                v
      [          padding               | usable interval ... ]
                                       |
                                       + x = address of a code page

nested map position   = aligned base - outer address + x
RAM dataspace offset  = x modulo the backing unit size
```

The two offsets serve different purposes. The map position identifies which virtual address an access will use. The RAM offset locates the bytes within the backing object assigned to that portion of the range. A test that happens to receive an already aligned outer address can conceal an incorrect map offset. The implementation stores both the start of the outer region and the aligned base.

The outer mapping must admit execution. The convenience constructor for ordinary attached dataspaces uses a non-executable mapping. In `repos/base/src/core/include/region_map_component.h`, Genode computes the intersection of rights at each layer. Granting execution to an inner page cannot override a restriction on the outer attachment. The code allocator therefore requests an executable outer attachment explicitly and selects the rights of each populated page separately. The ordinary Chromium data pool retains its original non-executable mapping.

## 5. Deriving the allocation unit from one trace

The trace records page operations in bytes relative to the base of the reservation. The first two records specify the size and alignment. The next four requests describe a single V8 code allocation. The following table uses KiB to make the boundaries visible. A KiB is 1,024 bytes.

| Step | Operation | Offset (KiB) | Length (KiB) | Requested mode | Accessible after (KiB) | Backed after (KiB) |
|---|---|---:|---:|---|---:|---:|
| 1 | Reserve | 0 | 65,536 | Inaccessible, future JIT | 0 | 0 |
| 2 | Report alignment | 0 | 65,536 | 256 KiB alignment | 0 | 0 |
| 3 | Set permissions | 0 | 8 | RW | 8 | 256 |
| 4 | Set permissions | 8 | 4 | None | 8 | 256 |
| 5 | Set permissions | 12 | 240 | RWX | 248 | 256 |
| 6 | Set permissions | 252 | 4 | None | 248 | 256 |

Step 2 carries a property of the first request and does not allocate a second range. The table reconstructs it from the raw trace. The board omits that extra metadata row and keeps the original sequence numbers. At step 3 the allocator obtains a 256 KiB RAM object and makes two of its pages writable. At step 5 it maps another 60 pages from the same object. The two guard operations describe locations that stay inaccessible. A hole in the mapping can protect a boundary even though space for that page exists inside the RAM object.

```text
Page number       0      1      2        3 ... 62        63
              +------+------+------+-----------------+------+
Access        |  RW  |  RW  | none |       RWX       | none |
              +------+------+------+-----------------+------+
Purpose       |  header     | guard|   code body     | guard|
              <--------------- 256 KiB --------------------->
```

The port requests permission to read, write and execute the body simultaneously. This is the observed behavior of the current V8 build. The integration also implements read-only and read-execute attachments. It preserves bytes across ordinary transitions and uses a non-executable writable mapping for clearing. The implementation does not impose a global write-xor-execute policy. An engine and OS design that enforces such a policy must coordinate how the compiler writes code and when execution is permitted.

### Why one dataspace per 256 KiB?

A single 64 MiB object would be easy to address but would allocate the full backing at the first request. At the opposite extreme, one RAM dataspace per 4 KiB page would require as many as 16,384 backing capabilities when the range is full. The lab processes operate with much smaller capability budgets. One object per measured 256 KiB allocation unit bounds this part of the count at 256. Region metadata and service connections still need capacity of their own.

The granularity of the attachment is independent of the granularity of allocation. Genode removes an entire attachment when the caller detaches it. The implementation makes one attachment per accessible 4 KiB page. Removing one guard or changing an interior page can then leave a neighboring page untouched. This choice costs additional calls and metadata. The deployed program requests region-map metadata as it needs it, using the quota upgrade sizes already employed by Genode's RM connection.

At the ordinary full checkpoint, the six views held ten backing objects. In this layout, each active unit has 62 accessible pages and two guard holes. The corresponding calculations are

```text
Backing             10 × 256 KiB      = 2,560 KiB
Accessible          10 × 62 × 4 KiB   = 2,480 KiB
Guard positions     10 ×  2 × 4 KiB   =    80 KiB
Executable bodies   10 × 60 × 4 KiB   = 2,400 KiB
Writable headers    10 ×  2 × 4 KiB   =    80 KiB
```

The 2,400 KiB figure counts the pages where machine instructions could execute. It supplies an upper bound on occupied code bytes inside those bodies. It does not report how many bytes contain instructions or how often they ran.

## 6. The operations that preserve a reservation

The public V8 interface is defined in `v8/include/v8-platform.h`. Our changes are concentrated in [the Gin patch](https://github.com/wesen/sculpt-lab/blob/main/genode/repos/gems/experiments/blink/patches/gin/v8_platform_page_allocator.cc.patch), [the boundary declarations](https://github.com/wesen/sculpt-lab/blob/main/genode/repos/gems/experiments/blink/pool/code.h) and [the native implementation](https://github.com/wesen/sculpt-lab/blob/main/genode/repos/gems/experiments/blink/pool/code_range.h). The Genode implementation stores its state alongside the existing Chromium pool. It uses separate region maps and page information for code. Keeping native headers out of Gin lets the two pieces build with their existing compiler environments.

On allocation, Gin checks the request class and length. If the matching window is available, `Genode_code::reserve` constructs the managed map and returns the aligned base. For later operations, `Genode_code::apply` checks the address and length against the active interval. The boundary distinguishes a request for another allocator from a request this allocator owns but cannot satisfy. This prevents an unsuccessful operation on a managed interval from being retried on an unrelated libc object.

A block contains a RAM capability and its live page count. A page contains its current permission mode and a bit recording whether its old contents require clearing. Two counters track the number of bytes mapped and the number backed. A mutex serializes modifications and makes these counters meaningful at the end of each operation. The following pseudocode omits the native API calls so that the state transitions are visible.

```text
change_page(page, wanted)
    if current rights equal wanted
        return

    if page has a mapping
        detach it and decrement its block's live count
        remember whether the caller removed access

    if wanted is no access
        if block has no remaining mappings
            return its dataspace and forget old contents
        return

    ensure the block has a RAM dataspace
    if page holds discarded contents
        attach temporarily with read and write access
        clear the page
        retain this mapping only if it has the desired rights
    attach the requested mapping if necessary
    record rights and increment the live count
```

### Decommit, discard and reuse

A protection change from read-write to read-execute has to preserve the bytes a compiler just emitted. A decommit requests a different transition. The page becomes inaccessible, and a future recommit must yield zero contents. If it was the final live page in the block, returning the entire dataspace handles the issue. Genode clears fresh RAM before supplying it. If a neighbor remains in use, the original bytes are still present inside a retained object.

Consider two adjacent writable pages. Put a nonzero value at the start and end of page zero and a different value at the start of page one. Change the first page to read-execute. Its two values must still be readable. Decommit it. Page one must keep its original value. Recommit page zero as read-write. Every one of its 4,096 bytes must now be zero. The native lifetime test performs this sequence before V8 constructs its real reservation in the stress image.

The advisory discard call has a different contract. The V8 interface allows a platform to keep the storage. Discarding an accessible mapping by simply detaching it would make a later access fault. There is no first-touch pager in this implementation to supply it again. The allocator consequently retains accessible pages on an advisory discard. The request remains visible on the board. A later no-access transition can still return whole blocks.

Shrinking the allocation removes the tail. The test accesses the final page of the 64 MiB range, shrinks the usable extent by one page and verifies that the low pages remain usable. It also decommits the surviving low block and frees the shortened reservation. The trace must return to zero reserved, mapped and backed bytes. The actual isolate then obtains a fresh range in the same process. This explicit test exercises teardown even when the normal process would exit without individually freeing every engine allocation.

### The remaining concurrency boundary

The lock protects the allocator's records, capability references and the sequence of mapping operations. It does not suspend other application threads. The engine remains responsible for arranging that a page undergoing an actual permission transition can be changed safely. Requests for an already established mode take the early return in the pseudocode. Unnecessarily detaching and reattaching such pages would create an avoidable interval of inaccessibility.

Failure injection during partial mapping, repeated physical allocation failure and execution concurrent with a real permission transition are distinct tests from the successful desktop replay. The current implementation can return failure after processing earlier pages of a multi-page operation. We have not established an all-or-nothing mapping guarantee under resource exhaustion. The measured program is a research prototype.

## 7. Comparing boots with the same code capacity

The control and candidate were built from the prepared Chromium tree. Both used the Genode toolchain and linked the renderer into the Blink window component. The system libraries included the existing packaged Genode libc. The experiment did not replace the library throughout the desktop. Each run used the base-hw Sculpt profile, KVM, two virtual CPUs, 12 GiB of guest RAM and a separate writable overlay. A fixture supplied Relay's model responses. Tests used the same launch order, note input, stop, held interval and relaunch.

The four recordings have distinct purposes. The two diagnostic builds used for the core comparison record operations at the page allocator. The ordinary build exercises the tracked patch without the tracing machinery. The compilation test changes the workload and has its own controls for code correctness.

| Run | Code range implementation | Additional work | Fleet at full desktop (MiB) |
|---|---|---|---:|
| `eager52` | Original Gin and libc path | Operation recording | 1,100.246 |
| `sparse52` | Explicit Genode backing | Operation and backing recording | 723.801 |
| `release52` | Explicit Genode backing | Ordinary build without code probes | 724.531 |
| `hot52` | Explicit Genode backing | Page tests, generated functions and collection | 906.594 |

The strongest evidence for explaining the change combines two measurements. First, the allocator reports a small number of active blocks despite the full interval. Second, the independent child reports show the cost declining across all six processes. Either measurement by itself would have a narrower interpretation. A low backing counter might cover only part of the algorithm. A low PD reading might reflect less application activity. The process-by-process correspondence makes these explanations testable.

| View | Control PD (MiB) | Sparse PD (MiB) | Reduction (MiB) | Code backing (KiB) | Accessible (KiB) |
|---|---:|---:|---:|---:|---:|
| Desktop Notes | 119.617 | 55.754 | 63.863 | 0 | 0 |
| Files | 140.742 | 77.121 | 63.621 | 512 | 496 |
| Monitor | 145.012 | 81.645 | 63.367 | 768 | 744 |
| Notebook | 141.109 | 77.496 | 63.613 | 512 | 496 |
| Relay | 158.371 | 99.754 | 58.617 | 256 | 248 |
| Tasks | 140.605 | 77.242 | 63.363 | 512 | 496 |
| **Total** | **845.457** | **469.012** | **376.445** | **2,560** | **2,480** |

The saving is 44.53% of the graphical process charge and 34.21% of Fleet's total. Worker charges were exactly equal in the two runs at 254.7890625 MiB. At full desktop the sum of used capabilities across the six views changed from 935 to 939. Several kinds of capabilities change during a launch. A difference of four at one checkpoint cannot be used to estimate the cost of one block in isolation.

### Why did the saving fall short of 381.5 MiB?

The six original intervals totalled 384 MiB. Subtracting 2.5 MiB gives an expected saving of 381.5 MiB under the assumption that all other allocations stayed fixed and every original interval contributed its whole length. The measured difference was smaller by 5.0546875 MiB.

Relay alone saved 58.6171875 MiB. If its only change had been replacing 64 MiB by 0.25 MiB, its saving would have been 63.75 MiB. The difference for Relay is therefore 5.1328125 MiB. The other windows together offset a small part of that difference. They do not account for a uniform five-megabyte charge imposed on every instance.

The allocator needs mapping metadata, RAM capabilities, a region manager session and bookkeeping arrays. At the same time, the two processes can have different free blocks and background work at the moment of a report. The available measurements do not isolate the outstanding five MiB. In particular, treating the entire discrepancy as metadata would require another experiment. The report preserves the discrepancy because it identifies a specific application for further tracing.

### What disappeared when Tasks stopped?

The stopped-state test checks a separate prediction. If changing the allocator saves about one code range per graphical component, removing a component should reduce the difference between boots. In this test the controller stopped both Tasks children, waited until both disappeared from the child report, waited through the same idle interval used elsewhere and took the held measurement.

| Fleet checkpoint | Control (MiB) | Sparse (MiB) | Difference (MiB) |
|---|---:|---:|---:|
| Full desktop | 1,100.246 | 723.801 | 376.445 |
| Tasks held stopped | 926.441 | 613.383 | 313.059 |
| Replacement Tasks running | 1,100.715 | 723.156 | 377.559 |

The difference decreased by 63.38671875 MiB while Tasks was absent. Relaunching it restored a difference close to the original. The replacement has a separate epoch and its own code range. Adding the two Tasks intervals together in the first desktop snapshot would overstate the simultaneous reservation by 64 MiB.

### Host residency and the missing sample

The Linux process running QEMU had an RSS of 1,963.23 MiB near the control's full report and 1,525.70 MiB near the sparse report. RSS counts resident pages across QEMU, including the guest memory mapping, the host program and other mappings. The 437.53 MiB difference includes the effects of the shell and other guest components. There is no basis for assigning it all to the six Fleet views.

The sparse held report is instructive. Fleet's charge fell to 613.38 MiB. Host RSS was still 1,526.32 MiB. When a component returns a dataspace, Genode can reuse the underlying physical memory for another component. The virtual machine's host mapping can remain resident throughout that change. An unchanged host count is compatible with a decrease in used guest RAM.

Two host observations were available in the test harness. The primary SQLite recorder samples the QEMU process directly. A separate script also attempts to read the process's detailed mapping statistics from Linux. During the first sparse replay, that auxiliary script found the recorder before it observed a matching QEMU child. Its CSV was empty. The RSS figures in this article and the Tap host table come from the primary recorder. They do not rely on the missing mapping samples. The auxiliary reader now waits for the recorder's child and was exercised on subsequent boots.

## 8. Reclaiming memory while the application continues

A program that creates an interval, touches its first pages and exits is a weak test of decommit. Terminating the process can reclaim resources that the allocator itself never releases. The additional workload had two parts. A native test checked individual page transitions and adjacent data. A JavaScript calculation then forced repeated compilation and execution inside each document's own V8 context.

The native test appeared before the initial V8 reservation. It wrote known values across a page boundary, changed one page to read-execute and checked the contents. It decommitted and recommitted the page while retaining the neighbor, verified every newly returned byte and exercised discard, shrink and release. It completed with zero backing and a successful second reservation for the real document.

For the script workload, each context compiled 256 distinct functions. This number gives one distinct constant for each possible byte value. Each function received every loop bound from 0 through 255. That supplies an empty-loop case, a single iteration and the larger bounds, with a simple exact integer result. The 65,536 checked calls are a workload specification. No statistical claim depends on this choice.

```javascript
const functions = []
for (let k = 0; k < 256; k++) {
  functions.push(Function("x",
    "let s=" + k + "; for(let i=0;i<x;i++) s+=i;return s;"))
}
for (let n = 0; n < 256; n++) {
  for (let k = 0; k < functions.length; k++) {
    const expected = k + n * (n - 1) / 2
    if (functions[k](n) !== expected) throw Error("unexpected sum")
  }
}
```

After the calculation returned, the test invoked `LowMemoryNotification()` on the isolate. This gives V8 an opportunity to collect and release memory. The test asks whether the current allocator can support the observed sequence and whether memory can return while the program still runs. It does not prescribe a particular compiler tier or the number of objects the collector must reclaim.

The fixture executed in Atlas, six initial application views and the replacement Tasks view. All eight lifetimes completed both tests. This is 524,288 checked calls across the complete run. The following table is restricted to the six initial application lifetimes through the full report. Peaks are maxima over individual operation sequences. Each peak can occur at a different time.

| Window | Maximum backing (KiB) | Backing at full (KiB) | Observed downward steps |
|---|---:|---:|---:|
| Desktop Notes | 768 | 256 | 2 |
| Files | 1,024 | 512 | 3 |
| Monitor | 1,280 | 1,280 | 4 |
| Notebook | 768 | 512 | 2 |
| Relay | 1,024 | 256 | 4 |
| Tasks | 768 | 256 | 2 |

In the recorded Relay sequence, step 18 enabled the header at relative offset 768 KiB and brought backing to 1,024 KiB. Steps 22 and 23 removed complete units at offsets 512 and 256 KiB. Step 25 acquired the unit at offset 256 KiB again. Steps 32 and 33 reduced backing to 256 KiB. Those transitions demonstrate both release and later reuse of a position inside the same interval.

The total backing at full desktop increased from 2.5 MiB to 3 MiB under this workload. Fleet's charge increased by about 182.79 MiB. The difference in active code blocks accounts for only 0.5 MiB. This is a useful negative result. Even a compilation-heavy test can increase other parts of the process much more than the accessible executable backing. A new investigation should collect concurrent readings for heap capacity, compiler data, allocator retention and native dataspaces before attributing that increase.

## 9. An observation error on two CPUs

The first version of the diagnostic hook logged a request at the Gin entry point and a counter record at the end of the native operation. Each individual record had a well-defined value. Pairing request number i with counter number i implicitly assumed that calls reached the native lock in the same order in which they had entered Gin.

In the first stress recording, Atlas produced the following sequence. The two requests refer to separate regions, and the numerical values alone reveal the problem.

```text
request 8    offset 270336     length 4096     no access
request 9    offset 524288     length 8192     read/write
counter      mapped 270336     backed 786432
```

The page model starting from request 8 expected 262,144 mapped bytes. Removing access from an already empty guard cannot add two pages. The later header request could account for the extra 8,192 bytes. Two threads had entered the two logging and allocation paths in different orders. A mutex protecting only the log print was insufficient to establish an ordering between the requests and their effects.

The exporter stopped at the discrepancy. I moved the native operation record inside the same lock that protects the page changes and counter sample. The corrected stress run is named `hot52`. The failed association from `stress52` is excluded from the published operation series. The earlier ordinary sparse trace also passed the independent reconstruction for every included operation. This distinction is why the sample files contain operation sequence numbers as well as recorder times.

The reconstruction uses a byte per relative page for access state. It walks the requests, counts accessible pages and checks how many 256 KiB units contain at least one such page. The native implementation maintains its totals incrementally. The offline check recomputes them from the requested intervals. Comparing these independent calculations catches missing operations, incorrect offsets and inconsistent totals.

```text
for every operation in a process lifetime
    apply the relative interval to the page-state array
    expected_mapped = count(accessible pages) × 4 KiB
    expected_backed = count(nonempty units) × 256 KiB
    compare both values with the native counters
```

The corrected stress export contains 262 operation records across the observed lifetimes and checkpoints. The ordinary sparse export contains 73. The tests check associations through their respective checkpoints. They are not a continuous log of every page until process exit. The map is a reconstruction of allocator intent checked against native counters. It is not a hardware page-table dump or a measurement of CPU accesses to individual bytes.

## 10. Reading the measurements in Tap

A dashboard for allocator work must preserve the distinction between cumulative events and present state. An allocation request names an operation. The backing counter names a state after an operation. A PD sample describes an entire process at a checkpoint. A sum of all the allocation requests has no reason to equal either of the other two numbers.

I used the existing [Tap application](https://apps.slop.f.scapegoat.dev/sculpt-mem/#/b/sparse-code) in the private `sculpt-mem` store. The new board is named `sparse-code`. The previous [Window memory board](https://apps.slop.f.scapegoat.dev/sculpt-mem/#/b/sculpt-memory) retains the original stack samples and the two range-constraint recordings. Selecting a run that has no corresponding stack events would produce empty panels. The original board therefore offers its two compatible recordings, and the new board offers the two recordings with native page detail.

The executable memory board opens with the measured control, candidate and six-range backing figure. A value of 1.07 GiB in the first tile is the formatted form of the control's approximately 1,100 MiB. Lower down, the process comparison includes the ordinary release and the compilation workload. A tooltip identifies the recording in each column. The colors are scaled within each panel. Comparing a shade of blue in the process charge map with the same shade in the permission map is meaningless because they encode different quantities.

![Tap's executable memory dashboard rendered from the recorded events, including the whole reservation, page permissions, window charges and generated-code test.](../ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/screenshots/sparse-code.png)

*Figure 2. The recorded data were rendered with Tap's actual query compiler, SQLite schema, JavaScript renderer and stylesheet. This view uses the ordinary sparse recording and Relay. The live board supplies app and detail controls.*

### Three views of an address interval

The first address map displays 64 columns for each window. Each square summarizes one MiB of address space, coloured by the number of KiB of allocated backing at that position. For the ordinary desktop only the leftmost MiB has any backing. A window that needs three blocks occupies 768 KiB in that square. The remaining 63 squares remain empty. A small cluster at the left is exactly what the counters predict.

The second map describes the first 256 KiB at higher resolution. There are still 64 columns, but each square now covers a single 4 KiB page. The values are categorical codes derived from V8's permission enum. A zero is no access. Two describes read and write. Three describes read, write and execute. The number three does not represent three times as much memory as the number one. In a populated ordinary unit the third square and the last square are the two guards.

The third view follows operations for the selected application. Choose `relay` and switch **Detail** between `sparse52` and `hot52`. The ordinary series shows one active unit at full desktop. The additional test shows expansion and release. Choose `desktop_notes` in the ordinary run to see the other extreme. A reservation with zero code backing is a valid observation. It does not mean V8 is missing. The page's behavior during this interval did not require making a page of this particular code reservation accessible.

### Reading the rest of the desktop

The application selector applies to the single-window trace and the compilation graph. It does not change the cohort in the headline totals. The all-window and all-worker bars use the ordinary sparse run so that a reader can inspect the original desktop action by action. The table immediately underneath presents the six summands of each blue bar, with the Monitor launch highlighted. Zero in this table means that the window was absent from the checkpoint. Zero backing in a running window has the different meaning illustrated by Desktop Notes.

The surface table joins the dimensions logged at window construction to the same process epoch used in the Monitor row. It shows PD charge, one private raster, its percentage of the process reading and the native data pool at first paint. These are labelled by measurement time. They are useful for checking the scale of individual costs even though they cannot be combined to form a complete allocation inventory.

The earlier Window memory board provides the other half of the investigation. A direct allocator caller names the object file that invoked a mapping operation. The original symbolized stacks identify the subsystem that asked for it. The difference is visible in the original 64 MiB request. The direct caller was part of PartitionAlloc. The higher frames established why V8 had made the request.

![The original Window memory dashboard with its explanatory sections for client accounts, host residency, startup phases and symbolized calls.](../ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/screenshots/sculpt-memory.png)

*Figure 3. The older experiment varied the size of the code constraint. Its original 32 and 64 MiB recordings remain separate from the sparse implementation.*

### How the board was validated

The server-side data check evaluates every query against the live store. It found values in all 16 data panels of the executable memory board and all 14 data panels of the original board. Explanatory Markdown tiles are counted separately. A second check used the actual client renderer in a headless browser, with an in-memory copy of Tap's event schema populated from the exported aggregates. It exercised all six app choices in both detail modes and all six choices in the earlier board's default recording. The screenshots are from that rendering. There was no need to copy a logged-in browser session or expose a private store publicly.

The two checks cover different kinds of defects. A successful SQL compilation cannot show whether the visual labels communicate scope. A rendered diagram without validated inputs cannot show whether the browser received a complete series. During this work a real example of the first problem was the original label `views` beside the Monitor checkpoint. The revised chart says `all_windows`, identifies the action axis, and supplies the exact decomposition of its values.

## 11. Reproducing the result

The fastest way to inspect the result is to use the [published aggregate exports](https://github.com/wesen/sculpt-lab/tree/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/) from the four boots. No VM, credentials, networked model or local Chromium toolchain is necessary for the offline verification. The included [verification script](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/scripts/13-verify.py) reads the data as newline-delimited JSON, groups rows by process lifetime and checks the numerical identities described above.

From the root of the public Sculpt Lab repository, set T to the ticket directory and run the verifier.

```sh
T=ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode
python3 -B "$T/scripts/13-verify.py"
```

Expected output includes the following lines.

```text
monitor checkpoint 463.71484375 raster MiB 16.66259765625
paired reduction MiB 376.4453125
```

The aggregate files are a deliberately small representation. Each event names a run and contains a type and a data object. `code.desktop` records Fleet and host readings at one checkpoint. `code.members` decomposes the ordinary blue bar into the six windows. `code.window` records an initial lifetime at full desktop. `code.operation` describes a relative interval and the corresponding counters when available. `code.map` and `code.page` are the two heat map projections. `code.surface` carries raster measurements for the Monitor question. The uninstrumented release only exports the data it can actually observe. An absent backing counter is not a measured zero.

For example, a reader interested only in Relay's ordinary allocation can run this calculation in the directory containing the exports.

```python
import json
from pathlib import Path

events = [json.loads(s) for s in Path("sparse52.ndjson").read_text().splitlines()]
relay = [e["data"] for e in events
         if e["type"] == "code.operation"
         and e["data"]["app"] == "relay"
         and e["data"]["primary"]]
assert relay[0]["length"] == 64 * 1024**2
assert relay[-1]["backed"] == 256 * 1024
assert relay[-1]["accessible"] == 248 * 1024
```

### Rebuilding a guest

The full build requires the prepared x86-64 lab checkout, the pinned source overlay, existing Chromium GN outputs, the Genode toolchain and staged Fleet packages. The project uses the local GN tree with the browser configuration enabled. The scripts assume the sibling ticket layout used by the test runner. A fresh source checkout requires preparation of the underlying build and packages first. The published data allow an independent numerical check without those large artifacts.

Run long builds and guests in tmux. Set T to the absolute GENODE-052 ticket directory before entering the Genode checkout. Use a clean recording namespace and fresh local artifact directory. The scripts keep the primary recorder database under GENODE-010, the replay artifacts under GENODE-049 and the image inputs, program digests and optional mapping samples under GENODE-052. The recorder and the packer each assume exclusive use of their corresponding fixture.

```sh
bash "$T/scripts/09-configure.sh"

bash "$T/scripts/01-build.sh" control eager52
bash "$T/scripts/04-capture.sh" eager52
python3 -B "$T/scripts/05-export.py" eager52

bash "$T/scripts/01-build.sh" sparse sparse52
bash "$T/scripts/04-capture.sh" sparse52
python3 -B "$T/scripts/05-export.py" sparse52

bash "$T/scripts/01-build.sh" stress hot52
bash "$T/scripts/04-capture.sh" hot52
python3 -B "$T/scripts/05-export.py" hot52

bash "$T/scripts/10-release.sh"
python3 -B "$T/scripts/05-export.py" release52
bash "$T/scripts/12-stage.sh"
python3 -B "$T/scripts/13-verify.py"
```

The control builder explicitly reads the underlying prepared vendor source for Gin. The other diagnostic modes apply the tracked patch to a private copy of that translation unit. They obtain the compiler invocation from the working Ninja graph and substitute the resulting object into a private thin archive. The stress mode adds the generated JavaScript test to a private renderer object as well. The packer temporarily stages the resulting program and restores the previous depot copy after assembly.

A normal build is a separate control on the integration. The tracked `configure.py` creates the Gin source overlay, and Ninja compiled the actual Gin object from that overlay. In the prepared graph a dry run of the full document target listed 981 C++ compilations. The installed document library is a thin archive containing references to objects. Updating the one changed object and refreshing its archive index allowed the ordinary Genode link to consume the existing engine graph. This is an incremental source build. We did not construct a fresh Chromium toolchain and rebuild all the engine objects during this experiment.

The final staging check compares a normal relink with the tested executable. The two loadable segments matched byte for byte. After the last diagnostic edits the stripped files differed in the four-byte debug-link checksum. The staging script checks all the other bytes, verifies the complete digest of the preserved release file against the image input manifest and installs that exact tested file. The release executable has SHA-256 `ea965430fa2db63769e060a32c0e64feeebf93c95fbcc7e57f24d662485b5c12`. Old disk images remain separate artifacts. Reusing an older disk would continue to run its original program.

### Known limits and the next measurement

The comparison describes a single matched pair of deterministic desktop boots, a release confirmation and an additional stress workload. The control and candidate have different diagnostic work, and the kernel scheduler can change the relative order of background activity. The experiment establishes a large difference in guest RAM charges under these conditions. It is not a general latency benchmark, a confidence interval for arbitrary applications or an estimate of the peak demand of an extended browsing session.

An existing libc warning about a failed `munmap` lookup appeared eight times in both the original and candidate desktop runs. The changed code path and explicit tests succeeded, but the warning remains unresolved. The ordinary control had the same warning before the sparse allocator was introduced. Determining its caller and the associated object's lifetime would require tracing the independent unmap path.

The most useful next measurement is a native allocation inventory for the same PD at several checkpoints. The inventory should identify separate RAM objects, their owners and the points at which allocator pools return them. It should connect the point before GUI initialization to the document installation and later compiler activity. This would allow a direct explanation of the remaining 469 MiB charge and of the large extra charge after the compilation test. The current measurements identify the places to investigate, including writable loader segments, ordinary heap retention, Blink resources and raster data, without manufacturing a complete breakdown from overlapping observations.

## 12. Source and evidence index

The implementation is recorded in [the Genode source commit](https://github.com/wesen/genode-sculpt/commit/5b671e3). The public lab contains the [intern guide](https://github.com/wesen/sculpt-lab/blob/main/guides/52.md), [allocator implementation](https://github.com/wesen/sculpt-lab/blob/main/genode/repos/gems/experiments/blink/pool/code_range.h), [Blink host](https://github.com/wesen/sculpt-lab/blob/main/genode/repos/gems/experiments/blink/src/app/blink_window/main.cc), [Gin patch](https://github.com/wesen/sculpt-lab/blob/main/genode/repos/gems/experiments/blink/patches/gin/v8_platform_page_allocator.cc.patch) and [data pool](https://github.com/wesen/sculpt-lab/blob/main/genode/repos/gems/experiments/blink/pool/pool.cc). The guide explains the initial constraints and the selection of explicit commitment. The native component implements the measured policy.

The guest-side interfaces are defined by `repos/base/include/region_map/region_map.h`, `repos/base/include/rm_session/connection.h` and `repos/base/include/pd_session/pd_session.h`. Permission propagation is visible in `repos/base/src/core/include/region_map_component.h` and `repos/base-hw/src/core/pager.cc`. The [Genode Foundations description of core](https://genode.org/documentation/genode-foundations/25.05/architecture/Core_-_the_root_of_the_component_tree.html) gives the managed-dataspace model. The [Genode release discussion of nested execute permissions](https://genode.org/documentation/release-notes/23.08) explains the importance of the outer mapping.

For the engine, read the lab's prepared Chromium sources under `build/blink/tree`. The files `v8/src/heap/code-range.cc` and `v8/src/utils/allocation.cc` define the request and JIT permission. The layout is visible in `v8/src/heap/memory-allocator.cc` and the mode selection in `v8/src/heap/memory-chunk.h`. The contract and embedder are in `v8/include/v8-platform.h` and `gin/v8_platform_page_allocator.cc`. These names refer to the pinned local source version.

For the evidence start with the [recorded totals](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/verification.txt) and the [ordinary sparse run](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/sparse52.ndjson). Compare the [eager control](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/eager52.ndjson), [generated-code workload](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/hot52.ndjson) and [release measurements](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/release52.ndjson). The [exporter](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/scripts/05-export.py) states which fields were retained. The [native lifetime fixture](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/scripts/07-lifetime.h) and [JavaScript fixture](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/scripts/08-hot-js.inc) specify the test programs. The [Tap board source](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/scripts/06-board.js), [renderer check](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/scripts/11-render.mjs) and [server data check](https://github.com/wesen/sculpt-lab/blob/main/ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/sparse-code-check.txt) document the two independent paths used to inspect the results.
