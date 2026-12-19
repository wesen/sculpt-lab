---
Title: Intern guide to Renderer sharing and selective presentation
Ticket: GENODE-041
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/pool/pool.cc
      Note: PartitionAlloc sparse backing
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/renderer/document.cc
      Note: Blink raster lifecycle
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/src/app/blink_window/main.cc
      Note: Window lifecycle and GUI refresh
ExternalSources: []
Summary: Preserve isolated Blink documents, test sparse pool allocation and count guest framebuffer writes.
LastUpdated: 2026-12-18T21:34:30.601627772-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to Renderer sharing and selective presentation

## A reader's first question

The Monitor application displays a small uptime value once per second. Watch it for a minute. Most of the window stays fixed, yet the original Studio window requests a refresh of all 614,400 pixels whenever the worker replies. This experiment asks two separate questions. How much private memory does an independent Blink client need, and how much of its output has to reach the framebuffer when the value changes?

Start by writing down the boundary of each measurement. A Genode RAM charge describes allocations accounted to a protection domain. A byte count at the framebuffer describes data written by the client. The amount of data read by the compositor, the time spent in Blink, and the time until a person sees a change are further observations. The changes in this ticket can improve one of these measures while making another worse.

The design is based on the working GENODE-035 source tree at `cf19161`. It is a proposal for a measured change. The implementation diary and the eventual report will distinguish accepted changes from experiments.

## 1. What the system currently shares

Fleet starts an application worker and an optional window. The worker is a standalone V8 process. It performs database operations and publishes application state. The window is another process. It owns a local Blink document and runs the React view. The view submits requests to its own worker. Atlas positions the resulting native window on the desktop. Five graphical applications therefore have five independent documents and five separate writable address spaces.

```text
                 Depot and ROM services
      blink_window   index.html   fonts   ICU   packs
                |                         |
       +--------+----------+--------------+
       |                   |
  tasks_ui             monitor_ui           other clients
  Blink document       Blink document
  private pool         private pool
  native framebuffer   native framebuffer
       |                   |
       +---------+---------+
                 |
        native GUI views in Atlas
```

The common executable and the immutable assets are named once in the deployment. Inspect `repos/gems/experiments/workspace/studio/fleet/stage.py` for the package contents and `fleet/policy.js` for each child's routes. The same ROM name permits reuse of immutable content. It does not prove that all downstream library mappings refer to the same physical pages. For example, a library may read a file into a private buffer.

The renderer in `repos/gems/experiments/blink/renderer/document.cc` keeps a single active application pointer. It initializes Blink's platform, thread pool, scheduler, resources and document in one process. The exported entry points use that active application implicitly. Calling `blink_start` again cannot construct a second independent document under the existing contract. Running every app in a common renderer would require explicit context ownership, input and callback routing, independent lifetime rules and a decision about shared failure and memory authority. That alternative could remove repeated runtime initialization. It would also invalidate our direct comparison of the same five isolated processes.

Keep the executable and assets common. Preserve the existing application boundaries. Examine a smaller unit of private allocation and a narrower unit of display output within each client. This is the smallest experiment that can improve both measurements without changing the developer's application contract.

## 2. Establish the reference measurements

The previous guest ran on x86-64 base-hw under QEMU/KVM with two vCPUs and 12 GiB of guest RAM. It used source-built Blink components. The raw report in `GENODE-035--a-working-javascript-desktop-on-sculpt/sources/boot-initial.txt` contains twelve children. The existing TypeScript parser, `workspace/studio/apps/monitor/report.ts`, reads the child names, the used RAM and the used capabilities. A local probe selecting names ending in `_ui` returned five rows, 712.2109375 MiB and 719 used capabilities. Keep the original precision until displaying totals.

| Child | RAM used, MiB | Capabilities used |
| --- | ---: | ---: |
| tasks_ui | 141.06 | 140 |
| files_ui | 140.75 | 138 |
| monitor_ui | 148.00 | 159 |
| notebook_ui | 141.39 | 142 |
| console_ui | 141.01 | 140 |

The five children had a 768 MiB assignment each. Summing assignments gives a different result from summing the used fields. Do not treat their difference as a measurement of physical sharing. The report also distinguishes assigned capability slots from quota after initial service costs. In the reference run most windows retained about 1,398 quota slots after assignment of 2,048.

An earlier browser experiment, recorded in `GENODE-015--isolating-desktop-costs-from-memory-initialization-to-framebuffer-updates/sources/06-pixels/diary.txt`, compared twelve full and twelve selective updates. The respective writes were 45,809,664 and 20,160,512 bytes. The measured key-to-visible-change intervals did not establish a latency benefit. The browser in that experiment already had a separate source image. Studio currently paints directly into its destination. Adding a source image changes the cost comparison.

## 3. Separate reservation, accessibility and backing

Chromium's PartitionAlloc asks for a regular pool of virtual addresses. The port reserves an aligned interval of 512 MiB. It arranges access to individual 4 KiB pages with Genode's region map. The reservation tells callers where an address may live. The backing dataspace supplies storage. An attachment exposes a range of that storage at an address. Each of these operations has a different lifetime.

Read `blink/pool/pool.cc` in this order.

1. The constructor creates a region map large enough for an aligned interior interval. It transfers a metadata budget to the region-map service.
2. `genode_pa_reserve` returns the aligned base once.
3. `genode_pa_set` validates ownership, alignment and size. The enable path populates individual page attachments before publishing the bitmap bits.
4. `genode_pa_zero` requires a whole number of aligned 2 MiB superpages. The semantic unit of this operation belongs to PartitionAlloc.
5. `genode_pa_release` retires the entire pool.

In the original allocator, touching a page in a new superpage allocates one 2 MiB dataspace. A page attachment uses an offset into that dataspace. If only the first page is live, the allocated dataspace is still 2 MiB. A smaller backing unit can save space when active pages are clustered within part of the superpage.

```text
Example 2 MiB interval, 512 pages, one page accessible

previous backing     [             2 MiB allocated              ]
candidate backing    [ 512 KiB ] [ absent ] [ absent ] [ absent ]
page access          [ one page ]       unchanged virtual layout
```

The example saves 1.5 MiB in dataspace allocation. Four widely spaced pages can erase the entire saving by forcing all four chunks to be allocated. A useful metric records both actual backing objects and the number of whole superpages the same access pattern would have required.

### Why test a 512 KiB chunk

A whole 512 MiB pool divided into 512 KiB chunks requires at most 1,024 backing capabilities. The reference clients retained 1,398 slots and used at most 159 of them at initial observation. Even charging those 159 slots in addition to the new maximum gives 1,183. This is a feasibility calculation, not a peak cap guarantee. A 256 KiB chunk could require 2,048 slots, exceeding the observed post-bootstrap quota before unrelated sessions are accounted for. A 1 MiB unit needs fewer slots but offers fewer opportunities to avoid unused backing. Use the largest subdivision by a power of two that fits this conservative count.

The region map still uses one attachment per 4 KiB page. Leave the superpage alignment checks and the existing metadata reserve alone. Keep the shared pool implementation in one file. Select the candidate backing size for the window target. Atlas and the browser also consume the pool and are separate experiments.

```text
attach(page):
    chunk = page / pages_per_chunk
    offset = (page modulo pages_per_chunk) * page_size
    if no backing for chunk:
        allocate one chunk
    attach exactly one page at its existing address

release_unused(first, end):
    for every chunk intersecting [first, end):
        if backing exists and no bitmap bit for that chunk is set:
            return its dataspace
```

The release operation must inspect all bits in an intersecting chunk. Testing only the recently removed subrange could release storage still owned by a neighboring live page. Preserve the existing rollback path on attachment failure. The old code relies on unpublished bits being clear until a complete enable succeeds.

## 4. Change the presentation boundary

The local document receives a state reply in `Window::response`. It first calls `blink_state`, then `paint`. Input also calls paint after dispatching a batch of events. A separate timer runs pending Studio tasks while the application is idle. Keep those events and their ordering intact. A worker may be acknowledging a user action even when the image is identical.

The source of the image is Skia. `blink_paint` wraps the supplied pixels in a raster surface, advances the document lifecycle and plays its paint commands. The old window hands it the framebuffer pointer. To compare old output with new output, give Skia a private surface with the same size and format. The existing framebuffer retains the last published image.

```text
application state or input
           |
      blink_pump()
           |
      blink_paint()              full document raster
           |
      private surface
           |
   compare visible row bytes <--- retained framebuffer
           |
    copy changed rows
           |
    refresh enclosing interval   one GUI call or none
```

The target is the fixed 800 by 768 Studio window. Pixel size is four bytes. The visible row length is 3,200 bytes and a private raster occupies 2,457,600 bytes, about 2.34 MiB before allocation overhead. The backing experiment must save more than this to produce a net reduction. The window checks its framebuffer extent before drawing. The staging storage has the same extent. The first frame must invalidate the entire destination regardless of its initial contents.

Use the tested row helper in GENODE-014's `scripts/damage.h` as the source of the production helper. The application cannot include a file from the separate ticket repository during a normal Genode build. Place the production copy alongside the window, document its provenance, and exercise that copy in host tests. A rectangular comparison per tile is a possible refinement. The earlier row tests already establish a useful contract and avoid multiplying refresh RPCs.

```text
paint all pixels into private memory
for each row:
    compare visible bytes unless this is the first frame
    if changed:
        copy the row
        record its position and increment the copied count

if at least one row changed:
    refresh from the first changed row through the last one
```

A change to row zero and row 767 copies two rows but refreshes a 768-row interval. Count both quantities. If every row changes, the private surface and comparisons add work. An unchanged image still costs a full raster and a full comparison. Reducing the number of GUI refreshes cannot establish a reduction in end-to-end latency by itself.

## 5. Implementation and test sequence

Paths in this section start at the Genode source checkout unless stated otherwise. Use the GENODE-041 ticket's scripts for the experiment. Keep raw logs and generated files in `sources/local`. The build's shared depot also serves the other desktop experiments. Coordinate the relink and disk packing with the owner of the active guest.

| File or API | Purpose |
| --- | --- |
| `repos/gems/experiments/blink/src/app/blink_window/main.cc` | Window lifetime, input, replies, mapping validation and refresh |
| `blink/src/app/blink_window/target.mk` | Target-specific build arguments for the application and pool |
| `blink/pool/pool.cc` | Backing allocation, page offsets, bitmap and release |
| `blink/pool/pool.h` | Native pool boundary, including reserve, set, zero and release |
| `blink/renderer/document.cc` | Single-document ownership, Blink task pump and raster API |
| `Gui::Connection::framebuffer.refresh` | Submit the region to the GUI service |
| `Timer::Connection::elapsed_us()` | Elapsed microseconds within one component |
| `GENODE-023--serving-http-with-v8-on-sculpt/scripts/01-window.sh` | Relink the native target against the already built Chromium archive |

### First, establish functional parity

Exercise the production helper on a host buffer. Include the first frame, unchanged frame, changed first and last rows, both edges at once, a contiguous area, a dense frame and a padded source. Change padding without changing visible pixels. Check every destination byte after each update. The expected refresh range must include all changed rows. Use coordinates relative to the current window.

Test population patterns at chunk boundaries. Include the last page of a chunk, the next page and the final page of the pool. The supported domain is page-aligned ranges wholly inside the active reservation, with superpage-aligned whole discards. Compare the allocation and release operations against an independently computed active-page set. Also exercise rollback when a backing allocation is unavailable. Do not change the pool API to accept previously invalid ranges.

### Then measure a working desktop

Rebuild the native window using the existing script in tmux. Check that both the window and pool objects were recompiled. The renderer archive itself should remain the same. The disk builder must verify its staged executable against the on-disk copy before boot. Run the guest with the same two-vCPU, base-hw and KVM settings as the reference if possible.

Collect a child report when the five reference applications have reached their first views. A newer desktop may run additional programs, so compare only common names and report the other changes in workload. Capture the first screen and a later screen with a successful editor operation and a visible Monitor table. Verify the content through the existing operator or application API as well.

For each measured presentation, retain the dimensions, row count, first and past-last indices, elapsed raster time and elapsed copy and refresh time. Group events by component identity so that a busy Monitor does not obscure a different window's behavior. Preserve zero-change frames in the denominator.

```text
baseline bytes = frames * height * width * 4
written bytes  = sum(changed rows) * width * 4
refresh area   = sum(past - first for nonempty frames) * width
net RAM delta  = sum(candidate used) - sum(reference used)
```

Report the result separately for each axis. If the full scan is slower for dense frames, preserve that negative result. Account for any change in capability use. A screen capture verifies visible state at a particular moment. Only a timed replay or paired measurement supports a statement about latency.

## Later

- A shared renderer process requires distinct document handles and an explicit trust and crash policy for the served applications.
- True incremental raster requires a damage signal from Blink's rendering lifecycle and a comparison against full rendering.
- A scheduler-driven wakeup study should compare idle costs with today's periodic message-pump opportunity.
- Hardware acceleration requires a supported GPU service and changes beyond this software presentation experiment.
