---
Title: Intern guide to JavaScript system APIs and typed messaging
Ticket: GENODE-040
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/agent.h
      Note: Native timer and HTTP operations
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/apps/web/service.ts
      Note: Network projection
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/policy.js
      Note: Manifest and invocation type validation
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/worker.js
      Note: Ordered callbacks and worker control channel
ExternalSources: []
Summary: A Genode timer, a typed pull stream and an HTTP reader in two Fleet workers
LastUpdated: 2026-12-18T21:34:17.988092741-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to JavaScript system APIs and typed messaging

## Start with a question about the guest

Can a JavaScript process in our guest generate observations on a schedule and let another process read those observations over the network? The question sounds like one feature. In this system the answer depends on who owns the clock, where the observation is stored, how the reader obtains permission to make a call, and which component owns the network interface.

The exercise in GENODE-040 starts a worker named Pulse. A Genode timer wakes its V8 runtime. An event handler records a timestamp and a sequence number. A different worker, Web, can read observations from Pulse through a typed method. A developer can inspect the result from the host with an HTTP request. Pulse needs neither a window nor a network route. Web can continue serving the aggregate workload from GENODE-035.

This is a design and implementation guide for a new contributor. The baseline is Genode checkout `cf19161`. Read the implementation diary and the second design document for the actual build and measurements after qualification. The code examples below describe the intended behavior of this exercise.

## The machine you are programming

Our guest is a Sculpt desktop on Genode. Genode init constructs components and decides which service requests to route between them. A session provides a component with authority to use a specific service. For example, the Timer session lets a component ask for a wakeup and read elapsed time. The NIC session gives a component access to the guest network. In this experiment the host runs QEMU/KVM and forwards one loopback TCP port to the Web component.

Inside the desktop, Fleet is the package manager and application broker. A Fleet package contains a manifest and JavaScript code. The manager builds a nested init configuration, including an instance of `js_service` for each package. This executable embeds standalone V8. An optional Blink process renders the package's view. A headless package requires only the service worker. Pulse is a headless package.

The service has no browser event loop. Node's standard library is absent as well. The native agent enters V8 for explicit events and processes pending promise continuations before returning. A standalone service that wants to run after one second needs a native wakeup. Returning a promise alone does not schedule one.

```text
Host curl
   | HTTP GET /samples, loopback port 8082
   v
QEMU network -> Sculpt network -> Web worker
                                    | Report control
                                    v
                              Fleet manager
                               |            ^
                job via inbox  |            | result + next receive
                               v            |
                                Pulse worker
                                  |      ^
                           alarm  |      | signal
                                  v      |
                                 Genode Timer
```

The important property is the absence of a direct path from the network to the Pulse method dispatcher. Web makes a specific call under an import that the manager checks. An HTTP caller cannot select an arbitrary target from a URL. The private operator socket used to install code remains separate.

## Find the existing implementation

Start in the Genode source root. In this table E stands for `repos/gems/experiments` and S stands for `E/workspace/studio`. Trace the listed functions in order before editing them.

| File | What to inspect |
| --- | --- |
| `E/services/include/agent.h` | Agent::send exposes elapsed microseconds and one-shot alarm requests. Agent::wake enters JavaScript. Agent::event performs a microtask checkpoint. |
| `E/services/js/runtime.js` | The event dispatcher handles start, alarm, inbox, control, read and HTTP messages. |
| `S/fleet/worker.js` | prepare creates the API object. work serializes the isolate's jobs. control and wait use distinct Report sessions. |
| `S/fleet/manager.js` | invoke checks grants and types, dispatch assigns the token, receive completes the pending request. |
| `S/fleet/policy.js` | check validates manifests and graph constructs routes. Locate the scalar type check and the single NIC admission rule. |
| `S/api.ts` | The TypeScript contracts used by package authors. |
| `E/services/include/channel.h` | A Report data buffer holds 65,536 bytes and a session accepts one outstanding operation. |
| `E/services/include/http.h` | Listener setup, request parsing, authority validation and response framing. |
| `S/apps/notebook/service.ts` | The current background turn that sends a pending revision to Indexer. |
| `S/apps/web/service.ts` | Existing read-only GET / projection over Tasks and Notebook. |
| `S/build.mjs`, `S/fleet/stage.py` | Host-side package compilation and embedding the worker program in the guest image. |

The original exercise already had a timer consumer. Notebook stores a document before sending a revision to the indexer. A successful background delivery schedules another short turn. An unavailable provider causes a retry after one second. The new JavaScript timer API and this existing background routine share the native alarm. If each calls the native operation independently, the later call can replace an earlier wakeup.

## Domain and API contract

The exercise supports trusted local application code, one isolate per Fleet worker and ordinary sequential asynchronous handlers. The observable clock is elapsed time within the worker's timer session. Never subtract a Pulse timestamp from a timestamp emitted by a different worker unless their origins have been established. The typed IPC domain consists of the existing scalar types and flat records with required scalar fields. The stream is a finite pull traversal of a provider's currently available ordered rows. The network API serves explicitly declared read-only GET routes in the package that has the network grant.

The SDK will expose the following operations. Look up the final spellings in `S/api.ts`, which is shared with the application packages.

| Operation | Purpose |
| --- | --- |
| `now()` | Read elapsed microseconds in this worker. |
| `after(ms, callback)` | Schedule a local callback after a delay in milliseconds. The return value cancels the callback. |
| `on(name, listener)` | Register a local event listener and return an unsubscribe operation. |
| `emit(name, value)` | Deliver a value to registered listeners in this release of the service. |
| `worker(id).call(method, value)` | Make a brokered request to another installed worker. |
| `worker(id).stream(method, after)` | Iterate records by asking for one subsequent row on demand. |
| `get(path, handler)` | Register an exact HTTP GET route in a network-enabled worker. |

A worker handle identifies an existing Genode child. Starting or replacing a child remains an administrative operation. A package may name another worker, but the manager still checks the declared import each time. This keeps the method grant and the component route aligned when a package changes.

### One native wakeup and several logical deadlines

Write deadlines in the same units as the native elapsed timer. A callback with a delay of one second becomes due at the current elapsed value plus 1,000,000 microseconds. The alarm argument in Agent::send is a V8 unsigned 32-bit integer. Longer waits can be split into successive representable requests. An already-due callback needs the smallest positive delay accepted by the existing alarm path. Keep the absolute deadline so that an early or stale signal can be checked against the actual clock.

```text
when a callback is scheduled
    remember its absolute deadline and owning service release
    arm the native alarm for the earliest outstanding deadline

when a signal arrives
    append a turn to the existing work promise
    read elapsed time again
    remove and execute due callbacks belonging to the active release
    select the next wakeup
```

A second native timer connection for every callback would require more sessions and lifetime management. Sharing the existing connection is simpler for this workload. A short list of outstanding deadlines is sufficient for the existing background turn and the periodic observation. There is no evidence yet that a priority queue would improve this use.

Treat candidate preparation and activation as different events. A new release can register callbacks before the manager commits it. A timer belonging to that candidate must become eligible only once the release is active. Retiring the old release must prevent its timer callbacks and listeners from producing new observations. A canceled alarm may already have signaled, so recheck membership when handling the signal.

### Event delivery and sampling

The Pulse producer registers a local listener for its sample event. The timer callback emits one timestamp, and the listener assigns a strictly increasing sequence number and stores the row. Reschedule after the handler. This yields a fixed delay between scheduling opportunities. A busy worker may observe a longer interval.

```text
initialize sequence to zero
register listener for sample
    increment sequence
    append {seq, us} to retained history
    discard observations beyond the retention window

on timer callback
    emit sample using the current microsecond timestamp
    schedule the next callback
```

Use the previous Monitor cadence of one observation per second. Retaining the most recent minute at that cadence requires sixty records. The consumer can ask for the first available row after its cursor. If the oldest retained row has a larger sequence than expected, the consumer can see a gap. There is no durable history and no implied continuity across a restart. Reporting that gap is preferable to inventing missing observations.

### Record contracts at the manager

Previously a service such as Web requested a string and parsed it as JSON. A method returning the wrong field names still satisfied the broker's declared string type. For Pulse the proposed signature is a record at both boundaries.

```json
{
  "next": {
    "args": {"after": "number"},
    "result": {"seq": "number", "us": "number", "done": "boolean"}
  }
}
```

Check the declaration at install time. The field names follow the existing manifest identifier convention. The field types are the existing scalar type names. At invocation compare the supplied record's own keys with the declared keys, including the count, then check each value. A missing field, an extra field and a field of the wrong type are distinct useful test cases. Do not accept inherited properties as message fields. Validate the returned record through the same routine. The manager already has the two checks around dispatch, so extend the existing policy predicate.

A recursive schema language could also represent the example. The example has no nested values or optional fields. Flat records allow the broker to check the shape completely without adding a new schema compiler. Validate application semantics such as cursor integrality at the consuming method.

### Pull streams and network requests

Each control session can carry one request at a time. An async generator is a natural consumer of this interface because its next request is issued only when the caller resumes iteration. A minimal host probe executed three pulls and broke from the loop. The counter remained at three. This result verifies the JavaScript control flow on the host. The guest still needs a test of its own.

```text
cursor = input cursor
repeat
    row = await provider.next({after: cursor})
    if row.done then finish
    require row.seq to advance the cursor
    cursor = row.seq
    yield row to the caller
```

The stop condition prevents a provider that repeatedly returns the same cursor from creating an unproductive loop. A bounded consumer can stop without scheduling another receive. There is no queue of unconsumed transport messages. Compare that to a push subscription, which would need an explicit policy for a slow receiver.

Web registers GET /samples. Each request takes a short sequence of observations from Pulse. Three consecutive records permit two adjacent interval calculations. The intervals show whether a delayed first call was followed by another delayed call. They do not establish a tail latency distribution. The handler returns a bounded JSON result. Existing GET / still returns the task and document summaries. Keep method routing inside the worker's serialized work path so that two application operations cannot simultaneously use the control connection.

## Build, test and interpret

Run the host checks in the prepared Genode source checkout. Set the shell variable TICKET to the absolute path of this ticket. The numbered scripts in the ticket record the final commands, test fixtures and evidence.

1. Compile each package from the workspace with `node studio/build.mjs studio/apps/pulse OUTPUT` and its Web equivalent. Check the TypeScript contracts with `pnpm run check`.
2. Exercise manifest validation and actual service code against a controlled host clock. Check cancellation, delivery ordering, early iteration termination, grant rejection and malformed record results.
3. Stage the runtime through `S/fleet/stage.py`. Changes to a worker program embedded in ROM require a new image. An application package can subsequently be installed through the private operator socket.
4. Boot the prepared guest. Launch Pulse before the Web worker in a fresh catalog. Install the new Web manifest through the package lifecycle controls. A live compatible reload cannot silently add a new import.
5. Inspect the provider, invoke it directly, read GET / and GET /samples, reject an invalid cursor record and compare the provider counters.

```sh
studio=repos/gems/experiments/workspace/studio/studio
"$studio" --socket ../GUEST.operator inspect pulse
"$studio" --socket ../GUEST.operator call pulse next '{"after":0}'
curl http://127.0.0.1:8082/samples
```

The guest evidence should include the received sequence numbers, elapsed times, worker identity, accepted grant and failed argument test. Subtract adjacent timestamps from the same worker and show the differences in microseconds. A browser screenshot or a terminal transcript alone cannot prove process isolation. Pair the response with the nested init child report and the installed manifest.

### Later

- Arbitrary outbound connections require a separate network authority model and client policy.
- Durable stream replay requires storage and sequence identity across worker restarts.
- Recursive record schemas need a real application using nested values.
- CPU attribution of a timer delay requires scheduler measurements beyond elapsed timestamps.
