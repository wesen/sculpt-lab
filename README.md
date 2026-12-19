# Sculpt Lab

**What would a desktop look like if JavaScript were a first-class way to write operating system services?**

This is my exploratory lab for trying out a few OS ideas on [Genode](https://genode.org/) and [Sculpt](https://genode.org/documentation/sculpt). I started by trying to boot Chromium on a microkernel. That turned into experiments with independent V8 processes, HTML window management, and how much authority a graphical application really needs.

![Atlas running a web browser, a native drawing program and Folio](images/atlas.png)

*Atlas on base-hw under QEMU. The HTML desktop positions three separate Genode clients. Sketch owns its drawing surface. The browser and Folio own theirs.*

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
