---
Title: Storage ownership transactions and recovery in SQLite
Ticket: GENODE-022
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Storage ownership transactions and recovery in SQLite"
LastUpdated: 2026-12-18T18:34:48.20870588-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-022 — Storage ownership transactions and recovery in SQLite

SQLite is a library linked into a process. A database service is a process that owns the SQLite connection and exports operations to other processes. The distinction matters in this tree. In Genode libc, F_GETLK reports an unlocked file and F_SETLK and F_SETLKW return success. A second process must never open the same writable database on the assumption that those calls provide mutual exclusion.

The existing Notes store writes one JSON record. That works for a single note, but searching a folder or comparing several records would require parsing and rewriting the whole collection. SQLite adds a relational schema, indexed search and transactional updates. Keep all of those operations behind one routed service.

## Supported experiment

One native store owns one private database. Trusted callers issue named, parameterized document operations. An identifier and revision describe a document. A folder and title identify it to a human. The service accepts bounded UTF-8 text and serializes requests. Two clients may compete to update the same revision. Only the first successful update advances it.

```text
HTTP client --+                     native records process
              +-> V8 application -> Report -> SQLite connection
Blink client -+                                  |
                                      private VFS /data
                                                 |
                                       recall_fs -> ext2
```

## Source orientation

Paths below are relative to the Genode checkout. The services directory is the implementation target. The other entries are starting points for reading the existing system.

- `repos/ports/run/sqlite-speedtest.run` — Existing SQLite benchmark limited to the Linux platform and a RAM file system. Read its imports and target assertions.
- `repos/libports/src/lib/libc/file_operations.cc` — Inspect the fcntl locking branches before choosing the writer model.
- `repos/gems/sculpt/deploy/notes` — Trace the private recall mount and the distinction between the reader and the server.
- `repos/gems/experiments/js_services/src/app/js_service/main.cc` — Storage::replace is the write, close, rename and readback precedent.
- `build/native-v8/chromium/third_party/sqlite/src/amalgamation/sqlite3.c` — Prepared source candidate. Record the actual compiled version and compile options. Do not link host libsqlite into a guest.

## Interface and control flow

The storage API needs list, get, create, save, search and an inspection operation. SQL is internal to the provider. Each request contains an operation name and typed fields. Prepare a fixed statement with `sqlite3_prepare_v2`, bind user text with `sqlite3_bind_text` and integers with `sqlite3_bind_int64`, inspect `sqlite3_step`, then finalize. Consume the result before reusing its statement. Bound the encoded reply and provide a way to continue listing results.

Start with a document table containing an integer key, folder, title, body and revision. Index text using FTS5 when available in the compiled source. Keep the index in the write transaction. Treat search terms as literal text for this first UI. A stale save returns the current revision and leaves the user's draft available for review. Use database-level conditional updates to avoid a gap between a separate comparison and write.

```text
BEGIN
UPDATE documents SET body = ?, revision = revision + 1
  WHERE id = ? AND revision = ?
if changes() differs from one:
    roll back
    read the current document for conflict resolution
else:
    update search index in the same transaction
    commit
    publish the new revision after the storage boundary succeeds
```

## Design decisions

### One database owner

Linking SQLite into each client makes the file visible to all clients and relies on unsupported locking semantics.

### SQLite C API

A custom file format is smaller for one note. The next application needs multi-record transactions and text search.

### Persistent VFS

Test the normal SQLite VFS first. If it cannot provide the required operations, keep a bounded in-memory database and replace a serialized binary snapshot through Genode's file service. Measure write amplification before accepting the latter.

### Rollback journal initially

WAL introduces shared-memory and locking requirements. One writer gains little from it.

## Implementation and qualification

1. Probe the guest build with a real create, conditional update, conflict and search. The host SQLite 3.45.1 control used two 4,096-byte pages for one tiny table and changed one row then zero with the same base revision.
2. Restart on the same volume. Check the text, revision, search results and integrity check. Distinguish a cold guest restart on a retained overlay from an abrupt device power loss.
3. Try quotes and non-ASCII input. Ensure SQL syntax cannot be supplied through a title. Reject requests exceeding the encoded reply budget.

Run from the prepared x86-64 Genode development checkout. Use base-hw, QEMU/KVM, two vCPUs and 8 GiB of RAM to match the Notes control. Run long commands in tmux. Preserve generated text only in the disposable test image. Keep the component log and test scripts in this ticket. Compare the observed event order with the diagram before claiming the milestone.

## Later

- General SQL sessions, independent writers to one file, backup rotation and power-failure certification need separate policies.
