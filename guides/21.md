---
Title: Native request and reply sessions for V8 applications
Ticket: GENODE-021
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Native request and reply sessions for V8 applications"
LastUpdated: 2026-12-18T18:34:44.833517878-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-021 — Native request and reply sessions for V8 applications

A save leaves a JavaScript isolate and must come back to the Promise that initiated it. A second caller may be waiting for the same provider. We need to retain the operating system's knowledge of which session owns each response while keeping JavaScript execution on the entrypoint that created the isolate. This is the common transport for the storage service in 022 and the application endpoint used by 023.

Start in the original Notes demonstration. In `js_services/src/app/js_service/main.cc` the engine evaluates a script and retains a callable receiver. A Report publisher sends bytes to report_rom. A ROM subscriber then receives the latest value. This property is useful for current state. Two requests written before a reader wakes can overwrite each other. For requests that need individual responses we can use the other half of the existing Report interface.

## Supported experiment

Packaged scripts in independent V8 isolates exchange one bounded UTF-8 JSON value in each direction. A client may have one operation in flight on each native session. Separate clients can submit concurrently. A provider may serialize its work on its entrypoint. The test deploys two independent clients. The application and database constitute the next two real users.

```text
JS A  -> call(value) -> Report session A --+
                                           |  native root
JS B  -> call(value) -> Report session B --+-> copy -> dispatch
                         ^                        |
                         +---- response signal ---+
              read length -> copy -> resolve -> microtasks
```

## Source orientation

Paths below are relative to the Genode checkout. The services directory is the implementation target. The other entries are starting points for reading the existing system.

- `repos/os/include/report_session/report_session.h` — Read dataspace(), submit(length), response_sigh(cap) and obtain_response(). The two directions reuse one dataspace.
- `repos/os/include/report_session/connection.h` — The constructor takes the environment, label and buffer size. It donates the session budget.
- `repos/os/include/report_rom/report_service.h` — Follow the root's quota checks. Its response functions are empty. Supply an application server implementing those operations.
- `repos/gems/experiments/js_services/src/app/js_service/main.cc` — Follow Engine::run and Engine::invoke for isolate, context, exception and handle scopes.
- `repos/gems/experiments/services/` — Implement the provider, client, JavaScript runtime and test workloads here. Preserve the original Notes deployment.

## Interface and control flow

Expose one routed client to a trusted script. The application calls `await call(value)`. The runtime serializes it and hands it to a native submit callback. A local pending record holds the resolver and rejector. The native layer installs its completion signal before submitting. The server accepts a session identifier from its own registry, never from the JSON. A JavaScript provider receives a value, awaits its downstream call and completes the original request using a host-owned token.

Use one mapped region per session with two phases. During submission the server copies the request into private memory. The caller can modify a shared mapping after the RPC, so validate the private copy. While a request is active the caller cannot submit again through that binding. When processing finishes the server copies the response, records its length and signals the corresponding client. A signal is a wakeup. The response length is the state to inspect.

```text
client.call(record):
    encode and check size against mapped capacity
    reserve the outstanding slot
    copy and submit
    return a Promise

provider.submit(n):
    check n against donated buffer
    retain a private copy and a session-local completion identity
    schedule work on the provider entrypoint

client.signal():
    n = obtain_response()
    copy n bytes before releasing the slot
    enter the original V8 context
    resolve or reject, then run pending microtasks
```

## Design decisions

### Report with responses

A second ROM is simpler for snapshots. Report already has directed notifications, which preserve reply ownership without a new session type.

### One shared region

Separate request and response dataspaces allow pipelining. One outstanding operation makes reusing the existing mapping sufficient.

### Bounded messages

Use a 64 KiB ceiling for the initial native path. This covers a page of sixteen legacy 4 KiB records. Limit the serialized page including its envelope and bound each endpoint's allocations.

### Single V8 entrypoint

A worker thread touching V8 would require synchronization and isolate ownership transfer. Signals already run on the owning thread.

## Implementation and qualification

1. Start two standalone clients with distinct payloads. Verify each observes its own response and a subsequent operation works.
2. Send a request larger than the original 4 KiB envelope. Exercise an oversized attempt and a second outstanding call. Check that a later valid request still completes.
3. Verify notification ordering and inspect the stage where a promise resumes. Remove a client with work outstanding and ensure no saved raw session pointer is dereferenced.

Run from the prepared x86-64 Genode development checkout. Use base-hw, QEMU/KVM, two vCPUs and 8 GiB of RAM to match the Notes control. Run long commands in tmux. Preserve generated text only in the disposable test image. Keep the component log and test scripts in this ticket. Compare the observed event order with the diagram before claiming the milestone.

## Later

- Pipelining, cancellation across process death and general transferable objects need a separate lifetime protocol.
