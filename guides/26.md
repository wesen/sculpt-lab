---
Title: Building a graphical Genode application without changing native code
Ticket: GENODE-026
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
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/database.h
      Note: Native service boundary
ExternalSources: []
Summary: Building a graphical Genode application without changing native code
LastUpdated: 2026-12-18T19:20:37.091717924-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-026 — Building a graphical Genode application without changing native code

A new task board should require an application package and no changes to a kernel, window manager or native library. The existing Notebook experiment already has a browser UI, an independent application process and SQLite. The difficulty is that its native storage implementation contains the Notes schema and its installer knows the name of the Notes package. This chapter shows where to make the separation permanent.

## Read the existing execution path

Start in the Genode checkout at repos/gems/experiments. A component is a program running with sessions granted by its parent. A session is a connection to a service. A ROM session supplies named read-only data, such as a JavaScript program. A Report session in this experiment provides a shared buffer, an RPC for submitting its byte count and a signal when the reply is available. The server copies request bytes before dispatching JavaScript. A client can therefore reuse the memory for a response without invalidating the server's copy.

The native window runs Blink with an embedded V8 context. The service process runs standalone V8 with no DOM. The HTTP component is another V8 host with a Nic session. Both UI clients use the same application instance. The following graph shows the allocation of authority. The host browser lives outside the guest.

```text
   Chrome ---- HTTP ---- gateway V8
                            |
 Atlas --- Blink -------- service V8
                            |
                        Report call
                            |
                       records + SQLite
                            |
                         recall_fs
```

- Read js_services/src/app/js_service/main.cc at Engine::run, Engine::invoke and the svc_ branch. Look for the context that owns a callback.
- In services/include/agent.h follow Agent::send from the host function to the call and reply branches.
- In services/include/channel.h read Client::send, Session::submit, Session::dispatch and Root::finish in that order. Notice how the session token identifies a particular request.
- Compare services/include/database.h with workspace/notebook/main.tsx. The former contains the SQL schema and the latter knows the document contract.
- Open ../sculpt/deploy/notebook. Check the child named application, its report call route, and the absence of a filesystem connection on either UI.

## Supported experiment and package boundary

Target the x86-64 base-hw desktop with two vCPUs, eight GiB RAM and the staged Atlas, standalone V8, Blink and SQLite builds. A developer supplies trusted local TypeScript, a React view, HTML and style assets, an idempotent schema and a JSON manifest. Use the workspace's pnpm dependencies and esbuild. JSON keeps the parser in the current runtime. YAML would need another parser and provides no additional capability for this experiment.

A package has a stable identifier used for storage, a display title and a version. The process graph grants a private database interface and one graphical surface. The HTTP gateway has the application's command interface. The manifest describes requirements within that graph. Do not let a manifest request arbitrary parent services. A second application installed later can reuse the surface and service program. This is a single active application per Studio instance, with separate native service, view, gateway and storage components.

```json
{"id":"tasks","title":"Tasks","version":1,"database":"private"}
```

The package compiler belongs under workspace/studio. It should bundle service.ts and view.tsx separately, read schema.sql, include the HTML and CSS, and generate a package record. Keep React, Redux Toolkit and the transport in the shared document. Embedding the entire existing Notebook page in every response is impossible with the current 65,536-byte Report buffer. Its measured size with instrumentation was 331,925 bytes. Small application modules fit when the common libraries stay in the ROM. Check serialized UTF-8 lengths including the enclosing command and database record. A host esbuild probe returning seven from a compiled TypeScript default export confirmed the basic build path.

## Define what an author writes

Expose a service factory that receives narrowly scoped database operations. Its command methods accept JSON arguments and return JSON results or Promises. The view renders current state and invokes named methods. The application runtime owns command ordering. It must select methods from the service's own declared operations, excluding inherited properties. Network data must never supply a statement, package source, database path or administrative capability.

| Interface | Owner | Meaning |
|---|---|---|
| service factory | package | Construct command handlers for this application |
| database query | SDK | Run package SQL with one JSON argument bound at parameter 1 |
| snapshot | service | Read the visible tasks after a commit |
| dispatch | UI | Submit a named action with ordinary data |
| GET / | gateway | Deliver the common HTML document |
| POST /api | gateway | Forward a view request to the application |

The database owner should open a separate file for each validated package identifier under its own writable directory. Keep the old Notebook path available as its own profile. A shared table with an application ID column would force every query to implement isolation correctly. Separate files permit independent schemas. Treat the package as trusted code, bind user values with sqlite3_bind_text and never construct SQL by appending a task title. Use a statement that returns a JSON value from a single row. For a list, construct the JSON array in SQLite. Constrain writes and result sizes at the service boundary.

```text
on launch(package)
    bind database to package.id
    initialize schema
    construct the handlers with that database

on request(method, argument)
    enqueue after prior work on this database connection
    resolve the declared handler
    await handler(argument)
    return the resulting state to the originating session
```

The workspace store must update through the same reducer for a native callback and a browser fetch. RTK Query can own the command mutation. Blink paints immediately after native dispatch, so ensure completed state changes reach React before painting. Do not put transport state in the application's persisted rows.

## Implementation order and review exercise

1. Add a package compiler and compile a task list. Check the manifest, generated code, serialized size and malformed input using the existing workspace toolchain.
2. Extend the records host with the generic database path. Keep SQL privileges in this component. Review table creation, parameter binding, journal settings and statement finalization.
3. Build the Studio runtime once using the existing js_services packaging, the Blink surface and the Atlas deployment. Keep the Studio desktop identity stable across applications. Replace the package bytes and compare native hashes.
4. In Chrome create a task containing punctuation. Observe it locally, change it using guest input and verify the result from the host. Restart with the same writable overlay and inspect the recovered list. Record kernel, binary provenance, package size and screenshots.

A new app passes when the application files alone determine the domain model and visible behavior. A package-only rebuild should never invoke the cross compiler. The initial runtime changes belong to the platform and are measured separately.

## Later

- Independent simultaneous windows require a registry of distinct surfaces and a placement policy. The first deployment uses one Studio surface.
- Untrusted third-party packages require a separate isolation and distribution design. This lab runs the developer's own source.
