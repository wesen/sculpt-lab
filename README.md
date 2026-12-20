# Sculpt Lab

**What would a desktop look like if JavaScript were a first-class way to write operating system services?**

This is my exploratory lab for trying out a few OS ideas on [Genode](https://genode.org/) and [Sculpt](https://genode.org/documentation/sculpt). I started by trying to boot Chromium on a microkernel. That turned into experiments with independent V8 processes, HTML window management, and how much authority a graphical application really needs.

![Atlas running a web browser, a native drawing program and Folio](images/atlas.png)

*Atlas on base-hw under QEMU. The HTML desktop positions three separate Genode clients. Sketch owns its drawing surface. The browser and Folio own theirs.*

## Desktop Notes, Relay and Atlas

![Quick note and a separate generated chart mounted on Atlas](images/desktop-notes.png)

The new experiments run two applications from Slop Computer. Desktop Notes uses the upstream actor, templates and page. Relay uses the original workbench in a native Blink window. Each application has a separate standalone V8 service. The model vault runs inside Sculpt. A trusted Linux operator process still imports the configured model grants and performs network transport. The guest uses a memory-only vault. A cold boot requires fresh provisioning.

| Start here | Follow the implementation |
| --- | --- |
| [Desktop Notes](genode/repos/gems/experiments/workspace/studio/desktop-notes) | [Page](genode/repos/gems/experiments/workspace/studio/desktop-notes/page.js), [actor service](genode/repos/gems/experiments/workspace/studio/desktop-notes/service.ts), [document builder](genode/repos/gems/experiments/workspace/studio/desktop-notes/build.mjs) |
| [Atlas](genode/repos/gems/experiments/desktop_shell) | [React shell and window controls](genode/repos/gems/experiments/desktop_shell/ui/main.tsx), [Components inspector](genode/repos/gems/experiments/desktop_shell/ui/components.tsx), [native view mounting](genode/repos/gems/experiments/blink/src/app/blink_window/atlas.cc) |
| [Relay](genode/repos/gems/experiments/workspace/studio/relay) | [App service](genode/repos/gems/experiments/workspace/studio/relay/service.ts), [model vault](genode/repos/gems/experiments/workspace/studio/relay/vault), [operator transport](genode/repos/gems/experiments/workspace/studio/relay/host), [reviewed dashboard](genode/repos/gems/experiments/workspace/studio/relay/dashboard) |
| [Fleet](genode/repos/gems/experiments/workspace/studio/fleet) | [Manager](genode/repos/gems/experiments/workspace/studio/fleet/manager.js), [session routes](genode/repos/gems/experiments/workspace/studio/fleet/policy.js), [application runtime](genode/repos/gems/experiments/workspace/studio/fleet/worker.js) |
| [Blink](genode/repos/gems/experiments/blink) | [Document lifecycle](genode/repos/gems/experiments/blink/renderer/document.cc) and [framebuffer presentation](genode/repos/gems/experiments/blink/src/app/blink_window/main.cc) |

The seven technical guides cover [packaging](guides/42.md), [persistent stores](guides/43.md), [model access](guides/44.md), [the workbench](guides/45.md), [generated programs](guides/46.md), [reviewed deployments](guides/47.md) and [Desktop Notes](guides/48.md).

![Relay in the guest displaying a widget created by Qwen4 on Bling](images/relay.png)

The [development harness](ttmp/2026/12/19/GENODE-042--native-html-packages-and-the-relay-document/scripts) assumes a prepared Genode tree, Chromium and standalone V8 build products, the earlier ticket tools and a separate [Slop Computer source checkout](https://github.com/go-go-golems/slop-computer). The upstream app directories used at `a96d1eb5` and `6932c8d6` were identical. Adjust the local path in the build script for another machine. The overlay contains the integration code. It does not distribute the Slop checkout, disk images or operator credentials.

In a prepared tree, build the disk with `03-build.sh`, then use `07-launch.sh fixture gtk` from the Genode root. This starts two tmux sessions and uses an offline fixture. Only use `live` with a trusted guest and an explicitly authorized Pi setup. Stop the bridge and guest with `08-stop.sh`. The operator socket is privileged. Keep it private. The guest tests used the headless display option `none`.

## Measuring the desktop

Atlas and the application windows now load [one Blink executable](genode/repos/gems/experiments/blink/src/app/blink_window/). Each window still runs in its own protection domain. In the two KVM comparisons, QEMU read about 129 MiB less data from the virtual disk and averaged 136 MiB less resident memory with all six Fleet windows open.

[Tracing a Blink window](guides/51.md) follows a 64 MiB request from V8 isolate startup through Gin and PartitionAlloc to Genode libc. Open the **Allocations** tab in Observatory to compare application charges and inspect symbolized request stacks. The [diagnostic scripts](ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/scripts/) include a [Tap board](ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/scripts/10-memory.js) and the [captured data](ttmp/2026/12/19/GENODE-051--attributing-memory-across-genode-blink-and-v8-in-the-fleet-profiler/sources/stack51.ndjson) for six windows. The guest probe runs only in a separately packaged image.

[Read the paired experiment](guides/51-results.md) for the 64 and 32 MiB code ranges, including the six window measurements, the stop and relaunch test and the limits of the RSS data.

[Tracking hardware page activity](guides/57.md) explains how to inspect a Blink window through its base-hw native PD. The [five runs](ttmp/2026/12/19/GENODE-057--optional-page-profiling-and-sparse-memory-on-base-hw/sources) compare a dormant observer, two page-table walks, the ordinary desktop and a sparse allocator. The optional summary walk took a median 5.63 ms after skipping adjacent holes.

[Returning memory through V8 and PartitionAlloc](guides/59.md) traces ownership before libc changes the access flags. In the [desktop experiments](ttmp/2026/12/19/GENODE-059--integrate-sparse-backing-and-reclaim-cold-desktop-memory/sources), smaller pool units saved 8.75 MiB at the cost of 242 capabilities. The manual F6 build lets a focused application request collection. The default policy stays unchanged.

[Demand paging in a Blink window](guides/56.md) follows a data access from ELF layout to a user-level fault handler. Six windows saved 22.80 and 25.31 MiB across two pairs of boots. The [measurements and screenshots](ttmp/2026/12/19/GENODE-056--measure-zeroing-and-defer-private-page-allocation-in-blink/sources) include a test where eager allocation was faster. Run `python3 -B ttmp/2026/12/19/GENODE-056--measure-zeroing-and-defer-private-page-allocation-in-blink/scripts/08-verify.py` to check the five grant histories offline. The pager is opt-in.

[Running JavaScript heaps and Blink memory](guides/55.md) measures the desktop after frame submission. The six windows used 17.62 MiB of JavaScript heap against 306.50 MiB charged. See the [recorded samples and dashboard preview](ttmp/2026/12/19/GENODE-055--measure-running-javascript-services-and-displayed-blink-views/sources) for the allocator comparison.

[Measuring the cost of a Fleet application](guides/53.md) follows a six-window desktop from 724.53 MiB to 425.30 MiB with selective redraw and 412.91 MiB with direct paint. These figures cover fourteen application processes on base-hw. The [experiment files](ttmp/2026/12/19/GENODE-053--reducing-private-memory-in-the-fleet-desktop) include the [Tap board preview](ttmp/2026/12/19/GENODE-053--reducing-private-memory-in-the-fleet-desktop/sources/screenshots/fleet-footprint.png), the grant history and an offline check. Run `python3 ttmp/2026/12/19/GENODE-053--reducing-private-memory-in-the-fleet-desktop/scripts/14-verify.py` from this checkout with Python 3.10 or newer.

[Native sparse backing for V8](guides/52.md) keeps the full 64 MiB code range. In a six-window boot, the code ranges used 2.5 MiB of RAM and Fleet charged 376.45 MiB less. The [Tap board](ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/scripts/06-board.js) shows both page maps. [Verify the recordings](ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/scripts/13-verify.py) offline with Python.

[Read the full experiment](guides/52-results.md) for the measurement protocol, page permissions, stress results and annotated charts.

[Trace Blink allocations to source lines](guides/52-stacks.md) with a searchable React flame graph. [Inspect the parser stack](ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/screenshots/deep52-parser.png) or [download the folded stacks](ttmp/2026/12/19/GENODE-052--native-sparse-backing-for-v8-code-ranges-in-blink-on-genode/sources/deep52.folded). The offline viewer runs from the captured CSV without a guest or Tap account.

The [profiling guide](guides/49.md) covers the SQLite recorder, the live Observatory console and the executable cache. The [replay scripts](ttmp/2026/12/19/GENODE-049--profiling-fleet-applications-with-the-sqlite-observability-console/scripts/) and [measured results](ttmp/2026/12/19/GENODE-049--profiling-fleet-applications-with-the-sqlite-observability-console/sources/) include a synthetic Desktop Notes edit and a Tasks restart. The [native HTTP and TLS guide](guides/50.md) describes the proposed replacement for Relay's Linux provider client. Live inference still uses the host.

![Fleet memory, frame timings and input on the Observatory dashboard](ttmp/2026/12/19/GENODE-049--profiling-fleet-applications-with-the-sqlite-observability-console/sources/screenshots/dashboard.png)

## Questions I'm exploring

- Can a V8 program run as a small, headless service with no graphical or network session?
- Can its HTML interface come and go while the service keeps working?
- Can HTML and CSS define the window manager while the compositor keeps client pixels in separate buffers?
- How much of startup is kernel work, memory initialization, executable delivery, JavaScript or painting?
- What changes when a desktop moves from an emulator to a UEFI boot disk?

The experiments use x86-64 Sculpt. My everyday test platform is **base-hw under QEMU/KVM**. I also use **seL4** for comparisons. The earliest work uses Falkon and Qt WebEngine. Later experiments build V8 and Blink from Chromium sources and use them directly. There is still C++, Genode libc, a virtual file system and a lot of software rendering.

## Read the code

| Area | Start here |
|---|---|
| Independent V8 processes | [JavaScript services](genode/repos/gems/experiments/js_services/) |
| Native asynchronous sessions | [Report replies and V8 promises](genode/repos/gems/experiments/services/) · [two-client results](ttmp/2026/12/18/GENODE-021--asynchronous-genode-services-for-standalone-v8/sources/channel.txt) |
| SQLite service | [Transactions and FTS5](genode/repos/gems/experiments/services/include/database.h) · [cold boot evidence](ttmp/2026/12/18/GENODE-022--sqlite-as-a-genode-service/sources/recovery.txt) |
| V8 HTTP server | [Socket host](genode/repos/gems/experiments/services/include/http.h) · [JavaScript routes](genode/repos/gems/experiments/services/js/http.js) · [QEMU checks](ttmp/2026/12/18/GENODE-023--serving-http-with-v8-on-sculpt/sources/http.txt) |
| Shared Notebook | [React editor](genode/repos/gems/experiments/workspace/notebook/) · [guest](ttmp/2026/12/18/GENODE-024--multi-client-notes-on-atlas-and-http/sources/remote.png) · [host](ttmp/2026/12/18/GENODE-024--multi-client-notes-on-atlas-and-http/sources/synced.png) · [conflict](ttmp/2026/12/18/GENODE-024--multi-client-notes-on-atlas-and-http/sources/conflict.png) |
| Studio application SDK | [Task board package](genode/repos/gems/experiments/workspace/studio/apps/tasks/) · [Guide](guides/26.md) · [Guest view](ttmp/2026/12/18/GENODE-026--javascript-service-sdk-and-application-packaging/sources/atlas.png) |
| Change notifications | [Subscriptions](guides/27.md) · [Traffic measurements](ttmp/2026/12/18/GENODE-027--event-subscriptions-and-reactive-interprocess-communication/sources/traffic.txt) |
| Service activity | [Request history](genode/repos/gems/experiments/services/js/app.js) · [timing samples](ttmp/2026/12/18/GENODE-025--live-inspection-for-javascript-services/sources/timing.txt) · [Atlas graph](ttmp/2026/12/18/GENODE-025--live-inspection-for-javascript-services/sources/graph.png) |
| A local HTML document with a native Gui session | [Blink host](genode/repos/gems/experiments/blink/) |
| A Chromium client that can browse the web | [Web browser](genode/repos/gems/experiments/web_browser/) |
| A desktop with HTML window chrome | [Atlas](genode/repos/gems/experiments/desktop_shell/) and [window manager changes](genode/repos/gems/src/server/wm/) |
| A document that outlives its renderer | [Notes](genode/repos/gems/experiments/workspace/notes/) |
| Desktop configurations and service routes | [Sculpt profiles](genode/repos/gems/sculpt/) |
| Service guides | [Native sessions, SQLite, HTTP, multi-client Notes and live inspection](guides/) |

![A saved note displayed by an independent Blink process](images/notes.png)

*The first Notes experiment. Closing the editor destroys the view. A new view receives the committed document from a standalone V8 process.*

[Run the current nine-application experiment](#running-the-current-desktop-and-editing-an-application)

## Reconstruct the source tree

This repository contains my changes **on top of Sculpt 26.10**. The [genode](genode/) directory is an overlay. It contains complete copies of added and modified files. The upstream checkout supplies unchanged files. The original Genode license and notices apply to the corresponding sources. See [the upstream license](UPSTREAM-LICENSE).

```sh
git clone https://github.com/wesen/sculpt-lab.git
cd sculpt-lab
git clone --branch sculpt-26.10 --depth 1 https://codeberg.org/genodelabs/genode.git source
./apply.sh source
```

The script checks the exact base commit and requires a clean, dedicated checkout. It verifies the resulting Git tree. Review the differences with `git -C source diff --cached --stat`. The overlay can be inspected independently of the original private development workspace.

## Building and running

Reconstructing the source is the first step. You also need the Genode toolchain, depot archives, host build dependencies, the Chromium source preparation and space for the build outputs. The tree excludes disk images, binaries, generated workspaces and private machine state.

The [source tools](genode/tool/) and [experiment scripts](ttmp/2026/12/) describe the lab-specific changes. The historical scripts retain my local paths and build host names. Review them before use and adjust the paths to your checkout.

| Experiment | Recipe |
|---|---|
| Chromium and Sculpt | [Desktop build notes](ttmp/2026/12/18/GENODE-014--optimizing-the-chromium-desktop-from-rom-delivery-to-presentation/scripts/01-reproduction.md) |
| Source changes | [Patch inventory](ttmp/2026/12/18/GENODE-015--isolating-desktop-costs-from-memory-initialization-to-framebuffer-updates/sources/patches/) |
| Isolated rebuild | [Build scripts](ttmp/2026/12/18/GENODE-016--reproducible-genode-and-chromium-builds/scripts/) |
| Desktop and replay | [Atlas tests](ttmp/2026/12/18/GENODE-019--html-window-manager-for-independent-genode-applications/scripts/) |
| View recreation | [Notes tests](ttmp/2026/12/18/GENODE-018--javascript-applications-and-native-service-apis/scripts/) |

I normally test with two virtual CPUs, 8 GiB RAM, a 1920 × 1080 display and disposable disk writes. **F12** switches between Sculpt's control interface and the desktop. Use synthetic data. This is research software, with experimental ports, incomplete browser support and deliberately instrumented builds. I don't use it for real accounts or sensitive data.

## About this repository

I'm publishing the source changes and the experiments so other people can read, reproduce and challenge the ideas. The private development histories, raw test logs and personal research vault stay separate. The public history begins with a snapshot of the work already done.

## Running Notebook in a prepared lab tree

Notebook is one experiment in sharing a JavaScript application between a local Blink view and a host browser. The V8 HTTP server, V8 application and native SQLite owner run as separate components. The browser can save a document in the guest. A stale save leaves its draft visible.

Start from the Genode root with the standalone V8 and Blink archives built, the Atlas and GENODE-018 Notes packages staged, the workspace pnpm dependencies installed and the lab toolchain on PATH. Set TICKETS to the absolute path of this repository's `ttmp/2026/12/18` directory. The build reads and writes the lab depot and uses /dev/shm for images.

```bash
bash "$TICKETS"/GENODE-023--*/scripts/01-window.sh
bash "$TICKETS"/GENODE-021--*/scripts/01-build.sh notebook
bash "$TICKETS"/GENODE-021--*/scripts/02-boot.sh notebook demo "" notebook
```

Open [the host editor](http://127.0.0.1:8080/) after the guest logs its listener. This headless launcher uses a disposable snapshot and a loopback forward. The last argument enables forwarding. To retain test documents across boots, replace the empty argument with a new qcow2 path and keep the backing image unchanged. The service has no user authentication. Use generated notes.

### Inspecting a save

Choose **Activity** in Notebook. The application assigns an ID and records the outcome of each command. The host view adds the server's application round trip. These durations overlap. The SQLite interval is part of the application time.

![Notebook showing successful and conflicting saves on the same timeline](ttmp/2026/12/18/GENODE-025--live-inspection-for-javascript-services/sources/activity.png)

On the guest, **Atlas → Components** exposes the configured routes and sampled resource use. Select **application**, then **records** to follow a save to the filesystem. The [activity replay](ttmp/2026/12/18/GENODE-025--live-inspection-for-javascript-services/scripts/) uses synthetic writes, an intentional conflict and a cold restart to test the inspector.

## Installing and replacing an application in Studio

Studio runs a V8 supervisor, a SQLite component and two views of one selected application. The [SDK](guides/26.md) packages service TypeScript, a React view, CSS, HTML and a schema. [Change notifications](guides/27.md) refresh the local Blink window and the host browser. The [catalog](guides/28.md) and [live reload](guides/29.md) guides cover installation and replacement.

![Studio running a replacement Tally package in Atlas](ttmp/2026/12/18/GENODE-029--hot-reloading-javascript-and-html/sources/atlas.png)

Use the prepared checkout described under Notebook above. Run from its Genode root. Set `TICKETS` to the absolute path of this repository's `ttmp/2026/12/18` directory. The boot script runs in the foreground inside tmux. Use a fresh overlay name for the first test. Keep the backing image unchanged for as long as its overlay is in use.

```sh
studio=$(echo "$TICKETS"/GENODE-026--*/scripts)
sdk=repos/gems/experiments/workspace/studio
bash "$studio/01-image.sh"
tmux new-session -d -s studio-demo "bash '$studio/02-boot.sh' studio demo29 demo29"
python3 -B "$studio/04-atlas.py" demo29 open
```

Visit [Studio on the host](http://127.0.0.1:8081/) and wait for **My tasks**. Install the example once and choose **Tally** in the selector.

```sh
python3 -B "$sdk/deploy.py" ../demo29.operator "$sdk/apps/tally"
```

Click **Add observation**. To change the button and the action together, build a temporary copy of the package and increase its version.

```sh
candidate=$(mktemp -d)
cp -R "$sdk/apps/tally/." "$candidate/"
sed -i 's/"version":1/"version":2/' "$candidate/manifest.json"
sed -i 's/value=value+1/value=value+5/' "$candidate/service.ts"
sed -i 's/Add observation/Add five observations/' "$candidate/view.tsx"
python3 -B "$sdk/deploy.py" --reload ../demo29.operator "$candidate"
```

The next click should add five to the existing total. Restart creates fresh JavaScript state inside the same V8 process. The database stays on the overlay. Live replacement requires the active ID, a higher integer version and unchanged schema text. Only deploy trusted code. Access to the operator socket permits execution in the supervisor. The HTTP interface has no installation operation.

The [replay scripts](ttmp/2026/12/18/GENODE-029--hot-reloading-javascript-and-html/scripts/) and [measured results](ttmp/2026/12/18/GENODE-029--hot-reloading-javascript-and-html/sources/evidence.txt) document the checks for compiler errors, incompatible packages, guest restarts and browser navigation. The tests use a separate clean overlay. To stop the demo, send `quit` to its QEMU monitor.

```sh
python3 -B "$TICKETS"/../17/GENODE-006--*/scripts/04-monitor.py demo29 quit
```

## Running independent applications on Atlas

The **fleet** experiment runs two graphical applications and a headless service at the same time. Each service has its own Genode child, address space, V8 isolate and resource budget. Tasks and Tally each have a separate Blink child. Reader can call Tally's exported total method. The manager denies Reader access to the count mutation.

![Independent Tasks and Tally windows on the same Atlas desktop](ttmp/2026/12/18/GENODE-030--independent-javascript-applications-on-sculpt/sources/live.png)

Read the [implementation guide](guides/30.md), [source](genode/repos/gems/experiments/workspace/studio/fleet/), [test scripts](ttmp/2026/12/18/GENODE-030--independent-javascript-applications-on-sculpt/scripts/) and [guest measurements](ttmp/2026/12/18/GENODE-030--independent-javascript-applications-on-sculpt/sources/evidence.txt). The tested profile gives fleet 5 GiB and 12,288 capabilities. Each Blink child has a 2 GiB and 3,072 capability allowance. The measured use is in the [init report](ttmp/2026/12/18/GENODE-030--independent-javascript-applications-on-sculpt/sources/live.txt).

Use a prepared Studio checkout with the source-built standalone V8 and Blink archives, Atlas packages, build directories, pnpm dependencies and lab toolchain already present. Run from the Genode source root with `TICKETS` set to the absolute path of this repository's `ttmp/2026/12/18`. The build uses the existing depot and a separate image directory on disk. It needs an idle build tree. Keep the backing image unchanged while an overlay depends on it.

```sh
scripts=$(echo "$TICKETS"/GENODE-030--*/scripts)
app=repos/gems/experiments/workspace/studio
tmux new-session -d -s build-fleet "bash '$scripts/01-build.sh'"
# After readback succeeds, use an unused overlay name.
tmux new-session -d -s fleet30 "bash '$scripts/02-boot.sh' fleet fleet30 my-desktop"
# Wait for Fleet ready in the serial trace, then install once.
for id in tasks tally reader; do
    "$app/studio" install "$app/apps/$id"
    "$app/studio" start "$id"
done
"$app/studio" list
```

The headless QEMU launcher uses KVM, 12 GiB and two virtual CPUs. The default CLI socket is `../fleet30.operator`. When all three services report ready, use the following commands.

```sh
"$app/studio" call tasks add '"Check the task list"'
"$app/studio" call tally count null
"$app/studio" discover reader
"$app/studio" call reader read null
"$app/studio" logs reader
"$app/studio" profile tally
"$app/studio" inspect tasks
curl http://127.0.0.1:8082/
"$app/studio" restart tally
```

The HTTP endpoint returns Tally's JSON snapshot. To view the desktop, the [monitor tool](ttmp/2026/12/17/GENODE-006--blink-in-a-native-genode-window/scripts/04-monitor.py) accepts `fleet30 'sendkey f12' wait:1 shot:desktop` to dismiss Sculpt's initial component overlay and save a frame. The same tool accepts `fleet30 quit`. Use `studio stop tally` to withdraw one application. Use `studio reload DIRECTORY` for a trusted compatible package with a higher release version. The [automated replay](ttmp/2026/12/18/GENODE-030--independent-javascript-applications-on-sculpt/scripts/06-replay.py) builds a replacement, tests a rejected permission change, compares child IDs and exercises a second boot on the same disk.

Install only trusted local packages. The operator socket controls execution in the guest. This experiment handles normal lifecycle changes. It does not implement automatic crash recovery, package signing or migrations.

## Running the current desktop and editing an application

![Console beside its running project after editing service and view](ttmp/2026/12/18/GENODE-038--an-in-guest-javascript-development-workstation/sources/second-release.png)

The [Atlas launcher](guides/36.md) can install a proposed package, start stopped applications, show recent events and save a layout. [Fleet](guides/37.md) resolves imports and supervises each worker and window pair. [Console](guides/38.md) edits plain JavaScript directly in the guest. [Files and Notebook](guides/39.md) share guarded UTF-8 documents. [Pulse and Web](guides/40.md) demonstrate timed records and pull-based RPC. The [renderer experiment](guides/41.md) measures selective writes and the memory cost of keeping a Blink process per window.

On the prepared checkout described above, use a fresh overlay and an unused name. The boot script uses base-hw, two virtual CPUs, 12 GiB and the loopback port 8082. Run the following from the Genode root with `TICKETS` pointing at this repository's `ttmp/2026/12/18`. A prior native desktop build is needed for relinking. Run the build once and wait for readback and the image digest before booting.

```sh
s=$(echo "$TICKETS"/GENODE-036--*/scripts)
e=$(echo "$TICKETS"/GENODE-038--*/scripts)
tmux new-session -d -s build36 "bash '$s/03-build.sh' >'$s/../build.log' 2>&1"
# After successful build
tmux new-session -d -s desk36 "bash '$s/02-boot.sh' desk36 example"
# After 'Fleet ready packages=0' in GENODE-036/sources/local/desk36.serial
python3 -B "$s/05-exercise.py" desk36 install
```

In an interactive display, press F12 to dismiss the Sculpt overview. Select Atlas → Review → Install, search for Monitor and press Enter. In Developer console select Code editor → Run project. Change the increment line, edit the button label and run again. The revised JavaScript is persisted by the guest. The current project format has no database, network or declared RPC imports. Only run your own trusted programs.

For a headless replay, leave the pointer and keyboard untouched after the install command. Run these in sequence, waiting for each to finish. They exercise the default 1920 × 1080 display. The last script intentionally terminates the Tasks worker twice to exercise recovery, imports test documents and saves the session. Use a disposable overlay.

```sh
tmux new-session -d -s editor38 "python3 -uB '$e/01-editor.py' desk36 >'$s/../sources/local/editor.log' 2>&1"
# After PASS in editor.log
tmux new-session -d -s save36 "timeout 300 bash '$s/08-save.sh' desk36 >'$s/../sources/local/save.log' 2>&1"
# After PASS in save.log
curl http://127.0.0.1:8082/samples
repos/gems/experiments/workspace/studio/studio --socket ../desk36.operator list
python3 -B "$s/06-input.py" desk36 quit
# Wait for the boot tmux session to exit before reopening the disk.
tmux new-session -d -s cold36 "bash '$s/02-boot.sh' desk36 example"
# After Fleet reports the installed packages
python3 -B "$s/05-exercise.py" desk36 recover
```

The recovery check reads the catalog without launching anything. [Process traces](ttmp/2026/12/18/GENODE-038--an-in-guest-javascript-development-workstation/sources/processes.txt) distinguish a release change from a process restart. Earlier sections describe historical configurations. For the exact seven-application run and its older Web mock, use commit `4e78f03` of this lab.

## Historical seven-application desktop

[GENODE-035](guides/35.md) combines Notebook, Tasks, Files, Monitor and the developer console with a headless FTS5 indexer and a web service. Five independent Blink windows and seven V8 workers ran together on base-hw.

![Monitor and a recovered full-text search in Notebook](ttmp/2026/12/18/GENODE-035--a-working-javascript-desktop-on-sculpt/sources/post-search.png)

Use the same prepared source tree and `TICKETS` directory described above. The Fleet guest needs exclusive use of the local port 8082. The replay uses a fresh `demo35` overlay, the default screen geometry and an uninterrupted sequence of mouse and keyboard events. Run each command after the preceding one finishes successfully. Keep the backing image unchanged across the two boots.

```sh
scripts=$(echo "$TICKETS"/GENODE-035--*/scripts)
tmux new-session -d -s build35 "bash '$scripts/01-build.sh'"
tmux new-session -d -s check35 "bash '$scripts/07-first-run.sh'"
tmux new-session -d -s recover35 "bash '$scripts/10-recover.sh'"
```

After the second boot, `curl http://127.0.0.1:8082/` returns document and task counts. Use `repos/gems/experiments/workspace/studio/studio --socket ../desk35.operator list` to inspect the installed packages. Only stage trusted local code. The Console activates a compatible package selected with the operator's `stage DIRECTORY` command. Files lists metadata in the records component's guest filesystem. Monitor shows Fleet children and broker calls.

The [two-boot evidence](ttmp/2026/12/18/GENODE-035--a-working-javascript-desktop-on-sculpt/sources/evidence.txt) and [measurements](ttmp/2026/12/18/GENODE-035--a-working-javascript-desktop-on-sculpt/sources/measurements.txt) describe the qualified run. The UI actions were exercised in phases. The first-run script collects those actions for repetition.
