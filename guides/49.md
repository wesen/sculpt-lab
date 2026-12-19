---
Title: Tracing the Fleet desktop and accounting for executable memory
Ticket: GENODE-049
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/base/src/lib/ldso/include/file.h
      Note: Segment mapping
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/policy.js
      Note: Process identities and routes
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/os/src/server/cached_fs_rom/main.cc
      Note: Cache object lifetime
    - Path: repo://ttmp/2026/12/17/GENODE-010--integrated-browsing-and-service-recovery/scripts/10-serial/profile.py
      Note: Host and KVM sampler
    - Path: repo://ttmp/2026/12/18/GENODE-013--whole-system-profiling-for-sculpt-on-sel4-and-qemu/scripts/console/server.py
      Note: Observability console
ExternalSources: []
Summary: Record the Fleet lifecycle, presentation and memory alongside KVM counters.
LastUpdated: 2026-12-19T14:38:03.635061772-05:00
WhatFor: Measure Slop workloads and verify code sharing.
WhenToUse: When studying process startup and input on Atlas.
---

# Tracing the Fleet desktop and accounting for executable memory

## 1. The observation we want to make

Start Desktop Notes while Relay is open. You can ask three independent questions about the next second. When can the worker accept a request? When has the window actually published pixels? How much additional memory does keeping that window open cost? A useful trace has to answer each without treating an application as a single process.

This guide covers the x86-64 base-hw Fleet deployment, a local KVM guest, the bundled Slop pages for Relay and Desktop Notes, and the standard Studio packages. Use a new disk overlay with synthetic data and the fixture provider. A run starts with the recorder's monotonic clock and ends when this guest exits. A later boot is another run. The evidence below comes from source at `7c32875`, a previous release log and the ELF files in the prepared depot. Sections describing new tables and experiments specify the work for this ticket.

Read the ticket repository and the Genode worktree side by side. In this guide `010` means `ttmp/2026/12/17/GENODE-010--*/scripts/10-serial`. `013`, `015`, `017` and `019` live under December 18. Tickets 042 through 050 live under December 19. The source paths beginning with `repos/` are relative to Genode. The shared Studio code is under `repos/gems/experiments/workspace/studio`.

## 2. Who actually starts an application?

Sculpt starts a runtime graph. The Atlas shell draws decorations and positions guest views. Fleet is a nested Genode init process. It receives a configuration from a manager that interprets the application's package manifest. The manager can change this configuration while the machine is running. A Fleet application therefore has a stable package identifier and a sequence of running instances, called epochs. Restarting the package can keep the same package version while replacing its instances.

```text
operator CLI ---> manager  <--- child state report
                    |                 ^
                    | ROM config      |
                    v                 |
                 Fleet init ----------+
                   |     |
         js_service      blink_window --> Gui --> Atlas layout
          relay   <----- relay_ui
                    call
```

The arrows identify distinct interfaces. ROM supplies readable content to a component. A Report session lets a client submit an update. A Gui client owns a view and supplies its framebuffer. These interfaces describe different capabilities, meaning rights to use specific objects. Owning the capability for one application's calls does not imply permission to observe the other workers.

1. Read `fleet/manager.js`, especially `lifecycle`, `supervise`, `inspect` and the handling of ready messages. A start changes the desired graph. A worker subsequently reports readiness.
2. Read `fleet/policy.js`, function `graph(entries)`. A worker uses `js_service`. A graphical package also gets `blink_window`, named with an additional `_ui` suffix. The version in the generated start node is the epoch. The worker may have a private database. The window routes its call reports to that worker.
3. Read `repos/gems/sculpt/deploy/fleet`. The outer graph supplies the manager, records, serial operator, shell, GUI and network routes. The inner init report covers its own children. It omits the outer managers, Atlas, the kernel and the depot cache.
4. Follow `repos/gems/experiments/blink/src/app/blink_window/main.cc`. The client rasterizes, copies damage and asks for refresh. Atlas has separate frame messages. An Atlas frame alone cannot certify that a particular app handled an input.

The desktop provides two useful controls. Vault and Indexer can run without a view. Tasks and Monitor use the same executable as the Slop windows but load different content. Relay uses the provider bridge, while Notes can handle a local edit without the model. This permits comparison of distinct workloads on the same runtime.

## 3. Interpret a trace before adding counters

Here is an abbreviated sequence from the existing release. Each source on the left is the last part of a longer component label.

```text
manager    Fleet relay start epoch=2
relay      Fleet worker relay epoch=2
manager    Fleet relay ready epoch=2
relay_ui   PRESENT frame=1 rows=900 first=0 past=900
           raster_us=33113 publish_us=8749
relay_ui   blink Relay ready
```

The presentation record is one physical log line. Its two durations are guest measurements of specific code sections. They omit the wait to start the process, the time spent in a native view after the call returns and the console transit time. The first paint may be a loading state. Treat application readiness as a separate event. For an editing test, select a field, inject a character and observe a change in the glyph region. Recording a cursor move elsewhere in the screenshot would give a misleading result.

The old recorder in `010/profile.py` launches QEMU, enables a QEMU Machine Protocol (QMP) socket, samples KVM counters, reads the Linux process and records host contention. `010/serial_db.py` supplies host timestamps for lines and parses fields into `metrics`. `010/schema.sql` already provides `events`, `milestones`, `gaps`, `allocations` and `timing`. Python's installed SQLite 3.45.1 executed a window-function probe. Use this database for the Fleet extension so one query can compare guest events with the existing host samples.

The old headless stop condition expects Folio and browser frames. This deployment has neither of those roles. The console also looks for memory lines beginning with the former manager's `duo` convention. A new regular expression for names alone would still conflate restarts and would keep stale children after a stop.

## 4. Design the capture path

```text
QEMU stdout ---- serial_db.ingest ---- events + metrics
QMP + /proc ---- profile.sample ------- host, pressure, kvm
operator .ctl -- list / inspect ------- child snapshots
HMP ------------ input / frame reads -- observation intervals
                                             |
                                   one SQLite file per run
                                             |
                          console/server.py read-only queries
                                             |
                         RTK Query --> Fleet table and timeline
```

Use the existing `03-boot.sh` with its Fleet selector so the operator is on the second serial port. Enable the disk counter option and the memfd backend. The recorder's stdout pipe carries ordinary guest logs. The operator protocol can include authorization and application data. Never record its raw stream. Use only synthetic fixture runs and explicitly extract numeric counters and public identifiers. Keep database files and overlays local. Publish small, checked extracts.

Implement the following relations or projections. Keep original event identifiers for review. Retain unmatched observations so a missing event cannot silently become zero latency.

| Observation | Identity | Values and units |
|---|---|---|
| Application lifecycle | run, application, epoch | start, worker ready, first presentation, app marker in host microseconds |
| Presentation | source event and UI | frame number, dirty rows, guest raster and publication microseconds |
| Child sample | snapshot, child name, init version and child id | binary, used RAM in bytes, used capability count |
| Observation | run and action | host begin and end, affected app, result |
| Cache object | server instance and object sequence | executable path, bytes, session or fill event |

Use the manager's start or restart as the beginning of a lifetime. Match the ready message on both name and epoch. A presentation line currently has a component label and frame number. Constrain these records to the start and the next stop or replacement. Mark the association as inferred. Without an epoch in the frame itself a very late message from a retiring producer is ambiguous. In the replay require successful teardown before reusing a name.

```text
for each serial line in receipt order:
    insert event with host time and component path
    if source is the manager:
        recognize start, restart, ready, stop and RPC
    if source is a Fleet UI:
        decode logged presentation fields
    attach the typed observation to its source event

on a controlled application transition:
    begin = monotonic time relative to recorder origin
    result = studio inspect a running package
    end = same monotonic time relative to origin
    parse only the child, ram and caps rows of result.report
    insert the entire snapshot in a single transaction
```

`inspect` returns the nested init report for all children. Request it once per sample. Querying it for every package multiplies traffic while pretending that successive replies form a simultaneous measurement. The report may lag the command. Check that the expected child names and epochs have appeared. Keep separate figures for a worker and a window. Decode `144028K` as 144028 times 1024 bytes. Bare counters are already in base units. Read the field named `used`. Quota is spending authority and available is unused capacity.

The frontend in `013/scripts/console/main.tsx` already polls a read API. Extend the selected run, join the latest complete sample and show time from start to first frame beside time to worker ready. Display a blank for an unobserved endpoint. Link a row to the existing event inspector. The alternative of exporting a separate CSV dashboard loses live queries and creates a second run selector.

## 5. Determine whether executable pages are shared

An Executable and Linkable Format (ELF) file describes loadable segments. `readelf -lW` showed the following sizes in the staged binaries. Use the memory size, not the size of a source archive or the disk image.

| Program | Read and execute | Read and write |
|---|---:|---:|
| blink_window | 0x73f3bcc | 0x1238ae4 |
| js_service | 0xcbd410 | 0x12e644 |

The loader in `repos/base/src/lib/ldso/include/file.h` attaches a read-only segment using the ROM capability and an offset. It allocates RAM for a writable segment and copies initial contents. Read `repos/os/src/server/cached_fs_rom/main.cc` next. The server uses the file path to find a cached object. Its session returns that object's dataspace, a memory object that multiple address spaces can map. Concurrent users hold references to it. An unused entry can be evicted.

```text
                  one cached blink_window object
                     /                  \
          read-only mapping          read-only mapping
               relay_ui              desktop_notes_ui
                  |                        |
          writable data A           writable data B
          isolate, heap A           isolate, heap B
```

The source establishes a mechanism. It leaves an empirical question about whether the packaged processes reach the same cache and path. Instrument a private build of the cache. Give each allocation a monotonically increasing object number and report the number at session attachment. Include the server label, filename and byte count. Compare the first and second windows while both remain active. Repeat for multiple workers. Count distinct backing objects and fills separately from session requests. Avoid comparing capability integers across processes. Those integers are local names.

A single file mapping across five clients saves four potential private copies of the rounded read-only size. It does not refund four file sizes from the child RAM table. That table may already exclude the cache charge. Atlas has a separate executable. Standalone V8 and the copy embedded in Blink can occupy different link products. Sharing across those products would require compatible code in a common loadable object, with a consistent ABI, relocation model, initialization and resource ownership. Measure overlap and private charge before undertaking that change. Sharing a mutable JS heap would change the application isolation model.

## 6. Reproduce and review the experiment

Start in the prepared Genode checkout. Verify both executable headers and the image with these commands. Run a new recorder only with the Fleet lock held. Select an unused run name each time.

```bash
for app in blink_window js_service
do
    readelf -lW depot/lab/bin/x86_64/$app/local/$app
done
studio=repos/gems/experiments/workspace/studio
"$studio/studio" --socket ../desk49.operator.ctl list
"$studio/studio" --socket ../desk49.operator.ctl inspect relay
```

The last two commands apply after the fixture bridge has opened its control socket. Use the existing `042/scripts/07-launch.sh` as the reference sequence. Its ordinary overlay belongs to the user. Create a fresh one for measurement. Launch the vault, start the fixture bridge, then Relay, Desktop Notes, Monitor, Tasks and Files with their declared dependencies. Take a sample after each transition. Stop and relaunch a single window without rebooting to measure a repeat launch. Do not include package installation in the interval between manager start and a first presentation.

Compute average busy cores by adding deltas of `user_s`, `system_s` and `guest_s` and dividing by elapsed wall seconds. The existing sampler already removes guest seconds from Linux user seconds. Use an interval with no input and enough host samples to inspect the variation. Compare phases with and without Monitor. Inspect scheduling delay, pressure and backup usage alongside the result. A quiet serial output can coexist with substantial CPU use.

For input, reuse the calibrated pointing logic in `019/scripts/09-replay.py`. Record the time before sending the event, the last unchanged capture and the completion of the first changed capture. Report a bracket. A screenshot includes monitor and transfer overhead. Test both a key and a pointer action with a visually unambiguous consequence. Do not assign the entire bracket to Blink.

## 7. Acceptance and later work

- Verify a restart produces two rows, a stopped worker disappears from the current sample and a headless worker has no frame latency.
- Verify a run with missing events shows incomplete evidence. Open an older recorded run and check that existing charts still work.
- Compare the child totals with the original init report. Keep host resident bytes, cache bytes and child usage in separate columns.
- Confirm the source event for a slow launch and the observation interval for a visible edit. Preserve a named screenshot and compact data with the revision and guest configuration.
- Reuse the results in GENODE-017. File-system queue timing requires its own server-side evidence.

### Later

- Measure a common V8 or Blink shared library only after quantifying overlap across distinct binaries.
- Instrument physical display scanout separately because headless QEMU ends at its virtual framebuffer.
- Compare a native model client after GENODE-050 can run the same offline workload without the bridge.
