---
Title: Intern guide to Persistent application stores for Relay
Ticket: GENODE-043
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/database.h
      Note: SQLite scalar protocol and database ownership
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/worker.js
      Note: Private database grant
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/store.js
      Note: Relay storage calls
ExternalSources: []
Summary: Implement the private document, file and asset operations used by the Relay workbench on Sculpt.
LastUpdated: 2026-12-19T13:35:33-05:00
WhatFor: Follow a Relay document into SQLite and test restoration.
WhenToUse: When working on Relay persistence or Studio database operations.
---

# Persistent application stores for Relay

## 1. Follow a saved conversation

Imagine that you enter a question in Relay, receive a response containing a chart, move the chart into a separate tile and close the application. On the next boot you expect the question, chart and layout to return. These three observations concern different records. The message contains a list of response parts. The chart has its own object record. A separate workspace document names the open tabs and their layout. A screenshot of the original conversation gives us no evidence that these records reached the disk.

This ticket supplies the storage part of a larger port. GENODE-042 loads a local HTML application in Blink, GENODE-044 supplies model events and GENODE-045 integrates the workbench. Storage can be exercised without a provider by supplying an ordinary user message, chart object and saved layout. We will test the real Relay serializers, the Studio worker and the SQLite operations independently before checking a cold boot.

The local system has one operator. We support the private workspace of this operator under `data/users/local/relay`, inside the database belonging to the Relay worker. The page has no authority to switch database owners. It receives a local identity and the subset of the Slop data API used by Relay. Signed-in audiences, sharing across users, remote invite links and ownership transfer require an identity service and a different authorization model.

## 2. Locate the existing contracts

Use two checkouts. Paths beginning with `apps/`, `pkg/` or `web/` refer to slop-computer. Paths beginning with `studio/` refer to `repos/gems/experiments/workspace` in the lab's Genode source checkout. The native sources live under `repos/gems/experiments/services`.

| File | What to locate |
| --- | --- |
| `apps/relay/js/boot.js` | Acquisition of capabilities, workspace restoration and the image URL construction |
| `apps/relay/js/docs.js` | Projection of live objects into serializable records, including branches and artifact metadata |
| `apps/relay/js/store.js` | `ST.init`, `save`, `loadAll`, `loadMsgs`, `loadCode`, `uploadImage` and `blobOf` |
| `web/runtime/src/db.ts` | Slop's snapshot shape and query builder |
| `pkg/rt/paths.go` and `pkg/rt/limits.go` | Path alphabet, depth, path lengths and data limits |
| `studio/api.ts` | Typed worker interface `Database.query<T>(sql, values)` |
| `studio/fleet/policy.js` | Application database grant and generated routes |
| `studio/fleet/worker.js` | Preparation, schema initialization, call ordering and wrapping of SQL inputs |
| `services/include/channel.h` | Native Report capacity and request lifetime |
| `services/include/database.h` | `run` maps the session label to an owner, `sdk` opens a database, `scalar` binds one argument |
| `studio/relay/store.js` | New page-side capabilities and transfer sequencing |
| `studio/relay/store.ts` | New worker-side operation handler and SQL statements |
| `studio/relay/schema.sql` | Durable tables and update triggers loaded on worker boot |

Begin with `DOCS.msg`. Relay creates a fresh object, copies selected fields and converts the transient streaming status into a stopped status for storage. The helper records branches, the active branch index, the sequence number and the chat identity. It also shortens some tool fields. Serializing the entire in-memory chat would conflate cached rendering details with durable information and bypass the program's own projection rules.

## 3. Separate lifetime and authority

A Genode component has an address space and a set of capabilities. A user-visible window and its JavaScript service are separate components. A Report connection transports one encoded operation in a shared dataspace. The worker has a second connection to Records when its package declares `database: private`. Records owns the filesystem session and selects the filename from the connection's label.

```text
Relay page in the Blink window
  ST.saveMsg -> db.doc(path).set(body)
             |
             | relayCall("store", request)
             v
Standalone V8 worker for Relay
  createStore(api) -> validated operation -> api.query
             |
             | SDK request with a fixed SQL statement and JSON argument
             v
Records component
  caller label -> owner -> app-<owner>.db
             |
             v
SQLite file on Sculpt's writable volume
```

Three names serve different purposes. The worker ID distinguishes applications in Fleet. The user ID determines the logical workspace root within that application. A document path addresses one record. Substituting a different user name in a string must never select another private workspace. Construct the root once and check paths in the worker, even when the page has already checked them. Do not accept arbitrary SQL supplied by the page.

The simplest alternative is one JSON object containing every chat and artifact. It would require a full rewrite whenever a streaming message changes. It would also exceed the Report size for an ordinary long response. A table of addressable documents fits Relay's current callers and permits opening only the messages of the selected chat. A new C++ storage daemon would duplicate the existing ownership, filesystem and SQLite machinery. Extend the trusted worker's SQL vocabulary instead.

## 4. Define the page contract

Use a classic script loaded before Relay boots. The bootstrap acquires `db`, `user` and `assets` from `window.relayStore`. The project integration also offers a file API for exports. Each method with a durable effect returns a promise. A successful completion requires the database operation to have returned.

| Expression | Result used by the caller |
| --- | --- |
| `await user.id()`, `await user.me()` | Stable local user and local owner profile |
| `db.doc(path).get()` | Snapshot with `id`, `exists` and `data()` |
| `db.doc(path).set(body)` | Replace the JSON object at the exact path |
| `db.doc(path).delete()` | Remove that current document |
| `db.collection(path).orderBy('updated','desc').limit(200).get()` | Recent chats in descending timestamp order |
| `db.collection(path).where('chat','==',id).limit(1000).get()` | Message records for that chat only |
| `db.collection(path).limit(1000).get()` | Direct children of the object collection |
| `db.commit(changes)` | Publish a bounded batch of document replacements and deletions together |
| `assets.upload(blob,options)` | Asset ID, content type and a usable local URL |
| `assets.url(id)` | Page-local URL of an uploaded or restored image |
| `files.write(path,text)` | Store a new revision and make it current |
| `files.read(path,revision?)` | Read the current content or the selected immutable revision |
| `files.restore(path,revision)` | Point the current file reference at an existing revision of this file |

Relay only needs direct children, equality on the chat field and descending order on the updated field. Implement those forms directly. A general Slop query evaluator would support more operators and sorting modes than these callers exercise. Reuse Slop's field names, limits and snapshot shape. Defer listeners because Relay explicitly does not subscribe to its own documents. Model event streaming and application data subscriptions have different lifetimes.

The document domain consists of JSON objects. Use Slop's serialized document bound of 256 KiB and its path limits of 1,000 bytes, 16 segments and 200 bytes per segment. A document has an even number of segments and a collection an odd number. The root has four segments. Object IDs can include dots, as in `code/a1.2`. Slop permits up to 1,000 query results. A batch must be bounded, including its path and body metadata. Use the same serialized document budget for the batch when practical, while preserving the full single-document capacity. A file name is relative and cannot contain traversal segments. Asset payloads follow Slop's 20 MiB ceiling. A text export may contain a base64 data URL, so allow the encoded expansion of the image bound. The practical limit also depends on free storage and the component's memory budget.

## 5. Design the database operations

Records opens an SQLite connection per SDK invocation, applies its journal settings, prepares a statement and reads at most one scalar. That scalar must contain valid JSON. For example, returning a string column directly can be wrong because a string column containing the word hello is not a JSON string literal. Use `json_quote` or wrap several columns in `json_object`. Bind the request via `?1` and extract fields using `json_extract`. The only identifiers in the generated SQL should come from fixed code.

A BEGIN request followed by several calls and a final COMMIT request would cross multiple connections. Use a single SQLite statement for the visible write. To handle a transaction that changes several documents, accept a list of mutations. Expand that list with `json_each` and write rows from one statement. Associate the visible file name with its current revision. The file body remains addressable by revision after the current reference moves.

```text
incoming transfer fragments  ->  assembled payload
                                        |
                         one publishing statement
                                        |
                 +----------------------+-----------------+
                 |                                        |
           document rows                            file revisions
          path -> JSON body                     revision -> path, text
                                                          ^
                                                          |
                                              current name -> revision
```

A document overwrite may discard its earlier body. Relay saves earlier versions of an HTML artifact explicitly under `code/<id>.<n>`. Those rows are separate documents. Exported files have a different requirement. A writer can publish a new body under the same file name while a reader still needs a previous revision. A separate immutable revision table and mutable head reference implement this without retaining every transient update to a streaming chat.

For a batch, validate the allowed path and value of every member before publication. Grouping two related writes is useful when a caller wants metadata and content to appear together. Existing calls in Relay's `ST` remain independent writes. The addition of an atomic batch method does not automatically make an entire response transactional.

## 6. Fit the encoded request into the transport

The native Report connection holds 16 × 4,096 bytes. The page bridge reserves part of that capacity for envelopes and other fields. The worker then creates a second object whose `args` field is itself JSON text. Escaping can increase the size again. A legal 256 KiB document cannot pass through either connection in a single operation.

Use the following transfer algorithm. Keep the page sequence ordered and send a bounded part at a time. Use the same path for small and large values. A single part is the common case. Where necessary the worker can place fragments in a staging table before the publishing statement. Current records must remain independent of incomplete transfers.

```text
write(operation, value):
    encode as text
    split at complete Unicode characters
    for each part in order:
        transmit operation, sequence and part
        wait for acknowledgment
    publish using a single SQL mutation

read(selection):
    issue the validated query
    read a bounded piece of a result
    while additional text remains:
        request the next piece
    parse complete bodies and build the snapshots
```

The sender must account for byte length and escaped contents. For example, a character consisting of a UTF-16 surrogate pair occupies four UTF-8 bytes. Cutting between the two code units can turn a valid character into two replacement characters. If a read cursor uses SQLite text substrings, it counts Unicode characters, whereas JavaScript string length counts UTF-16 code units. Advance the cursor in SQL character units. Exercise this case by placing a supplementary character at a fragment boundary.

Check each layer with the real serialized payloads. Test repeated quotes, backslashes, non-ASCII text and a long response. Record the largest request and response at both boundaries. A host probe on Node 24's SQLite 3.53.1 returned the expected three characters from `substr('a💡測b',1,3)`, ordered concatenation produced `ab`, and a basic INSERT RETURNING yielded the inserted integer. This only verifies the host features. Exercise the statements against the lab SQLite build as well.

## 7. Preserve the application semantics

The workspace and messages load at different times. Relay starts three reads in parallel for the saved workspace, recent chats and objects. Its message loader retrieves branches on demand. It sorts messages by the stored integer `n`, so the service must preserve numbers when decoding JSON. The document ID alone would put number 10 before number 2. Keep the existing loader and its sorting rule.

The unrelated promise chains in `ST.save` can submit more than one path at a time. The Store connection is serial. Sequence the calls and ensure a rejected operation leaves the next operation runnable. Registrations of delayed saves also matter. A timer still held in a Blink context is not durable. A cold-boot test should wait for the save acknowledgment, then terminate QEMU and boot the same writable overlay.

The original page turns an asset ID into an HTTP path under `/_blob/`. Our local Blink document has no corresponding HTTP server. Preserve the stable ID in the saved object. On restore, hydrate the referenced asset and give the image loader a page-local URL. Replacing the one URL construction in the guest bundle keeps the original projection in `DOCS.obj`. Storing image data directly in the object record would consume the document budget and duplicate it on every metadata update.

## 8. Implementation and review sequence

1. Declare the Relay worker's private database grant. Include the schema with the application. Confirm that the worker calls the existing schema initializer before constructing the store.
2. Implement the narrow page methods and the worker handler. Bind parameters for each SQL operation. Validate path ownership and report sizes at the worker boundary.
3. Exercise the actual Slop `docs.js` and `store.js` in a host fixture. Use the Studio worker entry and SQLite scalar contract. Record the byte counts and results under this ticket's `sources`.
4. Test two chats with different timestamps and interleaved messages. Include a deleted document, a multiversion HTML artifact, an image and a file whose head moves back to the first revision. Try a batch with an invalid second member.
5. Open a file-backed test database with a fresh worker. Verify that the original Relay load calls reconstruct the expected data and that every image byte survived. Repeat the workspace check on the integrated guest.
6. Save the raw commands, relevant measurements, screenshots and interpretation. Distinguish a host exercise from a guest session and an orderly cold boot from loss of power during publication.

A successful guide review should be able to trace the entire path of one edited message from `ST.saveMsg` through `api.query` to the correct private file and back into `ST.loadMsgs`. A successful implementation review must also account for every transport fragment and explain how the atomic publication occurs.

## Later

- Multiuser identity and the Relay share actor need explicit visitor authorization and per-user policy.
- General Slop query operators and subscriptions need additional callers and conformance tests.
- Asset reclamation across deleted objects needs a retention policy for revisions and shared snapshots.
- Power-loss durability during writes needs a separate fault-injection run against the actual filesystem.
