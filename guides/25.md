---
Title: Tracing a save from HTTP to SQLite and back
Ticket: GENODE-025
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Tracing a save from HTTP to SQLite and back"
LastUpdated: 2026-12-18T18:34:58.60332374-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-025 — Tracing a save from HTTP to SQLite and back

A saved document in the browser tells you that the path worked. It does not identify how long a storage operation took or whether a client is sending repeated refresh requests. This milestone makes the active components visible during the operation. Reuse the Atlas component graph for resource accounting and add application events where native code knows the command, result and request boundaries.

An event is a small observation at a particular point in execution. A counter summarizes many observations. A trace identifier relates observations of the same operation. An inspector must distinguish all three. An elapsed duration belongs to a single clock domain. Do not infer a cross-component duration by subtracting unrelated clocks.

## Supported experiment

One developer, the three service components and the local and remote editors of 024. Present recent operation names, outcomes, request correlation, counts and measured durations where available. Show RAM and capability usage from Sculpt as separate sampled values. All observations must remain bounded and must omit note contents, search terms and raw HTTP messages.

```text
http accept -> V8 application -> records -> result
   |               |                |
   |           correlation id       |
   +---------------+----------------+
                   |
         bounded observations
                   |
         live inspection panel

Sculpt runtime state -> Atlas Components -> PD usage
```

## Source orientation

Paths below are relative to the Genode checkout. The services directory is the implementation target. The other entries are starting points for reading the existing system.

- `repos/gems/src/app/sculpt_manager/main.cc` — _report_components exports a filtered graph with used memory and caps.
- `repos/gems/experiments/desktop_shell/src/app/desktop_shell/main.cc` — Inspect the conversion of component data to a local Blink callback.
- `repos/gems/experiments/desktop_shell/ui/components.tsx` — Use the existing inspector's search, muted palette and units as the visual reference.
- `repos/gems/experiments/services/` — Insert observations around the native session, handler and SQL completion. Read the response code before releasing its buffer.
- `repos/os/include/timer_session/connection.h` — Verify the elapsed-time API on the target build before relying on its resolution.

## Interface and control flow

Generate request identities in trusted service code. An incoming JSON object must not be able to name a different provider or inject an event. Export a fixed record containing a sequence number, operation from a closed set, stage, outcome, duration with units and counters. Allow a zero duration when both observations fall within one timer tick. Store the most recent complete records up to a measured display and byte budget.

Use a read-only snapshot operation for bounded counters and recent events. Keep inspector refreshes out of the business operation history or label them explicitly. Use the existing GUI to show deployment identity and PD counters. Give the reader visible units and a clear indication of which readings are sampled. An empty trace immediately after boot should be distinguishable from a failed query.

```text
on application operation:
    assign a trusted correlation number
    sample the component's own clock
    invoke the downstream service
    append only allowlisted measurements to the bounded history
    update accepted, rejected and failed counts
on inspect:
    copy the current measurements
    render newest entries with a stable identity
    schedule a new poll after this one completes
```

## Design decisions

### Application events and existing Atlas graph

Serial scraping alone loses semantic context. A second component graph would repeat working code.

### Bounded snapshots

A durable event database would write to the same storage being measured. Keep this inspector ephemeral and measure the effect of refresh traffic.

### Local durations

A global timeline requires explicit clock calibration. Measure complete operations on a single clock and preserve causal order using identifiers.

### Text-free metrics

Logging request bodies would retain notes and multiply memory use. A closed operation vocabulary is enough to explain the demo.

## Implementation and qualification

1. Measure a successful create and save, a stale edit and a search. Confirm operation counts, ordering and units. Check that inspection itself does not flood the history.
2. Use a unique synthetic string and verify it is absent from the inspection response and event log. Exercise history wrap and a service restart.
3. Compare idle and active refresh traffic. Capture the live dashboard and the Atlas resource view. State any missing stages or counters explicitly.

Run from the prepared x86-64 Genode development checkout. Use base-hw, QEMU/KVM, two vCPUs and 8 GiB of RAM to match the Notes control. Run long commands in tmux. Preserve generated text only in the disposable test image. Keep the component log and test scripts in this ticket. Compare the observed event order with the diagram before claiming the milestone.

## Later

- Long-term trace export and calibrated kernel-to-browser spans belong with the GENODE-017 instrumentation work.
