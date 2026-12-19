---
Title: Intern guide to Native HTML packages and the Relay document
Ticket: GENODE-042
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/renderer/document.cc
      Note: Document load and callbacks
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/policy.js
      Note: Per-child routes
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/stage.py
      Note: ROM content
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/index.html
      Note: Application entry
ExternalSources: []
Summary: Native HTML packages and the Relay document
LastUpdated: 2026-12-19T13:35:11.144175546-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to Native HTML packages and the Relay document

## 1. Start with the bytes the browser needs

Open the Slop repository at revision `a96d1eb5` and read `apps/relay/index.html`. It contains an empty workbench, a header and a list of scripts. The script that declares the event reducer precedes the script that uses it. The UI code registers handlers before the last script requests any capabilities. A page that displays the header and never leaves “Loading the workbench…” can have a perfectly functional compositor and a missing last script.

The first job is to get this specific application running inside a real guest window. Sculpt is the Genode system we boot. The base-hw kernel and Genode core supply the process and memory facilities. A component called init consumes a configuration describing which programs to start and which services each may request. Fleet is our manager for an init instance dedicated to applications. Atlas is a separate component that places their native windows. Each graphical Studio program has a standalone V8 worker and an independent Blink client. Blink supplies the DOM, CSS layout and painting. There is no Qt layer in this path.

The supported package contains a trusted local HTML entry point, local styles, ordered classic JavaScript and build-time module imports. Assets may be embedded as data URLs or compiled into the document. The input is a reviewed application directory in the build checkout. This is not a general web crawler or a network loader. A package can select only a document staged by the operator. Generated, less trusted applications have a separate lifetime in GENODE-046.

### Measure before changing the protocol

I followed the entry document's local script and stylesheet references and summed their file sizes with the entry file. The result was 309,674 bytes. That excludes the separately loaded PDF library. The `Channel::capacity` expression in `services/include/channel.h` evaluates to 65,536 bytes. Even without encoding overhead the initial page takes five such records. An ordinary Studio snapshot repeats the source of the view as state changes. Expanding every channel to fit this specific application would multiply the reserved space and move identical source on every read.

The existing Blink client already reads an HTML file through the component's virtual filesystem. Genode's ROM service supplies immutable data to a reader through a dataspace, a capability naming a memory object that the reader can map. The right place for nearly all of these bytes is the existing HTML ROM. Keep the smaller messages for operations such as opening a model session or writing a chat header.

## 2. Follow an application from source to the screen

A desktop build has two installations. The operator stages executable code and immutable files into the guest image. At runtime Fleet installs a small package record that describes a service and its grants. The second operation may occur many times on a single boot. An existing image cannot acquire a new ROM merely because a manifest names it.

```text
apps/relay/index.html + scripts + style.css
                   |
          host document build
                   v
     relay.html in the Fleet archive           service.ts + schema.sql
                   |                                      |
          init ROM routing                         Studio compiler
                   |                                      |
       blink_window opens /index.html             installed package
                   |                                      |
            original Blink realm  <--- Report ---> worker for relay
                   |
         pixel buffer and Gui view
                   v
             Atlas placement
```

First inspect the common path in `workspace/studio/build.mjs`. The service compiler uses esbuild and returns a JavaScript factory. The shared React document is built separately. Fleet's stage script currently copies that same document for every application. The new path must select the Relay document for the Relay client while continuing to display Tasks through the existing React client. Leave the Relay application in its own repository and consume it as an explicit build input. A second editable copy would immediately diverge when Slop changes a tool.

### Construct the document

A classic browser script can intentionally create bindings used by the next classic script. Turning all files into independent modules would change name resolution. Preserve the original order and global scope. When a resource actually is a module, use the workspace's existing esbuild installation to resolve its local dependencies at build time. I probed the installed compiler with a local ES module expression. It emitted an immediately invoked function without a runtime import.

```text
read the reviewed HTML and list its declared resources
resolve each local resource inside the application root
replace local stylesheet with its embedded text
for each script in document order
    retain bootstrap expressions in place
    inline trusted classic code or bundle a local module
    protect HTML closing sequences in the generated text
install host capability methods before the first consumer executes
write the complete document and record its byte length
```

Prefer a build error on a missing named input over an apparently successful document containing a URL this Blink host cannot load. Preserve the original license for vendored libraries. Inspect the output for accidental build-host paths. A trusted input directory does not make strings produced by a model trustworthy. Never append an artifact body to this privileged document.

### Deliver the right file

Genode init routes requests using the child's identity, service type and label. The existing VFS config requests a module named `index.html`. Insert a specific ROM rule for the Relay window before the generic ROM rule. The right-hand label selects the staged document. The same technique can identify the role used to pick a larger workbench viewport. The 1,920 × 1,080 guest display must leave the Atlas top strip and window title accessible. Test narrow layouts as well as the multi-pane layout.

The smallest alternative is to replace the shared Studio document globally. It would cause every application's window to run Relay, including the applications that the workbench is meant to inspect. A per-client route retains the existing composition model.

## 3. What runs once the document opens

The native entry point reads the role and opens GUI and Report connections. The GUI session supplies the framebuffer and a view. The Report session carries a small request to the matching worker and returns a response later. Inspect the following calls in order.

| API or file beneath repos/gems/experiments | What to inspect |
| --- | --- |
| `workspace/studio/fleet/stage.py` | Raw assets and runtime content list. A copied file must be declared to reach the guest. |
| `workspace/studio/fleet/policy.js` | Function graph emits per-child routes. Put specific matches before a wildcard. |
| `blink/src/app/blink_window/main.cc` | Window construction, role, timer, paint and response handlers |
| `blink/renderer/document.cc` | InstallPage calls ForceSynchronousDocumentInstall. The initial context receives the native genode object. |
| `services/include/channel.h` | Client send, pending flag and response notification |
| `workspace/studio/fleet/worker.js` | Serialized worker operations, package bootstrap and application reads |
| `desktop_shell/ui/main.tsx` | Registry handles and layer geometry emitted by Atlas |

Native `genode.request(text)` provides asynchronous delivery. A request buffer is busy until its reply arrives. Use one page queue to serialize simultaneous calls, return results to their own promises and continue after a failure. Avoid replacing the browser's DOM with the result of each request. The original page manages its own dock and conversation state.

## 4. Build and qualification sequence

Start in the prepared Genode checkout with the standalone V8 archive, native Blink document library and GENODE-036 prerequisites. Use the test overlay for this ticket. Keep the working run2 disk untouched. Capture serial output in the ticket's ignored local directory. The image packer updates build files transiently, so only one process should run it at a time.

1. Build a document from the actual Relay tree and inspect the final script order and size. Verify a module input with a local dependency.
2. Stage the file and check the runtime manifest and package dependencies. Confirm the guest reads the matching bytes using the build digest and a runtime marker.
3. Install the worker package through the private operator socket. Observe worker readiness, first DOM output and Atlas mounting separately.
4. Open a normal Studio application beside Relay. A successful second app is the direct test that routing stayed selective.
5. Type into the composer, use a dock control and capture an original QEMU frame. A host Chromium screenshot alone establishes only that the source is valid there.

A missing ROM points to packaging or routing. An original header with no controls points to script order or initialization. A first frame that updates only after a click points to the event pump or presentation. Check each boundary before modifying the next one.

## Later

- Arbitrary URL navigation belongs to the full browser application.
- A general uploadable resource archive would allow new HTML packages without image generation.
- Incremental replacement of a loaded HTML realm needs a separate state migration policy.
