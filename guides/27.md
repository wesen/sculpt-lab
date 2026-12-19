---
Title: Delivering revision changes to Blink and HTTP subscribers
Ticket: GENODE-027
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
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/channel.h
      Note: Native service boundary
ExternalSources: []
Summary: Delivering revision changes to Blink and HTTP subscribers
LastUpdated: 2026-12-18T19:20:46.431851553-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-027 — Delivering revision changes to Blink and HTTP subscribers

A view needs to learn when another writer changes a task. The previous Notebook implementation asked the database about the current search once per second in every open editor. GENODE-025 measured six background commands during three seconds with two idle editors. A better contract for this workload is to deliver a change notification after a successful command and let a view request the latest state.

## Understand the two paths

Read the deployed graph in repos/gems/sculpt/deploy/notebook. Both clients reach the V8 application, but only one client can receive native signals. The local renderer belongs to a Genode component. Chrome on the host sees HTTP. A JavaScript Promise does not arrange transport between these environments. Each host must turn an external event into a callback in the correct context.

```text
mutation   client -> application -> records -> commit
                                    |
                            application resumes
                                    |
                     increment change generation
                          /                \
         local Report response       gateway Report response
                    |                          |
             blink_state                event stream
                    |                          |
             request state              request state
```

The component boundary matters for liveness. A Report connection in services/include/channel.h sets pending before submitting. A second send on that same connection fails until Client::receive obtains the first response. A subscription that occupies the only request slot prevents the client from submitting the change that would complete the subscription.

## Supported inputs and semantic model

The participants are the Studio supervisor from GENODE-026, one packaged Blink window, one guest HTTP service and the two host browser tabs used by the test. Their shared value is the current application state. A notification conveys an invalidation, meaning the current view may be out of date. A client can recover by reading the latest state. There is no need to deliver every intermediate representation of a task.

Use a monotonic generation for the running supervisor. An accepted mutation changes it after the storage operation succeeds. A read leaves it unchanged. Distinguish the data generation from the version of the package and the identity of a particular view. A later package switch must invalidate the view even if both packages happen to have the same number of records. On reconnect read state again. A process restart begins a new observation period.

| Operation | Producer | Consumer |
|---|---|---|
| read snapshot | Application | Either UI through its ordinary session |
| watch after generation | Client host | Application retains one continuation for that session |
| notify committed generation | Application | Waiting native clients |
| GET /events | HTTP service | Browser EventSource |
| onstate notification | Blink host | Local React store |

A separate native session is the smallest useful addition. A new event server would repeat the request token, shared buffer and signal machinery. Reusing the ordinary session for a held watch is simpler in code but deadlocks editing. Keep the same authorized application destination with a separate outstanding request for the watch.

## Avoid a lost change

Consider a client reading revision 10. A writer commits 11 while the client is installing its watch. Publishing only to currently connected observers would lose this update. Include the last known generation in the subscription so that the provider compares it to the current value before deciding to suspend. Keep comparison and registration on the same entrypoint turn.

```text
watch(session, seen)
    if seen differs from current generation
        reply immediately with the current generation
    else
        mark this live session as waiting

commit completed
    advance generation
    finish each waiting session once

client receives generation
    arm the next watch for that value
    mark the visible state stale
    if no read is running, start a read
    otherwise remember to refresh after completion
```

Tie the pending watch to a live Channel::Session or an equally bounded owner. A disconnected client must not leave an ever-growing JavaScript collection. The existing Root walks live Link objects when completing work. Closing a session removes the link. The watch should share this lifetime rule. An application must remain able to answer ordinary commands while a subscription waits.

## Adapt the network edge

In services/include/http.h follow Peer::parse and Http::poll. Current responses are finite and close the socket after the last send. An event stream must keep a connection open after sending a complete event. Reserve enough ordinary readers for simultaneous fetches and the speculative connection observed in GENODE-023. Make stream admission explicit so streams cannot consume every request slot.

The browser can use EventSource and listen for small messages on the same origin as the editor. One server subscription can notify several browser streams. Keep incomplete output for a partial write, replace obsolete unsent generation messages with the newest one where possible, and remove disconnected readers. Never queue whole application snapshots on an inactive socket. The editor should refresh on initial connection or reconnection. This closes the interval between a page's first read and creation of the network subscription.

A WebSocket provides bidirectional frames but duplicates the existing POST command interface. Server-sent events provide the single server-to-browser direction needed here. The guest still has to check socket readiness and deliver bytes. Removing periodic database work does not remove the transport timer.

## Files to read and edit

Use the checkout root and the following paths under repos/gems/experiments. Trace one event end to end before changing the UI.

- services/include/channel.h contains session allocation, copying, signals and removal from the live list.
- services/include/agent.h binds the native callback for a V8 service and controls when JavaScript executes.
- services/include/http.h owns parser state, accept, recv and partial sends. The event stream belongs at this boundary.
- blink/src/app/blink_window/main.cc owns the native client, GUI paint and the earlier one-second tick.
- workspace/studio contains the supervisor and shared renderer from 026. In the view separate a command response from an invalidation. In the supervisor publish only after an accepted operation.

## Test the subscription contract

First record a baseline with ordinary refresh enabled. Use the same three-second window as GENODE-025 and distinguish test probes from workload operations. Compare two idle views with one active writer. Capture an actual mutation from the host, the corresponding native state change and a mutation sent in the opposite direction. Inspect the count of application reads after activity settles.

Exercise a second connection established after the first write, a closed browser, and a burst where more than one commit occurs before the UI can process the result. Compare the final list across clients and check that a rejected input does not publish success. Time the host round trip on one clock. Do not subtract guest microseconds from a browser timestamp.

## Later

- A durable event history is necessary for auditing every change. The editor needs only the latest state.
- A readiness-driven lwIP loop can be measured separately from the database traffic reduction.
