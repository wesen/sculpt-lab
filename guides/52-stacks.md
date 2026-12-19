# Tracing Blink allocation requests to source lines

## Reading a capture

The first-frame trace explains which call paths asked for memory while a graphical application started. A bar is as wide as the sum of the successful requests beneath that frame. The horizontal position orders siblings by byte count. It has no time dimension. Every ancestor includes the bytes shown for its descendants, so summing all the rectangles would count one request several times.

[Open the local graph for Relay](http://127.0.0.1:8749/?view=allocations&run=deep52&app=relay#flame) or [compare the six windows on Tap](https://apps.slop.f.scapegoat.dev/sculpt-mem/#/b/allocation-stacks). In Observatory choose **Native RAM** and type `code_range.h`. The filter keeps every request whose stack contains that filename. The percentage uses the original size of the selected allocation path as its denominator. Hover over a frame or focus it with the keyboard to inspect the function, location, bytes and request count. Select a frame to zoom into a branch. **Up one level** moves toward the root. **Reset zoom** retains any text filter.

![Relay native allocation graph](../ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/screenshots/deep52-native.png)

The lowest row identifies the selected path. The next row groups requests by allocation category. Above that, callers lead upward toward the allocation. The initial view displays the nearest 18 symbolized frames, so it fits on the same scale as the earlier measurement. Search and **Show full stacks** expand it. Scroll inside the plot to reach distant callers. In the allocation sites panel below, select an individual call and open its log event. The timestamps belong to the batch emitted after presentation. They cannot measure individual allocator latency.

## What is included

The fixture measures x86-64 Blink windows on Genode base-hw in a two-vCPU KVM guest. It starts six applications, stops Tasks, and launches Tasks a second time. Epochs distinguish those launches. The full-checkpoint export selects each initial view once. The raw CSV includes the second Tasks launch for checking isolation. The graphical app and its worker are separate processes. This probe runs inside the graphical executable. It cannot see worker heaps or the GUI server's copy of a surface.

| Origin | Successful event | Interpretation |
| --- | --- | --- |
| Anonymous mmap | The executable calls libc with MAP_ANON and receives a mapping | Requested range, including ranges later unmapped |
| File mmap | A mapping call without MAP_ANON succeeds | File interval length, possibly shared |
| PartitionAlloc | Genode grants a RAM dataspace for the fixed pool | The requesting path triggered a new 512 KiB chunk |
| V8 code backing | A sparse executable unit receives RAM | Additional 256 KiB of backing |
| Private raster | The window constructs its private paint buffer | Width times height times four bytes |

The separate tabs preserve these distinctions. A native pool allocation can supply many later objects. A 512 KiB chunk attributed to an HTML parser stack does not establish that the parser retained 512 KiB of text. To answer that question we would need object allocation and free events within the chunk.

## The libc constraint

In `repos/libports/src/lib/libc/file_operations.cc`, the anonymous branch of `mmap` rejects fixed placement, calls `mem_alloc(executable)->alloc`, and zeroes the page-rounded length. In this implementation, requesting no access still triggers the allocation and clearing. V8 wants to reserve a contiguous address interval and subsequently enable small page ranges within it. Routing that particular operation to the managed region map avoids paying for the entire capacity on the first request.

The file path is different. Chromium's `base/i18n/icu_util.cc` initializes a mapped file with a file descriptor and region. The overload in `base/files/memory_mapped_file.h` selects read-only access. In `base/files/memory_mapped_file_posix.cc`, read-only access keeps the default `MAP_SHARED`. Genode's `Libc::Fs::mmap` in `repos/libports/src/lib/libc/fs.cc` asks the VFS for a dataspace and attaches the selected interval. Its private-mapping branch allocates storage and reads into it. These two paths give different interpretations to a length of 10,719,232 bytes. Proving actual sharing requires comparing backing identities across VFS instances.

## How a frame gets its name

```text
blink_window  ── successful libc or native call
              └─ Genode::for_each_return_address
                   └─ executable offsets in fixed per-process storage
                        └─ MAPTRACE and MAPMORE after the first frame
                             └─ recorder SQLite events + Fleet launch epochs
                                  └─ exact ELF + addr2line -C -a -f -i
                                       ├─ fleet_map_stacks → Observatory
                                       └─ CSV → folded stacks, offline HTML and Tap
```

The ordinary executable contains many function names without source lines. Recompiling just Gin with `-g1` produced a DWARF line section. The extended experiment uses the original Ninja compile commands for fourteen selected objects and substitutes private copies into the diagnostic thin archive. This keeps the prepared tree usable and avoids a full Chromium rebuild. The selected units cover Gin, V8, the page allocator, file mapping, fonts, discardable memory and the Blink parser. Full debug information for every translation unit would improve coverage at substantially greater build and storage cost.

The wrapper records a return address minus one byte to select the calling instruction on this architecture. Only offsets within the executable are retained. A symbolizer first checks the image digest, strips the retained executable using the original toolchain and compares its resulting digest against the packaged program. It then uses the image base to reconstruct instruction addresses. DWARF can expand one instruction into several inlined frames. Optimizations, tail calls and missing frame pointers still limit what is visible. A displayed location points into the **diagnostic** build, including source patches. For example the uninstrumented private buffer construction is in `repos/gems/experiments/blink/src/app/blink_window/main.cc` at line 200 on commit `5b671e3`.

A single serial message fits 18 offsets with an eight-digit hexadecimal maximum and a fixed header. In the initial trace this limit removed outer callers from 373 of 415 requests. The extended trace retains seven packets per entry, capped at 126 addresses. Seven is the largest whole packet count that keeps the 118-entry capture array within a quarter of one V8 commitment unit on this build. A compile-time assertion checks the storage limit. An entry records its total depth so a missing final packet cannot silently produce a shorter stack. The offline reader checks the child, epoch, allocation index, next offset, depth and capture totals before accepting the recording. The bounded array avoids allocating memory from inside a hook.

## Results

Run `flame52` contains 415 requests across six windows. Of these, 411 have at least one resolved source line. Run `deep52` contains 411 requests with at least one resolved location in every request. Only one request reached the capture limit. Of 21,605 displayed frames in the longer run, 7,343 have source locations. A function name alone means that its object lacked a usable line table at that instruction. Neither a complete packet sequence nor an available line number can recover every optimized-away caller.

| First-frame request volume, MiB | flame52 | deep52 |
| --- | ---: | ---: |
| Anonymous libc mapping | 42.8281 | 41.8281 |
| File mapping | 102.5938 | 102.5938 |
| Native PartitionAlloc chunks | 46.5000 | 46.5000 |
| Private pixels | 16.6626 | 16.6626 |
| V8 code units | 2.5000 | 2.5000 |

The change in anonymous volume corresponds to four fewer V8 heap page requests in this replay. The two runs have different tracing costs and execution timing. This 1 MiB variation does not measure an optimization. In both runs I checked per-launch call counts and lengths against guest counters, the native pool against the pool's own frame-one report, and raster sizes against window dimensions. Counts and lengths agreed in all seven epochs, including the second launch of Tasks.

Relay provides an example of competing explanations for memory use. On the **Native RAM** tab, searching for `html_document_parser.cc` selects twenty calls totalling 10 MiB. Select `HTMLDocumentParser::AppendBytes` to find the call site at line 1344. The stack includes tree building, character data construction and Blink string storage. Each of these twenty allocations provided another half-megabyte of capacity to the pool. Attributing all that capacity to live DOM strings would require further evidence.

The file mapping results include 61.336 MiB for ICU, 32.297 MiB for the FreeType font scan, 7.578 MiB for Skia and 1.383 MiB for resource packs. A request for the same 10.22 MiB file in six windows contributes six times to this chart regardless of sharing. The first-frame measurements cannot explain the entire RAM charge at the later Monitor checkpoint.

![Source line inside a V8 commitment](../ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/screenshots/deep52-source.png)

![An HTML parser call that triggered native backing](../ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/screenshots/deep52-parser.png)

## Which memory should the windows share?

The strongest measured candidate is an ELF section. Genode's `repos/base/src/ld/genode_dyn.ld` places `.eh_frame_hdr` in the read-only load segment. After the alignment directive it creates the writable `.root_cap` and puts `.eh_frame` in the same writable segment. The exception unwinder uses this second section to recover registers and find the next frame when handling an exception. The loader in `repos/base/src/lib/ldso/include/file.h` allocates private RAM for the entire writable segment and copies its initialized bytes. A section without the ELF write flag is still copied when its enclosing load segment is writable.

The earlier GENODE-049 cache trace showed one Blink executable ROM object serving Atlas and six windows. That arrangement shares executable text. A separate executable supplies the V8 services. I ran `scripts/21-writable-elf.py` on the ordinary staged programs and multiplied their section sizes by the six windows and eight workers in the full Fleet report.

| Section | Per window, bytes | Per worker, bytes | Fleet total, MiB | Dynamic relocation targets per window / worker |
| --- | ---: | ---: | ---: | ---: |
| `.eh_frame` | 10,431,644 | 842,200 | 66.116 | 0 / 0 |
| `.gcc_except_table` | 8,824 | 6,400 | 0.099 | 0 / 0 |
| `.data.rel.ro` | 2,965,096 | 242,480 | 18.816 | 3,895 / 963 |

The most direct experiment would move the two exception sections ahead of the writable boundary in an application-specific linker script. This would keep those bytes in the executable's existing ROM backing, while preserving writable parent capabilities, mutable globals and heaps. No dynamic relocation targets were found inside either exception section. That observation justifies testing the layout. It cannot prove that all unwinding paths work with a read-only attachment. The test would inspect the program headers, run throw and catch paths across library boundaries, exercise the two desktop replays and compare PD charges, ROM objects and startup time. Section sizes give a **66.2 MiB candidate**, subject to segment rounding and runtime validation. No such saving has been claimed in the desktop results. Atlas lies outside this count.

The simpler alternative of reusing the executable ROM is already in place for the measured configuration. Sharing `.data.rel.ro` needs a separate argument about relocation values across address spaces. It cannot be moved unchanged merely because its name includes `ro`. Sharing mutable JS heaps would change which process can access a document's application data. Keeping those heaps private preserves the existing service boundaries. I would compare resource dataspace identities for ICU and fonts before investing in a new sharing service.

## How much would replacing libc change?

`scripts/20-allocator-imports.sh` records the memory-related dynamic imports for the window, shell, JS service and Records executable. Every one imports `malloc`, `free`, `realloc`, `mmap` and `munmap`. Imports alone cannot establish request frequency. The memory library itself already uses native dataspaces. Its range allocator in `repos/libports/src/lib/libc/libc_mem_alloc.cc` grows in chunks and returns freed ranges to the process-local allocator. This can keep RAM charged to a child after unmapping. Measuring allocated pool capacity, live ranges and idle bytes at the same checkpoint would distinguish that cost from active application data. The general malloc path in `repos/libports/src/lib/libc/malloc.cc` also uses slabs.

Bypassing one allocator path can be prototyped in a few days with the existing native code. A whole-program replacement involves aligned allocations, C++ allocation pairs, shared libraries, threading, failure paths and lifetimes. A stable replacement across the lab's applications would be a multi-week effort. Reworking every participating component and port is a larger project. The ELF placement experiment is independent of all of those changes.

## Reproducing the graph

The published CSV is sufficient for offline analysis. The following commands run from the public sculpt-lab repository. The existing console dependencies supply React, esbuild and Playwright. The browser test uses the lab installation of Google Chrome.

```bash
console=$(echo ttmp/2026/12/18/GENODE-013--*/scripts/console)
scripts=$(echo ttmp/2026/12/19/GENODE-052--*/scripts)
pnpm --dir "$console" install --frozen-lockfile
python3 -B "$scripts/17-export-stacks.py" deep52
node "$scripts/19-offline.mjs" deep52 --test
```

The last command prints the path of a self-contained HTML file. The `.folded` export is also suitable for a folded-stack viewer that accepts integer byte weights. It uses the application, allocation origin and site as the first three levels. Keep the unit set to bytes. Disabling the browser check only requires omitting `--test`.

To capture another instance, use the prepared lab checkout and its existing recorder. Run the following from the Genode source root on a fresh fixture, with no concurrent builds or running Fleet guest. Use a fresh recording name when retaining another experiment. The two exported experiment identifiers are `flame52` and `deep52`.

```bash
tickets=/home/manuel/code/wesen/2026-12-15--genode-falkon-sel4/ttmp/2026/12/19
older=$(echo "$tickets"/GENODE-051--*/scripts)
scripts=$(echo "$tickets"/GENODE-052--*/scripts)
(cd build/blink/out && python3 -B "$scripts/14-lines.py")
bash "$older/04-build.sh" flame
bash "$older/05-capture.sh" deep52 flame
python3 -B "$older/08-symbolize.py" deep52 flame
python3 -B "$scripts/17-export-stacks.py" deep52 --verify-guest
node "$scripts/16-flame.mjs" 8749 deep52
```

The last step assumes the rebuilt Observatory console is running on port 8749. The raw serial trace, recording database, unstripped ELF and disk images stay in local ignored directories. The public evidence contains named frames, source locations, request lengths, epochs, event indices and the dashboard data.

## Later

- Correlate mapping lifetimes with frees to measure retained bytes at a checkpoint.
- Compare dataspace identities across windows to establish physical sharing of mapped resources.
- Sample object lifetimes inside the pool to separate each chunk's first user from subsequent users.
