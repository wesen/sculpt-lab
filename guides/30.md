---
Title: Building a JavaScript application manager with Genode init and Atlas
Ticket: GENODE-030
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/channel.h
      Note: Report sessions
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/supervisor.js
      Note: Single application baseline
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/os/src/init/main.cc
      Note: Config input and state report
ExternalSources: []
Summary: Genode child management, capability routes, Atlas windows, typed calls and developer tools
LastUpdated: 2026-12-18T20:15:20.205885573-05:00
WhatFor: ""
WhenToUse: ""
---

# Building a JavaScript application manager with Genode init and Atlas

## The experiment

Start two applications, add a row to one, stop the other, and prove that the first application still has the same process and data. This is the shortest useful description of the project. The words “same process” matter. A screen may display saved data after a program has restarted. We need a record from the component that created the program, a second observation from inside the service, and an independent request after its neighbor stops.

This ticket consolidates the proposed 030 through 034 into one tested path. The desktop demonstration numbered 035 remains separate. The intended reader knows how to run a command, read JavaScript and follow a C++ constructor. This guide introduces the Genode concepts as they become necessary.

| Original milestone | Responsibility | Observable result |
|---|---|---|
| 030 | Manage processes | An application starts, stops and restarts without a guest reboot |
| 031 | Translate manifests to authority | A service can use only its assigned database and approved interfaces |
| 032 | Manage graphical clients | Each graphical application has a separate Blink window in Atlas |
| 033 | Discover and call services | A caller can enumerate its imports and invoke a type-checked method |
| 034 | Operate the system | A local tool can install, control, observe and replace packages |

## Start with the earlier system

Open `repos/gems/experiments/workspace/studio/supervisor.js` in the Genode checkout. Find the variable named active. It holds one package and one service object. The service is created by evaluating compiled developer code and calling its default export. The closure remembers values between requests. The SQLite component remembers values between boots. When launch assigns another object to active, both the local window and the browser follow the new selection.

Replacing active with a JavaScript Map would be the simplest way to keep multiple closures. It would leave those closures sharing an isolate, a failure boundary, a database client and a resource budget. A fault in the V8 host would still terminate every application. The unit we need is a Genode child. Each service gets its own instance of the existing js_service executable. Each graphical client gets its own blink_window executable. We can reuse both binaries for different applications because they take their program or document from a data source.

Read the current system in this order. Paths starting at experiments in the text are relative to `repos/gems/experiments`.

- `workspace/studio/build.mjs` builds the service and view as separate JavaScript programs. The shared client contains React, Redux Toolkit and the transport.
- `js_services/src/app/js_service/main.cc` initializes ICU and the V8 platform, creates an isolate and runs the receiver loaded from service.js.
- `services/include/agent.h` creates native sessions, enters the isolate and executes a microtask checkpoint after each incoming event. Promise continuations need this checkpoint.
- `services/include/channel.h` implements a bounded request and response over a Report session. Read submit, dispatch, finish and obtain_response in order.
- `services/src/app/records/store.cc` and `services/include/database.h` execute SQLite operations. A Report response carries JSON back to the caller.
- `blink/src/app/blink_window/main.cc` gives a local document a Gui session, input and a Report client.
- `desktop_shell/src/app/desktop_shell/main.cc` and `desktop_shell/ui` turn the window manager's view list into the Atlas desktop.

## A child, a session and a route

A component has its own address space. Its parent decides how much RAM and how many capabilities it may consume. A capability is a kernel-supported reference through which an object can be used. A session request names a service and may include a label. The parent's route selects the service provider and determines the identity presented to that provider. An application cannot grant itself a session merely by adding a property to a JSON object.

A ROM session supplies a readable dataspace. Its producer can signal that a new version is available. The consumer calls update and reads the new contents. A Report session lets a client submit bytes in a shared buffer. The lab also uses the optional response facility and a signal to avoid blocking V8 on a service call. A Gui session lets a graphical component present a view and receive input. An application with no graphical client requires no Gui route.

The following diagram separates the fixed children that remain present for the life of the desktop from the variable children managed by a second init.

```text
Sculpt runtime
  |
  +-- manager       standalone V8, operator, catalog, broker
  |      | supplies config ROM       ^ receives readiness and calls
  |      v                            |
  +-- fleet         Genode init ------+
  |     |
  |     +-- tasks       js_service --------> records
  |     +-- tasks_ui    blink_window ------> tasks
  |     +-- tally       js_service --------> records
  |     +-- tally_ui    blink_window ------> tally
  |     +-- reader      js_service --------> manager --> tally
  |
  +-- records       SQLite files on the writable volume
  +-- studio_serial pc_uart, second QEMU serial port
  +-- wm and shell  window management and Atlas presentation
```

The existing Sculpt deployment is the right place to describe the fixed services. A package installed from the developer workstation should never have to edit that deployment. A second init provides the changing part. An alternative is to implement a parent and manually create PD, CPU, ROM and LOG sessions for every application. The existing sandbox library already implements that machinery. Keeping init as a separate component also makes an authoritative resource report available without exposing the manager's native heap to the children.

## Constructing and observing the process graph

Read `repos/os/src/init/main.cc`. The config signal handler updates an Attached_rom_dataspace, reads a Node, configures the optional reporter and calls Sandbox::apply_config. This checkout uses Genode's hierarchical configuration syntax. The specification in `repos/os/src/init/init.hsd` describes parent-provides, start, binary, provides and route. Inspect `repos/os/src/lib/sandbox/child.h` as well. The implementation tracks a version attribute on each start node to force a particular restart.

The manager publishes the complete desired graph on each lifecycle change. The configuration producer must retain its latest bytes even when init has not connected yet. Use the ROM signal mechanism rather than a timer that repeatedly rewrites identical configurations. The first usable graph may contain no applications. An attached init must still be able to subscribe.

```text
config
+ parent-provides
  + service ROM
  + service Report
  ... other explicitly used services ...
+ report | ids: yes | child_ram: yes | child_caps: yes
+ start tasks | version: 1 | ram: 64M | caps: 1024
  + binary js_service
  + provides | + service Report
  + route
    + service ROM | label: config | + parent | label: service.config
    ... runtime files, bootstrap and approved sessions ...
-
```

This fragment illustrates the structure. Use the generated full configuration to run the experiment. A route for the program executable alone does not supply the dynamic loader, standard library, ICU data, entropy source and timer required by that program. A Blink client additionally needs fonts, renderer resources and its own configuration. Compare the staged runtime files under `depot/lab/pkg/js_svc_app/local` and `depot/lab/pkg/notebook/local` when a new child stalls before its first log.

There are three distinct sources of truth. The catalog describes installed packages. The desired graph describes the children requested by the manager. The report from init describes the children it has actually created. A worker may have a process and still be awaiting its schema or service initialization. Give the worker its own readiness message. A successful write to the config ROM cannot stand in for that acknowledgement.

```text
install(package)
    validate the package and its complete manifest
    commit a catalog record keyed by its stable identifier

start(id)
    find the installed package
    reserve the declared budget in the desired graph
    assign a new incarnation
    publish all desired children

worker boot
    request the assigned package using the routed caller identity
    initialize private storage when granted
    construct the service and announce readiness
    accept view commands and broker requests

stop(id)
    withdraw the service and its optional window
    retire pending calls belonging to the old incarnation
    publish the remaining children
    observe the new init report

restart(id)
    advance only the target incarnation
    publish the graph with that version on both target children
```

## The package contract and resource policy

Begin with the application directory used in 029. The manifest describes the identifier, display title and integer release version. The service is a TypeScript default export. The view is a React function receiving state, act and busy. The schema is an idempotent SQLite initialization program. The stylesheet and header fragment are trusted developer resources. A headless program needs no view. The developer controls which packages are installed on this private experimental system.

The supported domain is locally built packages for this x86-64 base-hw deployment. Identifiers use the existing lowercase Studio grammar. Reserve the renderer suffix so a service cannot collide with another application's window. Use declarative scalar RPC signatures with explicit imports. Use private SQLite or no storage, an optional window, and a separately granted network facility. The package compiler and the guest must agree about the shape. The guest validates incoming bytes independently. A deployment tool can be replaced by another sender.

```json
{
  "id":"reader","title":"Reader","version":1,
  "database":"none","window":false,"network":false,
  "resources":{"ram":64,"caps":1024},
  "imports":["tally.total"],
  "exports":{"read":{"args":"null","result":"number"}}
}
```

The initial service allocation of 64 MiB and 1,024 capabilities comes from the existing Studio V8 deployment. The initial renderer allowance of 2 GiB and 10,000 capabilities comes from the tested Notebook package. These are quota assignments. Use the report's usage fields to discuss consumption. Reserve capacity for init and its session metadata when adding budgets. Expose resource limits as a supported profile instead of accepting unbounded requests. An unchecked sum can leave the parent unable to create the final child.

The simplest storage API accepts a database name supplied in a request. That would let a program ask the storage owner to open a neighbor's file. Bind the database to the identity attached to the Report session by the routing graph. Check the label at the storage owner. A package with no storage should lack the database route entirely. Apply the same principle to networking. A declared grant should determine whether the child can open a Nic session. A Boolean exposed only to JavaScript is insufficient.

## Service calls and discovery

The manager already knows which packages are installed and which instances are ready. It can mediate a small typed interface without requiring every consumer to hold a permanent session to every possible provider. Direct child-to-child Report routes are simpler for the paired window and service, where the endpoints have the same lifetime. They complicate discovery and reconnection when a provider may disappear independently. Use direct routing for the view and a broker for optional calls between applications.

A package publishes names and argument and return types. Its imports contain qualified method names. Discovery returns only approved methods with a ready provider. Recheck the grant and readiness when dispatching. A request can be delayed between discovery and execution. Restrict the initial type vocabulary to JSON scalars used by the demonstration. A method can read the stored counter without exposing the database handle or a SQL endpoint.

```text
reader           broker                         tally
   | call total     |                             |
   |--------------->| check routed reader label   |
   |                | check reader imports        |
   |                | validate null argument      |
   |                | deliver to ready instance ->|
   |                |<----------- numeric result  |
   |                | check token and result type |
   |<---------------| reply on original session   |
```

Report clients have one shared buffer and one outstanding request. A worker that waits for a broker command must keep a separate path free for its own outgoing calls. If both directions use one pending slot, the first wait can prevent all subsequent progress. Keep the original caller's completion token until the provider responds. Remove pending state on stop or restart. A late response must never be attributed to a newly started worker.

## Windows, replacement and developer commands

Use one Studio shell document per GUI child. Its requests go directly to its own service. The HTML window manager receives the label of each graphical session and can derive a stable application identity from the nested child name. Associate the frame with the current view ID. Remove it when the view disappears. Two simultaneous surfaces prove that a global selector has disappeared only when they can maintain different state and survive independent lifetimes.

A service restart creates a new process. A compatible live reload should replace the service object and its view inside existing processes. Require a higher package version, the same identifier, unchanged schema and unchanged grants. A grant change needs a new configuration review. For the live path construct the candidate, read a snapshot, update the catalog, activate it and invalidate the local view. Explicitly distinguish discarded closure state from durable rows.

Use the local operator tool from the Genode source root. The target interface follows. All commands share a private host socket connected to the second UART. Normal applications cannot submit administrative commands to a public HTTP endpoint.

```sh
studio=repos/gems/experiments/workspace/studio/studio
"$studio" install repos/gems/experiments/workspace/studio/apps/tally
"$studio" start tally
"$studio" list
"$studio" inspect tally
"$studio" logs tally
"$studio" profile tally
"$studio" call tally total null
"$studio" discover reader
"$studio" restart tally
"$studio" reload ./revised-tally
"$studio" stop tally
```

Inspection should include both the declared budget and observed child state. Log output should distinguish lifecycle events from application text. Profile a measured interval and identify its clock. End-to-end operator time includes the compiler and serial transport. A guest duration for a broker dispatch covers a different operation. Do not add the two as independent costs.

## Implementation and review sequence

First build the manager and an empty init. Verify that a cold start accepts a list command. Add a headless worker and confirm that the service emits a ready message. Exercise the RPC path before introducing a renderer. Then launch the two graphical applications, modify state and take a screenshot of both windows. The following tests give independent readers a way to falsify the result.

- Capture the report before and after restarting Tally. Its process identity must change while Tasks keeps its original identity. Check an actual Tasks request afterward.
- Ask Reader to call an approved method and an ungranted one. Try an argument of the wrong type. Confirm that rejection precedes the provider's mutation.
- Compare a live replacement with a restart. Check the process identity, version, result and persistent row separately. Submit an invalid build before the valid one.
- Remove a window, inspect the desktop and verify that the other client still responds. Exercise the headless service without creating a window for it.
- Shut down the test guest and reuse its writable overlay. List installed packages and check persisted application state. Do not reuse the user's Notebook or Studio overlay.

The ticket scripts directory owns the reproducible build, launch, test and capture commands. Keep substantial generated images and raw logs in its ignored local evidence directory. Commit compact traces, source changes and selected screenshots. For publication, compare the exported source tree with the tested revision and link the actual source and evidence in the article.

## Later

- GENODE-035 assembles a larger desktop demonstration after these mechanisms are qualified.
- Hostile package distribution requires an installation policy and stronger checks around executable developer content.
- Schema migrations need a durable version transition separate from compatible live reload.
- CPU scheduling policy and hard real-time guarantees need measurements beyond per-child resource reports.
