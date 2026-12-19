---
Title: Building seven cooperating applications on Genode with Fleet and Atlas
Ticket: GENODE-035
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/database.h
      Note: SQLite storage authority
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/client.tsx
      Note: React client and serialized view actions
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/manager.js
      Note: Broker and live releases
ExternalSources: []
Summary: Seven cooperating JavaScript applications on Fleet and Atlas
LastUpdated: 2026-12-18T20:46:59.302733578-05:00
WhatFor: ""
WhenToUse: ""
---

# Building seven cooperating applications on Genode with Fleet and Atlas

## 1. Start with a document

Open Notebook. Write “Violet station” in the body of a note and leave the editor alone. When the save completes, inspect the database files in Files. Search for “violet” from Notebook. Open Monitor and look for the indexer process and the calls it has completed. Ask the web service for a summary of the desktop. Finally, change Tasks from the developer console and check that the note is still open.

That exercise is the integration test for this ticket. Each step has an observable result. Each result depends on a different component. For example, a successful save proves very little about full-text search. Search uses a second copy of the text, maintained by a different process. The two copies can disagree for a short time. A useful design tells the writer when the original is durable and when search has caught up.

This guide describes the implementation plan against Genode checkout `fe8cbb5`. GENODE-030 demonstrated three independent workers and two windows. We will reuse that system and its source-built V8 and Blink artifacts. The version-specific run records and any changes to the starting budgets belong in this ticket's diary and sources directory. Treat the examples in this guide as the intended contracts until the guest run confirms them.

### What you need to know first

A Genode component is a running program with a parent. The parent decides which services that component can open. A service connection is called a session. Holding a capability to the session permits the component to make the corresponding operations. A route is an instruction to the parent about where to forward a particular request for a session. The route can depend on a label that the parent extends with the identity of the requesting child.

Sculpt constructs the outer desktop. In this experiment it runs on the x86-64 base-hw kernel under QEMU/KVM. Atlas is the desktop shell. Its native code manages window handles, while a Blink document and React implement shell behavior. Fleet is the application manager built in the preceding ticket. It publishes configuration to a second instance of Genode init. That instance is the parent of the programs you will observe in Monitor.

A JavaScript application package contains compiled service code and a manifest. A package that requests a window also supplies a view, style sheet and header fragment. Fleet starts a standalone V8 worker for each package. For a graphical application it also starts a separate Blink process that runs the view. A JavaScript object in the worker has no identity in the browser. The browser receives a serialized snapshot and submits an action when the user edits something.

```text
Linux host
  studio CLI ------ private serial socket -----+
  curl ------------ loopback TCP forwarding --|-------+
                                               |       |
Sculpt guest                                   v       |
  records <----- Report calls ------------ manager     |
    |                                    |    ^       |
    v                         config ROM |    | state |
  recall_fs                              v    |       |
                                       Fleet init     |
                         +----------------------------+
                         |                            |
             workers with views                 headless workers
             notebook    tasks                  web <--- TCP
             files       monitor                indexer
             console
                 | Report sessions
             five Blink clients
                 | Gui sessions
                 v
               Atlas
```

Read the drawing as a map of responsibilities. Init creates the children. A worker sends broker requests to the manager over its control connection. It does not execute requests by calling init. The records service owns the filesystem mount and SQLite connections. The web service is the only application worker in this set that receives a network session.

### Supported workload

The target is a single developer running the prepared Sculpt lab with trusted, locally built application packages. Documents contain text, have stable numeric IDs and carry a revision. Search is a literal full-text phrase over titles and bodies. Tasks has its own list of short titles and completion flags. Files enumerates the guest storage component's virtual filesystem and displays metadata. Monitor covers the children of Fleet and the JavaScript calls observed by the broker. The host receives selected read-only data over the existing loopback forward. Console activates code supplied through the private operator.

Start with the existing single user and the existing SQLite journal settings. An unrestricted host file picker would not answer a question about the guest filesystem. A second desktop-wide database would give each application unnecessary access to other applications' state. The design therefore keeps the existing per-owner databases and adds a narrow directory operation to their native owner.

## 2. Read the baseline in execution order

Paths in this guide are relative to the Genode source tree. For the following table, E means `repos/gems/experiments`, S means `E/workspace/studio`, and F means `S/fleet`. The ticket repository holds the scripts under `ttmp/2026/12/18/GENODE-035--a-working-javascript-desktop-on-sculpt`.

| File | What to locate |
| --- | --- |
| `repos/gems/sculpt/deploy/fleet` | Routing of the manager, records, terminal, state and network |
| `F/stage.py` | Staged packages, worker role ROMs, manager and nested init quotas |
| `F/policy.js` | Manifest validation, compatibility and generated child routes |
| `F/manager.js` | Catalog, installed packages, running epochs, dispatch and replies |
| `F/worker.js` | Worker bootstrap, service construction, view actions and snapshots |
| `S/api.ts`, `S/build.mjs` | TypeScript contracts and package compilation |
| `S/client.tsx` | Redux state, RTK Query actions, one in-flight request and change notifications |
| `S/studio`, `S/deploy.py` | Command parsing, esbuild invocation and operator transport |
| `E/services/js/runtime.js` | Event dispatch and reply serialization in each isolate |
| `E/services/include/agent.h` | V8 host functions, clock, operator and Report clients |
| `E/services/include/channel.h` | Shared dataspace, token, signal and response state machine |
| `E/services/include/database.h` | Caller binding, JSON SQL arguments and scalar return values |
| `E/services/src/app/records/store.cc` | Trusted native service receiving storage requests |
| `E/services/include/http.h` | Host checks, nonblocking connections and HTTP framing |
| `E/desktop_shell/ui/main.tsx` | Window registry, stacking, activation and placement |
| `E/blink/src/app/blink_window/main.cc` | Native browser bridge and presentation |

### Trace one call before changing anything

The old Tasks package already contains a working example. Its view calls `act('add', {title})`. The shared client submits the action with the application instance number. The worker checks the number, calls the action, obtains a fresh snapshot and returns it. The text field should clear only after a successful action.

In the service, `query(sql, values)` submits an SDK operation. SQLite binds the JSON representation of values to `?1`. SQL uses `json_extract(?1,'$.title')` to obtain the title. The native database code expects a single result that is valid JSON. Use `json_object`, `json_group_array`, a numeric scalar or a suitably quoted string. A query that selects several rows directly violates this interface. Read the handling of the second `sqlite3_step` in `Database::scalar` before debugging a missing list.

The session label at records is `fleet -> tasks -> call`. The database owner is derived from this label. The path is `/data/app-tasks.db`. The manager's own session uses the protected catalog owner. A package cannot request the manager's database by placing a different application name in its JSON. The parent and the native endpoint both participate in this rule.

### Understand the two communication paths

```text
view action     Blink -> local worker -> records
                         |                |
                         +-- snapshot <---+

broker call     worker -> manager -> provider inbox
                            ^              |
                            | reply, token |
                            +--------------+
```

Each Report session uses a shared buffer and supports one pending operation. The worker has a long-lived receive request for the next job and a separate connection for outgoing control operations. These must stay separate. A provider that calls a second service must be able to send that request while it still owns the first job.

Manager dispatch records the provider, token and start time. A worker returns the token while asking for its next job. The manager completes the pending promise, updates the profile and makes the provider ready again. Calls are checked against the caller's imports and the provider's declared scalar argument and result types. Keep the existing broker. Introducing a general object schema language would add considerable work for a small number of structured payloads. In this ticket we use explicitly decoded JSON strings where a scalar needs to carry a record, and validate the fields at the receiving service.

## 3. Allocate the desktop before writing the views

The previous application set fit a 5 GiB Fleet parent with 12,288 capabilities. Five copies of the old 2 GiB window allowance would require 10 GiB for the renderers alone. The more revealing comparison is the previous live child report. Tally's renderer used 144,712 KiB and 138 capabilities. The difference between assigned and reported capability quota was another 648 slots. A quota based only on the 138 used slots would be inadequate.

Use the following as an initial experiment. Retain the proven 64 MiB and 1,024 capability worker assignment. Give each renderer 768 MiB, which accommodates the earlier roughly 512 MiB reservation concern plus more than the observed 141.32 MiB charge, rounded up to the next 256 MiB boundary. This is a test of a reduced allowance. The previous charge alone does not establish a peak. For capabilities, doubling the observed 786 slots and rounding up to a power of two gives 2,048 per renderer. Keep the 3,072 slots left over by the previous successful parent allocation.

| Component | Count | Assigned MiB each | Capabilities each |
| --- | ---: | ---: | ---: |
| Worker | 7 | 64 | 1,024 |
| Blink view | 5 | 768 | 2,048 |
| Child subtotal | 12 | 4,288 total | 17,408 total |
| Fleet parent | 1 | 5,120 | 20,480 |

The alternative is to enlarge both the virtual machine and the entire outer allocation. That would make comparison with the last run harder. Test the smaller child assignments first. Update admission and the actual staged parent together. Check the serial log for outer session failures, then verify all twelve child IDs, five Atlas mounts and the five first snapshots. The graph can be valid and still fail to start if the outer parent cannot supply the configured resources.

## 4. Notebook and the indexer

Notebook owns the authoritative document. Indexer owns a derived search index. A save should survive a temporarily stopped indexer. In the earlier Notebook experiment, SQLite triggers maintained an FTS5 table in the same database. That is the simplest solution for a single component. Here we want to exercise a headless service with its own lifetime. Move the FTS5 table into Indexer and use a durable indication that a document still needs indexing.

### Data model

The following is a sketch of the tables. Use idempotent schema statements because a restarted worker runs its schema again.

```sql
CREATE TABLE IF NOT EXISTS docs(
  id INTEGER PRIMARY KEY,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  revision INTEGER NOT NULL,
  indexed INTEGER NOT NULL DEFAULT 0
);
CREATE VIRTUAL TABLE IF NOT EXISTS terms USING fts5(title,body);
```

The two statements go in **different packages**. The row ID in the search table equals the document ID. The condition `indexed < revision` carries work across a worker restart or a guest reboot. A new revision replaces the old index row. Sending the same document twice must still produce one search hit.

```text
Notebook                    Records               Indexer
  | save title, body, rev+1    |                     |
  |--------------------------->|                     |
  |<--------- committed -------|                     |
  | return saved revision to UI                      |
  | schedule background delivery                     |
  |-------- index(id,title,body,revision) ----------->|
  |                            |<--- replace row ----|
  |<-------------------- acknowledgement ------------|
  | mark indexed if current revision still matches   |
  |--------------------------->|                     |
```

One short background turn processes one dirty row. Run the turn in the same serialized worker queue as actions so it cannot overlap the single database client. Arm the existing Genode Timer connection after startup and after a save. Retry delayed delivery after a provider becomes unavailable. Once the queue is empty, leave the timer disarmed. A permanent polling query would repeatedly open SQLite even when nobody is writing. A successful edit followed by a lost acknowledgement can safely be retried because replacement uses the same row ID.

```text
on save(id, expected_revision, draft)
    update the selected document only if revision matches
    return the new revision
    schedule background work

on background turn
    read one row whose indexed value trails its revision
    if none, finish
    call indexer.index with the serialized row
    on acknowledgement, advance indexed for that same revision
    request another turn
```

### Autosave and search

Keep the draft in React while the user types. A server snapshot is the last committed state. Treating it as the current draft can erase characters typed while a save is in flight. Associate a save with the document, its expected revision and the text submitted. On success, clear the dirty indicator only for that submitted text. If a newer edit exists, retain it and schedule the next save. Disable document switching while a dirty draft needs acknowledgement. Give the user a visible way to retry.

A short trailing delay combines keystrokes into one database action. Start with the last measured end-to-end release interval of roughly two thirds of a second as a conservative editing pause and test with overlapping edits. This delay is a UI choice. It does not change the durability semantics of a save. Confirm the result by reading the stored body after a cold boot.

Use parameter binding for the search input. Quote a literal phrase for FTS5 by doubling internal double quotes and surrounding the phrase with quotes. SQL parameter binding protects the SQL expression. The second quoting step controls the FTS expression. A search for a token that occurs only in the body distinguishes a genuine full-text query from a title filter. Replacing that body and checking that the old token disappears tests removal of stale postings.

The Report payload is 65,536 bytes. Retain the earlier Notebook short-text scale, return summaries for lists and send one selected document at a time. Account for escaping in the SQL arguments and outer JSON envelope. Use the earlier eight-item summary page as a starting point. Pagination prevents an accumulated history from progressively enlarging every action response.

## 5. The other five programs

### Tasks

Use the existing package at `S/apps/tasks`. It already has its own schema, view, worker methods and database. Its add form and completion toggle are a working baseline for Notebook. Keep the existing add and size methods. Add a summary suitable for the web service and expose a way to exercise completion from the replay. Check that a completed task stays complete after deploying a replacement release. It is particularly useful to leave Tasks running when restarting another process, since its unchanged child ID gives us a control observation.

### Files

A browser needs to read the actual directory stream. Listing the installed packages and synthesizing filenames would hide new files and journal files. The native records component already has a virtual filesystem. Its root contains the persistent `/data` mount from recall_fs, the device directory `/dev` and temporary storage at `/tmp`. Use that namespace. It is the namespace of one guest component. Genode components do not share a single universal root.

Give the Files worker a route to records for a directory listing. At the native boundary check the actual session label. Permit directory metadata only for the mounted directories in this deployment. Use libc directory enumeration and metadata calls. Skip dot entries and never open the device nodes. Supply the name, kind and size of an entry. Keep the root and directory navigation visible even for an empty directory. A refresh should reflect changes in the actual directory. A dedicated native file server would be appropriate if the experiment also required editing arbitrary files. The owner of this existing mount is sufficient for metadata inspection.

### Monitor

There are two primary observation sources. Nested init writes a textual report with child IDs, binary names, RAM and capability state. Fleet already records the number of completed and failed broker calls, accumulated microseconds and the latest interval. Join the two observations by application ID. Give each view child its own row. Do not count a service's broker totals a second time on its renderer row.

```text
+ child tasks | binary: js_service | version: 1 | id: 1
  + ram  | assigned: 64M  | quota: 66601992 | used: 32644K
  + caps | assigned: 1024 | quota: 947      | used: 79
```

This abbreviated example is from the preceding run. The assigned value is the budget supplied by the parent. Quota is the amount reported at the child. Used is the current charge within that accounting system. Convert suffixes before summing. A RAM charge is neither a V8 heap measurement nor a Linux resident-set measurement. A blank report means there is no sample to show. Distinguish that from a process known to use zero of a resource.

Refresh the display from its own React effect and release the interval when unmounted. One visible sample per second gives the reader time to inspect a row and exceeds the earlier tens-of-milliseconds broker intervals. Leave at most one refresh outstanding. Display the sample timing and label the call counters as Fleet RPC. The time includes scheduling and nested calls. It cannot tell us how many kernel IPC operations were issued. The current task calls for live application inspection. A kernel trace would be a separate measurement.

### Web

Use a headless worker with the network grant. In the existing runtime, the native handler accepts a validated HTTP request, then calls `serve` with the route. The worker can implement the existing snapshot interface and collect two read-only summaries over declared imports. The host calls `GET /` at `http://127.0.0.1:8082/`. This is the Fleet forward from the host loopback address to guest port 80. Run only one guest owning this forward.

```text
host GET / -> native HTTP parser -> web.snapshot()
                                   +-> tasks.summary(null)
                                   +-> notebook.summary(null)
           <- JSON envelope containing the selected results
```

Use counts such as documents, pending indexing work, tasks and completed tasks. Keep document bodies, operator controls, files and deployment commands out of this response. An unrestricted RPC proxy would make the host an additional operator. The chosen read-only projection is useful for checking progress without giving a web request authority to alter a document.

### Developer console

Reuse the manager's existing installation and reload function. A local developer edits a package and invokes `studio stage DIRECTORY`. The CLI builds the candidate using the same esbuild pipeline as a direct reload. The manager validates it against the active manifest and retains it in memory. Console lists service states, versions, imports, exported methods, recent messages and available staged versions. An operator can choose a service and deploy its candidate.

```text
host source tree -> studio stage -> manager candidate
                                        |
Console -> deploy(id,version) ----------+
                                        v
                          compare identity and permissions
                          prepare in running worker
                          persist package in catalog
                          activate and signal existing view
```

The stage is volatile. The activated package is persistent. A stale selection must not deploy a different version that happened to arrive later. Check the selected version again when applying it. Block self-deployment from the running Console handler because that worker would be waiting for itself to process the manager's prepare command. The private CLI can still update Console externally. The simpler alternative is to run every deployment directly from the CLI. That would leave the guest console unable to deploy changes.

Use the manager's existing `host('source', token, '')` label and epoch checks to separate Monitor and Console from generic clients. Reserve administrative operations for the expected identities installed by the trusted operator. A JSON object claiming to be Console is insufficient. Give Monitor the read path only. Do not place the administrative port on the network.

## 6. API and failure boundaries

The table describes the interfaces to implement. Application methods use the Fleet scalar contract. View actions receive objects and run only inside their associated worker. The host CLI is a separate administrative channel.

| Interface | Caller | Result |
| --- | --- | --- |
| `act('save', draft)` | Notebook view | New snapshot after the guarded save |
| `notebook.summary(null)` | Web, operator | JSON string with counts |
| `indexer.index(record)` | Notebook | Acknowledged revision number |
| `indexer.search(phrase)` | Notebook | JSON string of matching summaries |
| `tasks.summary(null)` | Web, operator | JSON string with total and done |
| `files.list(path)` | Files or operator | Directory metadata serialized as JSON |
| `monitor.sample(null)` | Monitor or operator | Process report and broker profiles |
| `console.deploy(selection)` | Console or operator | Activated release number |
| `studio stage DIRECTORY` | Host developer | Candidate ID and version |
| `studio inspect ID` | Host developer | Current manifest details and raw child report |

The service code is trusted and installed by the operator. Boundary checks still matter. A user can type a title of unexpected size. An older document may be edited concurrently. A query result can be larger than the Report dataspace. A service can disappear while a view is open. Check the revision in the SQL update itself, keep the draft on failure and report whether the index is pending. Reject missing grants in the manager. Restrict filesystem operations at the native endpoint. Validate the package again on activation. Each check belongs to the component that can actually decide the question.

### Control flow and readiness

A new worker runs its schema before accepting the first job. A view may be requested before the first sample is available. A network snapshot can itself depend on other workers. Start the indexer, Notebook and Tasks before the web worker. Wait for the actual state change after each start. The name of an installed package alone supplies no evidence that it can answer a call.

```text
for each package in dependency order
    build and install on the initial boot
    start the application
    wait until the manager reports ready

wait for twelve child rows
wait for each of five Atlas mounts and view notifications
read process and IPC measurements
exercise writing, searching and staging
compare child identities before and after deployment
```

## 7. Implementation and verification laboratory

Start in the prepared Genode checkout. The toolchain, staged depot, source-built standalone V8 archive and previously built Blink clients are prerequisites. The TypeScript workspace has pnpm, Redux Toolkit, React and esbuild. A minimal Node SQLite probe on the development host created a virtual FTS5 table and returned row ID 1 for the inserted token. The guest records target already sets `SQLITE_ENABLE_FTS5`. The guest test must still exercise the new per-owner tables through the real transport.

1. Extend the control operations in the manager and the API assembled in the worker. Validate the generated HID configuration with `tool/hid check`. Exercise the new operations against the actual bundled JavaScript using the host fixture from GENODE-030.
2. Build the native records and JavaScript service components with `E/services/build studio`. Check the files and the role ROMs produced in the depot. Keep a separate image name and a separate writable overlay for this ticket. Never rewrite a backing image under a live guest.
3. Compile each new application with `node studio/build.mjs studio/apps/NAME OUTPUT` from the workspace directory. Run `pnpm run check`. The service bundle runs without DOM globals. Use the injected React object for views.
4. Boot via the existing GENODE-010 launcher in a tmux session. Use the ticket scripts for the exact image and socket names. Keep raw serial logs and large disk files under the ignored `sources/local` directory. Save short transcripts, screenshots and the replay procedure in the ticket.
5. Compare the child report, the manager state, the browser and the HTTP response. They describe different parts of the same experiment.

For a guest named `desk35`, a typical operator session from the Genode root will look like this.

```sh
app=repos/gems/experiments/workspace/studio
studio_command() {
    "$app/studio" --socket ../desk35.operator "$@"
}
studio_command list
studio_command inspect notebook
studio_command call files list '"/data"'
studio_command profile indexer
studio_command call monitor sample null
curl http://127.0.0.1:8082/
```

### What counts as evidence

- **Writing.** Enter text through the actual React view without pressing Save. Confirm that the last character persists, including an edit while a previous save is in flight. Reopen the same document after reboot.
- **Search.** Match a body-only term. Change it while the indexer is stopped. Restart the indexer and verify both the new match and disappearance of the old match.
- **Tasks and Files.** Add and complete a task. Browse the guest mount and identify separate SQLite files for Tasks, Notebook and Indexer.
- **Monitor.** Check used RAM, used capabilities, process IDs and a change in a provider counter against independent operator observations. Stop a service and check that its row disappears.
- **Web.** Read the selected counts through the actual loopback forward. Verify that the response omits the body token and that a deployment path is unavailable.
- **Console.** Stage a compatible change to Tasks and activate it from the guest. Confirm the release change, retained task data and unchanged process IDs. Try a permission change and verify that it cannot be staged as a compatible release.
- **Recovery.** Shut down the test VM, boot the same overlay and start the installed packages without rebuilding the catalog. Verify the new release, completed task, document body and search result.

### Later

- Filesystem editing requires a write policy and a data-transfer protocol beyond metadata browsing.
- Multi-user document conflict resolution requires an explicit collaboration model.
- Automatic worker crash supervision requires a policy for interrupted mutations.
- Kernel-wide IPC tracing belongs in the existing profiling effort and uses a different data source.
- Signed third-party package deployment needs an independent source of trust beyond the local developer.
