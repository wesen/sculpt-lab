---
Title: Managing a persistent application catalog inside a running guest
Ticket: GENODE-028
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/src/app/blink_window/main.cc
      Note: Local renderer
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/js_services/build
      Note: Runtime packaging
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/agent.h
      Note: Native service boundary
ExternalSources: []
Summary: Managing a persistent application catalog inside a running guest
LastUpdated: 2026-12-18T19:20:55.024132345-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-028 — Managing a persistent application catalog inside a running guest

GENODE-026 answers whether different application code can use unchanged native binaries. This milestone asks a separate question. Can a developer deliver another application to a guest that is already running, launch it, restart it, and find it again after reboot? The test needs a package that was absent from the boot image. A menu that selects between two precompiled programs would leave this question open.

## Supported system

Work with one development VM, one trusted developer and the Studio surface from 026. Studio runs a resident V8 supervisor and a local Blink document. The guest HTTP component supplies the same document to a host browser. The records component owns SQLite files on the writable recall filesystem. An application consists of a versioned manifest, executable service module, schema and view resources. This milestone launches one active application instance at a time in the supervisor. Restart means constructing a fresh instance and replacing its transient state. The native supervisor, storage owner and surface remain running.

The packages come from the developer's own source tree. The SDK manages their database selection and command dispatch. Running trusted modules in a shared V8 runtime is not a protection boundary between adversarial programs. The operating system continues to isolate the service host from the browser and storage components. Start the test with Tasks built into Studio. Build the second example after boot under workspace/studio/apps. Pick a domain with different records and commands so a counter increment cannot accidentally exercise the task service.

```text
developer shell on the host
     | package build, local Unix socket
     v
 QEMU second serial port
     | trusted developer messages
     v
 Studio supervisor ----- catalog ---- recall filesystem
     |           |
     |           +------ selected application database
     |
     +--- change generation ---> Blink and HTTP clients
```

## Separate management from application data

The HTTP role accepts a user's application method and argument. That role may also read the set of display names and request a switch between already installed applications if the shell exposes those controls. It must never accept JavaScript source, a path for the database, arbitrary SQL or a raw management envelope for installation. The SDK constructs storage requests from the selected package. Treat every incoming command as data even in a local lab.

A tempting approach is an HTTP upload route. It gives the browser-facing service authority to replace running code and introduces a second authentication problem. Prefer a host-local QEMU character device. The current startup script assigns the first serial interface to the console. Preserve it for evidence. Use the second serial interface for the development profile, attach it to a Unix socket in a private directory and route only the necessary native resource to the trusted component. Keep this interface out of the ordinary Notebook deployment.

On x86 the proposed implementation uses a Genode Io_port_connection for the second UART. The relevant files are repos/base/include/io_port_session/connection.h and client.h. Check the base-hw environment and the port reservation before relying on it. The developer runtime should expose framed messages to its supervisor, never general port operations to JavaScript. A timer on the owning entrypoint can drain available bytes. Do not wait synchronously for a host response on this entrypoint. That would stop both editing and event delivery.

## Package and catalog contract

The installer receives a complete package compiled with the same tool used for the initial application. Use JSON framing that distinguishes an incomplete record from a complete command. Account for escaped strings and for the Report envelope used to persist the package. A developer should be able to correlate the acknowledgment with the installed ID and version. Report successful persistence only after the catalog operation completes. The catalog contains a stable ID, a package version, the package itself and enough information to enumerate or restore applications.

| Action | Visible effect | Measurement |
|---|---|---|
| Install | Add a trusted package to the catalog | Compare the application list before and after |
| Launch | Select its database and create the service instance | Read a package-specific view and method |
| Restart | Discard process-local application state and construct it again | Observe a new instance and retained data |
| Switch | Render another installed package in the same surface | Verify rows belong to the selected application |
| Reboot | Reopen the persistent catalog | Launch the second application without resending code |

Use SQLite for catalog storage because the guest already has a persistent writer and a tested transaction path. A separate directory of package files would need its own atomic update and metadata recovery scheme. Keep catalog storage distinct from application files. Reserve the catalog name so no accepted application ID can select it. Validate identity before using it in a filename. The user cannot choose an arbitrary path through a task field.

## Sequence lifecycle operations with ordinary work

An in-flight command retains a reference to its handler and database. Replacing those objects before it finishes creates a stale response problem. Use the same serial work queue that the application already needs for its database connection. The queue orders a save, an installation acknowledgment and a subsequent launch. A watch waiting for a future change belongs outside that queue.

```text
install(package)
    validate the manifest and module shape
    prepare the catalog write using bound JSON data
    await a committed catalog entry
    refresh the list of installed applications

launch(id)
    load the chosen definition
    bind a database object to the validated id
    initialize the schema and construct a fresh service
    replace the active instance and advance its identity
    invalidate both views

restart()
    run the same launch operation on the active id
```

An editor that was showing an older instance must not invoke a method on a newly selected application by accident. Include the active identity with an action. Check it again when the command reaches the front of the queue. The UI should discover the selected title, the installed choices and the new instance from a snapshot. React component keys should include the incarnation so local input state does not cross applications.

## Implementation map

Read paths from the Genode checkout. The ticket scripts live in the separate research repository and are also exported under ttmp in Sculpt Lab.

- services/include/agent.h under repos/gems/experiments is where host events reenter the standalone isolate. Add the development channel there or in a focused native helper.
- services/include/channel.h defines the existing message size and reply ownership. Keep management work bounded by the same transport.
- services/src/app/records/store.cc owns requests and the filesystem-facing database code. Check how the GENERIC package path from 026 selects a file.
- workspace/studio should contain the compiler, shared supervisor, shell and independent application folders. Add catalog operations in the supervisor.
- repos/gems/sculpt/deploy and js_services/build define session routes and package requirements. Compare the IO port route to repos/gems/sculpt/option/system_clock.
- GENODE-010/scripts/03-boot.sh supplies the QEMU machine and monitor. Use an independent development monitor and overlay so the Notebook guest stays reachable.

## Qualification

Start with an empty overlay and preserve the boot log. Record the original package list. Deliver the new bundle after the first frame and check that installation did not require reboot. Launch, write data, restart and verify retained rows. Return to Tasks and check that its earlier data is intact. Test a stale command against the replacement. Stop the development VM, boot the same overlay and launch the installed application without a second upload. Compare Linux host browser output, a QEMU frame and guest records. Never run this test against the user's live Notebook overlay.

## Later

- Per-application OS processes and concurrent independent surfaces require a dynamic Genode child manager. Here the lifetime under test is the application instance inside a fixed component graph.
- Remote distribution, account management and running untrusted packages require separate trust and signing policies.
