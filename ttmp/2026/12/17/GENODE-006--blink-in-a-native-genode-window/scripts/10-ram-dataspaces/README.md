# Measuring Genode RAM dataspaces from a private x86-64 seL4 core

This experiment answers two questions. How much physical backing has Genode successfully allocated to a particular protection domain? How much of that backing belongs to dataspaces exactly 512 MiB in size? The trace records committed RAM allocations and physical releases, including releases performed during destruction. It cannot identify a C++ allocator, a V8 isolate or the contents of a page.

The trace is opt-in. [The patch](trace.patch) is applied only to a private copy of `repos/base` in the ticket. The normal checkout, build directories, production image packer and depot archives do not need edits. The private build includes the 16-branch seL4 selector change from Genode commit `21e2d61a17123c51fd3fe224bd46c10d595826ff`.

## Measurement boundary

```text
PD session / alloc_ram
    check the requested size, round up to a page, reserve quota
    RAM dataspace factory
        allocate a physical range, create and export a dataspace
        clear it, manage its RPC capability, commit the range
        emit RDS alloc with ds.size()

PD session / free_ram or factory teardown
    RAM dataspace factory
        resolve the capability and verify ownership
        dissolve the object, detach its mappings, revoke its frames
        release the physical range
        emit RDS free with the saved dataspace size
```

[The PD session](../../../../../../../genode/repos/base/src/core/include/pd_session_component.h#L145) passes its label into the factory at construction. This happens before the platform PD is initialized. Installing a callback from the constructor body would miss early requests. [The PD allocation method](../../../../../../../genode/repos/base/src/core/pd_session_component.cc#L22) can reject a request even before the factory sees it. [The factory](../../../../../../../genode/repos/base/src/core/ram_dataspace_factory.cc#L122) can fail while exporting it. Counting requests at either entry point would overstate successful allocations. [The factory destructor](../../../../../../../genode/repos/base/src/core/include/ram_dataspace_factory.h#L100) calls its own free routine directly. Observing only the public PD free method would omit these releases.

The observer records a fixed subject name, a sequence number starting at one, an operation and a decimal byte count. The allocation and release events execute under the existing factory mutex. Factory construction and completed teardown delimit each generation. The original factory used by core itself has no PD subject. Arbitrary labels, addresses, capabilities and contents are absent from the event.

```text
RDS browser 1 open 0
RDS browser 2 alloc 499712
```

The supported input is one boot of the diagnostic PC x86-64 guest, with 4 KiB pages and no overlapping lifetimes sharing a selected final PD label. Each selected PD must be observed from its opening event. A trace may stop while that PD is alive. The parser checks sequence continuity, page granularity, free counts by size and zero balance at close. A missing final event cannot be detected until a later sequence number or a completed teardown is observed. A process restart creates a separate generation. The selected final labels are listed in [ram_trace.py](ram_trace.py) and the patch. In the split application, `browser`, `content_browser` and `content_renderer` have separate records.

## Build and run the control

Run from the prepared Genode checkout used for this project. It supplies the Genode 25.05 cross tools, prepared seL4 source, CMake environment, QEMU/KVM boot templates, base-sel4-x86 loader dated 2026-12-16 and init dated 2026-10-26. Use the checked-out ticket tree, including [the selector experiment](../../../GENODE-009--a-qt-free-chromium-browser-for-genode/scripts/09-selector-test/selector-core.inc). Python 3.10 or later is sufficient for the parser.

```bash
ticket=/home/manuel/code/wesen/2026-12-15--genode-falkon-sel4/ttmp/2026/12/17/GENODE-006--blink-in-a-native-genode-window
diag="$ticket/scripts/10-ram-dataspaces"
python3 -B "$diag/test_ram_trace.py" -v
tmux -L sculpt-lab new-session -d -s svcramcontrol -c "$(pwd -P)" \
    "$diag/build.sh >$ticket/sources/ram-build.log 2>&1 && \
     $diag/probe.sh >$ticket/sources/ram-probe.log 2>&1 && \
     python3 -B $diag/check_guest.py $ticket/sources/ram-probe.log >$ticket/sources/ram-proof.log"
```

[build.sh](build.sh) verifies the original files against [base.sha256](base.sha256), stages the modified copy in `sources/local/ram-dataspaces/trace-base` and selects it with Genode's repository search order. [The seL4 core makefile](../../../../../../../genode/repos/base-sel4/lib/mk/core-sel4.inc#L1) locates the generic core through this search. The build uses two Make jobs and limits the nested kernel Ninja job to one compiler. It used 76 MiB including the private run image. The diagnostic core includes the 256 MiB nominal mapping selector budget. This budget limits cached mappings. A physical dataspace can exceed it.

[The guest control](src/test/ram_probe/main.cc) deliberately uses the PD label `browser` for a small test executable. It attempts a denied zero-byte allocation, checks that a request one byte beyond a page returns two pages, then requests exactly 512 MiB. It obtains each actual size from the PD, frees each allocation, and never maps the 512 MiB into the test's address space. The [run file](run/ram_probe.run) retains the selector probe's generous cap budget and gives the test 64 MiB beyond its largest allocation. QEMU uses 1,536 MiB to allow for the 512 MiB contiguous range, kernel and init overhead and fragmentation. The resulting init banner reported 1,210 MiB.

[The verified proof](../../sources/10-ram-probe.txt) contains the staged archive digests and filtered private events. The test application reached startup with 667,648 bytes live. It briefly reached 675,840 bytes after the small request, then 537,538,560 bytes after the large one, and returned to 667,648 bytes after both frees. The [checker](check_guest.py) verifies the allocation deltas and operation count independently of the startup total. The run tool stops at the application's pass marker, before a complete PD teardown.

## Measure the actual desktop

Use a separate diagnostic image. In the candidate's existing Make invocation, prepend `--include $diag/ram-core.inc` to its normal `RUN_OPT` string, using the absolute path. [The include](ram-core.inc) sources the selector experiment's final-link hook itself. Specify only the RAM include. The link prints the original and staged SHA-256 values. Verify the staged digest against `sources/local/ram-dataspaces/bin/core-sel4.a` and the guest banner against the selector budget. The selector hook changes only the run-directory archive. The ordinary manifest and optional debug link still name the original package.

```bash
python3 -B "$diag/ram_trace.py" "$ticket/sources/10-ram-probe.txt" \
    --pd browser --through 'RAM probe live requested=536870912' --summary
```

For a desktop log, substitute its path and select `--pd browser --pd panel`. Add `--pd content_browser --pd content_renderer` if those PDs are present. The default table gives exact allocation sizes with counts of successful allocations, frees and live instances. Rows include the first and last event lines for each size. `--json` returns the same data for analysis. `--at-line N` includes physical LF-delimited line N. `--through TEXT` stops before the first literal occurrence. Both options replay the prefix from boot so the live balance remains meaningful. Use the same end marker for the heap and operating-system measurements.

For each active PD, the live balance is the sum of size times unmatched allocation count. Its peak is the largest observed live balance at any event. `size_512MiB` is the live byte contribution of all dataspaces exactly 536,870,912 bytes long. `other` is the live balance less that contribution. Compare the allocation line to independent allocator or V8 markers before assigning ownership. Summing the peak of each PD would combine measurements taken at different times.

[The Sculpt manager](../../../../../../../genode/repos/gems/src/app/sculpt_manager/main.cc#L2680) samples [PD accounts](../../../../../../../genode/repos/base/src/core/include/pd_session_component.h#L312) asynchronously. The parser retains the latest matching `duo` observation and the dataspace balance when that line appeared. The difference is signed. It can reflect report latency, [charged allocator metadata](../../../../../../../genode/repos/base/src/core/include/accounted_core_ram.h#L47) and [additional accounting along the metadata allocation path](../../../../../../../genode/repos/base/include/base/ram.h#L92). It is not an independent leak measurement. ROM storage provided by another PD can be visible in an application without appearing in that application's RAM factory. The observer also cannot measure virtual reservations, resident pages, per-object heap use or CPU cost. Serial output perturbs timing.

## Later

- If overlapping PDs with the same leaf name become necessary, assign independent diagnostic identities before combining their records.
- Use an instrumented release package with matching debug symbols for long-term reproduction. The current run-tool override is for isolated A/B measurements.
