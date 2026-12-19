---
Title: Intern guide to Generated applications and isolated computation
Ticket: GENODE-046
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/channel.h
      Note: Transport bounds
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/manager.js
      Note: Worker identity, graph publication and lifecycle
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/policy.js
      Note: Generated child routes
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/tools.js
      Note: Relay tool implementations and computation prelude
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/views.js
      Note: Preview selection
ExternalSources: []
Summary: A guide to separate Blink previews, isolated V8 calculations, subagent sessions and exports in Relay.
LastUpdated: 2026-12-19T13:36:49.997146896-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to Generated applications and isolated computation

## 1. What to build and what to measure

A user asks Relay to draw an interactive calculator, changes the specification and then asks how many versions of that calculator exist. Three computations occur. Relay records the source for each version, a browser executes one version of the application, and a separate JavaScript computation reads a selected snapshot of the workspace. The first operation needs storage. The second needs a display. The third needs neither a display nor persistent write access.

GENODE-046 separates those operations on Sculpt. A successful demonstration must show the original Relay tool semantics, creation of real Genode children, an interactive preview in Atlas, and a finite lifetime for a calculation. A static screenshot of HTML is insufficient evidence for the computation. Conversely, a returned number does not demonstrate where code ran. Keep the named process report, the result and the source of the stimulus together.

The supported domain is a local developer running the pinned Slop Relay page in the laboratory image. The operator selects which model tools may run. The input to a preview is one self-contained HTML document with inline assets. The input to a calculation is a JavaScript function body and a JSON snapshot with the fields specified by Relay. Source from a model must be treated as untrusted. Test with deterministic, self-authored examples. The initial design provisions one foreground preview and one active worker task. Inference subtasks are separate sessions and can overlap. No guest executes a generated program on the host.

The primary repositories are the Slop application tree at `~/code/wesen/slop-computer/apps/relay` and the Genode working tree at `~/code/others/sculpt-lab/source`. All Genode paths below start at `repos/gems/experiments` unless otherwise stated. The parent ticket directory contains scripts and evidence. The local image, browser session and raw serial logs remain outside the tracked source tree.

## 2. Read the existing application first

The original application is a set of classic browser scripts loaded in order. Its global declarations are shared within the document. There are two low-level extension points in this application. `artFrame(a, code)` determines how the Preview tab represents a version of an artifact. `runInWorker(code, env, signal, ms)` determines how a calculation runs. The other parts of Relay already implement the application logic required by this experiment.

| Slop file | Symbols and responsibility |
| --- | --- |
| `js/agent.js` | A run processes tool calls, checks the current mode and records results. |
| `js/tools.js` | `TOOLS.create_artifact`, `update_artifact` and `read_artifact` manage versions. `TOOLS.run_js` forwards code and a snapshot to a worker. |
| `js/views.js` | `VIEWS.artifact` selects a version and renders Preview, Code or Diff. `artFrame` constructs the original browser frame. |
| `js/store.js` | `ST.saveObj`, `ST.saveCode` and `ST.loadCode` persist and reopen the selected version. |
| `js/tools.js` | `workspaceSnapshot` selects the fields that may be read by a computation. `WORKER_PRELUDE` defines the read API and gathers console messages. |
| `js/images.js`, `js/export.js` | Prepare image bytes and export data. `saveFile` calls the downloads capability. |
| `js/boot.js` | Resolves the capability set and restores the workspace after a restart. |

Trace the create operation before reading the infrastructure code. It validates a complete, nonempty source string of at most 200,000 JavaScript string units, allocates an object ID, appends a version, and inserts an artifact reference into the run. The storage service receives the code and object metadata separately. The application can display a version later by loading the source using that object ID and the selected index. The display transport should have no reason to create a new persistent copy of the artifact.

The browser normally loads the source as the `srcdoc` of an iframe with a restrictive sandbox. A simpler port could keep that iframe. The goal here includes an independently observable and replaceable application on the desktop. A separate `blink_window` makes its lifetime and resource use visible to Genode. Keep version management, Code and Diff in the original page. Select the version there and explicitly request the separate preview. The control must also let the user stop a running preview even if its scripts stop responding.

A calculation differs from a preview. The original `run_js` builds a snapshot, creates a browser Worker and supplies the existing prelude and user code. The prelude exposes aliases for artifacts, documents, chats, images and widgets. The computation may read current artifact source and document text. It receives only metadata for several other objects. In particular the snapshot can contain sensitive user text. Make that disclosure clear to the operator. A disposable process limits the lifetime of the computation but cannot remove information intentionally copied into its input.

## 3. Map the work onto Genode

A child is a Genode component instance with its own execution context and a set of routed services. An application package describes the children Fleet should request. A windowed package consumes one worker and a Blink client. A headless package consumes a worker only. The graph generator in `workspace/studio/fleet/policy.js` converts these declarations into the configuration for nested init.

```text
Relay Blink window
   |  relayCall("compute", request)
   v
Relay V8 service --- user files and assets ---> Records
   |  control session
   v
Fleet manager -----------------------> nested init
   |       ^                               |
   |       | read input / submit result    +-- relay_task
   |       +-------------------------------+   standalone V8
   |                                       |
   +---------- read preview source --------+-- relay_preview
                                               |
                                               +-- relay_preview_ui
                                                   Blink + Gui
```

Only Relay may initiate a job through its labeled control session. A task can read its own input and return a result for the current launch epoch. A preview worker can only deliver the active preview document to its window. The manager chooses the IDs, binary, quotas and routes. The message from the page must not contain a service configuration or a caller-selected process name. The worker must have neither a private database nor a NIC nor imports from other services. The preview needs Gui access for its window. Its worker has no storage grants.

The simplest way to run JavaScript is to evaluate it in the existing Relay service. This would put a potentially nonterminating computation in the process responsible for the user interface and data. Instead use `lifecycle` to request a temporary child. This reuses graph capacity checks and retirement while keeping generated programs out of the installed package catalog. Choose a single preview because every graphical application already consumes a service quota plus a window quota. Launching a newer version replaces the earlier preview. Reopening a saved version starts another execution of its stored source.

Fleet currently requests 64 MiB and 1,024 capabilities for a minimum service, and 704 MiB and 2,048 capabilities for a window. These are the existing admission parameters, not measurements of current memory use. With one preview and one task the extra requested budget is 832 MiB and 4,096 capabilities. Actual allocation must be observed in the child report. The previous full desktop reached the cap budget. Check the desired graph in the new profile before promising both operations simultaneously.

## 4. Control operations and the data boundary

Use the same bounded exchange as the other Relay capabilities. The page calls `window.relayCall("compute", request)`. The trusted Relay worker forwards the operation to Fleet. The manager sees the session label and current epoch. A child uses the separate `api.compute(request)` method. The caller cannot switch from one identity to another by adding fields to the request.

| Proposed responsibility | Payload and reply |
| --- | --- |
| Begin input | Select task or preview, reserve a fresh job number. |
| Append input | Job, next input offset, bounded piece. Acknowledge the next offset. |
| Start | Publish the child graph and associate this exact launch epoch with the job. |
| Read in child | Request the next piece of the child's own input. Signal when the last piece is delivered. |
| Finish in task | Supply the serialized logs and result through bounded pieces. |
| Observe in Relay | Query for progress and read the result. Allow the user to cancel. |
| Retire | Stop the matching ephemeral child graph and discard transient buffers. |

The native transport in `services/include/channel.h` allocates sixteen 4,096-byte records per request. The Relay page protocol targets half of that capacity to allow other layers to enclose the request. Raw JavaScript string length is insufficient for predicting the serialized size. A single NUL character can occupy six bytes in JSON. A nested serialization can escape the resulting backslash. Take at most 4,096 UTF-16 units per piece, the 32,768-byte budget divided by eight. A direct Node probe measured 24,644 bytes for one representative page envelope of 4,096 NULs and the same for isolated high surrogates. Validate actual framing at the final transport. Preserve complete surrogate pairs when the next boundary crosses one. Reassemble text before parsing the complete JSON input.

Limit transient state. The manager runs in a service with a 64 MiB quota and needs headroom for graph publication and other packages. The supported working set must account for serialized input, the accumulated copy, temporary JavaScript strings and the result. Establish a bounded upper limit and measure it with text that spans multiple pieces. Reject an unsupported snapshot visibly. Silently cutting a workspace would make a calculation appear successful on incomplete data.

### Task lifecycle

```text
begin task with input
    upload code, Relay prelude and workspace snapshot in pieces
    start the reserved task package and arm the manager timer
    while awaiting completion
        poll for result from the Relay page
        if cancelled, retire this task and release the slot

inside task process
    capture the runtime bridge privately
    remove the global binding
    read the task input through the task's own session
    construct the prelude and invoke it with code and snapshot
    emit a serialized result with logs, or an error

on manager alarm
    compare elapsed monotonic time against the current deadline
    retire the matching unfinished task
    let the waiting page observe timeout
```

Use Relay's ten-second Worker timeout as the starting deadline. The deadline is enforced outside the process doing the work. A timer callback in that process could never run while the calculation monopolized the JavaScript thread. The manager must remain available while the calculation is outstanding. A long-lived pending operator request would prevent an independent cancel through a single pending channel, so return from Start promptly and poll. Process startup is included where time is measured from graph publication. Record which interval is being reported.

The native runtime adds a global `host` function to its context. Preserve the binding only inside the trusted runtime closure and remove it from the computation global before invoking the generated body. The Function constructor resolves globals in the destination realm. A host probe confirmed that a function built with the constructor saw `typeof host === "undefined"` while a previously captured lexical binding remained usable. This check supplements the route restrictions. Treat the child as untrusted at every manager entry regardless of what JavaScript names the child sees.

### Preview lifecycle

The trusted bootstrap in `workspace/studio/relay/preview.html` reads a complete source over its application session. It owns neither the Relay editor nor the session for other applications. Remove the bootstrap API before evaluating generated source and replace the initial document. Check this operation in the native Blink build because the desktop renderer retains a V8 context and exposes a native callback. A host browser test establishes the expected DOM behavior only. Repeated activation of a preview must retire the preceding pair. A newly displayed title must be traceable to the clicked artifact version.

## 5. Images, export and subagents

Use Relay's actual image and export functions. The supported downloads capability receives `{filename,data}`. The page constructs text or binary content. Store text in the versioned application file tree below `exports/`. Encode supported binary MIME types as data URLs for the text-backed store and reconstruct the bytes when checking an export. Reject path separators and traversal before requesting a file operation. Opening a file dialog on the host is unnecessary for an operation scoped to a guest application. Verify PNG dimensions and the PDF signature independently of the UI toast.

The original `spawn_subagents` handler creates child chats, propagates model and mode, submits the child prompts, and waits for their completions. Preserve the existing one-to-four task validation and the negotiated agent budget. Subagents are separate keyed inference sessions through GENODE-044. A child chat and a disposable V8 computation are different resources. Check that overlapping sessions retain their own IDs and that cancellation reaches the selected child. A deterministic fake response can verify the page handler without establishing anything about model quality.

## 6. Implementation order and review

1. Read `fleet/manager.js` at `handle`, `supervise`, `lifecycle` and `retire`. Reserve both names and keep the normal install operation from claiming either name. Do not restart ephemeral jobs on an unexpected exit.
2. Add the scoped compute operation to the worker and route only the preview's fixed request type. Confirm that the page calling the named target cannot select the work of another child.
3. Add the manager code to `relay/compute-manager.js`. Link it into the manager program with the existing staging path. Keep the generated payload separate from the configuration and from the code executing in the manager.
4. Add the page implementation to `relay/compute.js` after the original tools, views and export scripts. Preserve the original tool contracts, including approval before execution and cancellation during it.
5. Stage `preview.html` for the reserved preview window and test it with an ordinary self-contained document before using model output.
6. Exercise one operation at a time and then perform the combined test. Capture results and failure details in the diary. Review changes at commit boundaries before copying the final technical analysis into the vault.

### Acceptance laboratory

- Create a two-version program with a button that changes a displayed number. Inspect source, diff and version metadata. Run each version and inspect the actual process report before and after replacement.
- Execute a read-only calculation over the snapshot, log one message and return a number. Check a syntax failure, a cancelled task and the watchdog after an unfinished task. Verify retirement of the worker and successful reuse of the slot.
- Exercise a payload larger than a single native channel. Compare the complete received text with the submitted text, including a non-ASCII character across a piece boundary.
- Inspect the generated child routes and test a message using a previous epoch. Record an explicit rejection at the manager and no change in the current job.
- Export a text document and an image. Compare the reloaded bytes and inspect one generated PDF if supported by the staged renderer. Exercise parallel child chats through distinct inference session keys.
- Distinguish host and guest evidence throughout. A captured test transport can demonstrate message shape. The native image is needed to establish process creation, rendering, scheduling and retirement.

## Later

- Concurrent preview windows require explicit user controls and a larger measured admission budget.
- Downloads to the host filesystem require a separate destination and permission policy.
- Long-running calculations require scheduler accounting beyond the inherited short Worker deadline.
- General web navigation and external resource loading require a browser service beyond the local document renderer.
