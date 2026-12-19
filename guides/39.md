---
Title: Intern guide to Shared documents and file operations
Ticket: GENODE-039
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/database.h
      Note: Record owner, metadata and storage operations
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/apps/files/service.ts
      Note: Files worker and associations
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/apps/notebook/service.ts
      Note: Private note editor and shared file operations
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/studio
      Note: Operator transfers
ExternalSources: []
Summary: A shared text directory for Files and Notebook on a persistent guest filesystem
LastUpdated: 2026-12-18T21:33:55.528627278-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to Shared documents and file operations

## 1. Begin with a concrete editing session

A developer imports a short file named `observations.md` from the host. Files displays the document and lets the developer edit the text. The developer then chooses the associated application. Notebook opens the same text in a shared document editor. An edit made in Notebook should appear in Files after a refresh. Exporting the file should produce the bytes that Notebook saved. Shutting down the guest and opening the same disk again should recover the saved file.

This experiment tests an important distinction between an application database and a shared document. Notebook already stores private, indexed notes. It owns their schema and revision numbers. Files already lists the database filenames and sizes. Sharing editable text requires a common storage operation and a policy for selecting a consumer. Giving another application arbitrary access to Notebook's database would expose unrelated notes and bind it to Notebook's schema.

The baseline for this guide is the GENODE-035 source tree at `cf19161`. The paths below are relative to the Genode source root. The guide describes a planned extension. The implementation diary records changes to that plan and measured results.

### Supported workload

Use a single-user, locally administered Sculpt guest with a persistent recall filesystem. Installed packages are trusted. Host transfers use the private operator socket. Ordinary web clients have no file-transfer interface.

- The writable directory is `/data/Documents` in the Records component's namespace. Application requests identify one direct child by its leaf name.
- The editor supports UTF-8 text without embedded NUL characters. Use `.txt` for plain text and `.md` for Markdown source. The shared Notebook editor displays the source. It does not execute markup.
- The initial size budget is 2,048 UTF-8 bytes per file. The preceding editor already used a 2,048-unit text budget. Using bytes here lets the native implementation bound its reads and compare exact file contents.
- For host transfers, a local source and an explicit destination name identify an import. An export takes a guest name and a new host destination path. The client preserves line endings and final newline bytes.
- The directory is intended for the same small collections shown by the existing metadata browser. The native list operation retains its existing serialization limit.

One experiment checked the transport bound before implementation. A Node probe encoded a write envelope with the old body and new body each consisting of 2,048 U+0001 characters. These characters require six bytes apiece inside JSON, plus an additional backslash in a nested JSON string. The representative operator call occupied 28,776 bytes. The Report channel provides 65,536 bytes. The probe measures one command. Snapshot responses also contain the compiled view and directory metadata, so they require their own checks.

## 2. Which program does each job?

Genode components receive capabilities to the services their parent routes to them. Each component can therefore see a different filesystem namespace. The mounted filesystem that persists the application's files belongs to Records. The Linux path passed to an import command exists on the host. Opening that path belongs to the host CLI.

```text
Linux host            Sculpt guest
studio import ───────► Fleet manager
operator socket           │ brokered files.write
                          ▼
                    Files worker ◄──────── Files Blink window
                          │
                          │ notebook.openfile(name)
                          ▼
                    Notebook worker ◄──── Notebook Blink window
                          │
            Files and Notebook each use a labelled Report session
                          │
                          ▼
                     Records component
                       ├── /data/app-notebook.db
                       └── /data/Documents/observations.md
```

The word worker denotes a standalone V8 process executing a package's service code. A Blink window executes that package's React view. There is no shared JavaScript object between the two. The worker returns a serialized snapshot and the view sends explicit actions.

A Report session carries a request through a shared dataspace. Its label identifies the routed caller. The existing Files session reaches Records with a label such as `fleet -> files -> call`. The parent supplies the identity used for authorization. A request body can contain an arbitrary string, including another package name. Never treat a body field as proof of a caller's identity.

### Read the existing code first

For this table, E means `repos/gems/experiments` and S means `E/workspace/studio`.

| Source | Inspect |
| --- | --- |
| `E/services/build` | The records VFS configuration mounts recall under the data directory. |
| `E/services/src/app/records/store.cc` | Records receives a complete request and obtains the native session label. |
| `E/services/include/database.h` | Database::run derives the owner. Database::listing already enumerates directories. |
| `E/services/include/channel.h` | The Report capacity and one-outstanding-request discipline. |
| `S/fleet/policy.js` | The Files and private-database call routes. |
| `S/fleet/worker.js` | Creation of the worker API and the serialized work queue. |
| `S/api.ts` | TypeScript descriptions of directory, broker and view contracts. |
| `S/apps/files/` | The existing metadata browser and its manifest. |
| `S/apps/notebook/` | The private note editor and existing autosave behavior. |
| `S/studio`, `S/deploy.py` | Operator command parsing, package builds and framed socket exchange. |
| `repos/libports/src/lib/libc/file_operations.cc` | libc's implementations of mkdir, open and rename over Genode VFS. |

A useful reading exercise is to trace the existing `files.list` call before extending it. The host operator dispatches it to a particular Files worker. That worker invokes the directory API. Records obtains the request label, permits the directory operation and serializes the list. The reply follows the existing return path through the worker. Writing a text file should reuse the same session. A second file server would add a deployment package, a routing graph and a second mounted client without solving an additional requirement in this experiment.

## 3. Design the native storage boundary

A file browser may show entries whose contents it should never open or overwrite. Keep the original metadata-only access for the root, data, temporary and device directories. Add an explicit Documents directory. Limit content operations to regular files inside it. Derive its location from the data directory already supplied to Records at startup. This also lets a host test use an isolated temporary directory.

At the native endpoint, validate the caller, operation and filename before constructing a pathname. Permit a conservative set of human-readable leaf names with the supported suffixes. Verify that the directory is a directory and that an existing entry is a regular file. Reject symbolic links and path separators. A user should see the distinction between a missing file, a stale edit and a failed write.

### The shared API

```ts
type SharedText = {
  readFile(name: string): Promise<string>
  writeFile(name: string, body: string,
            expected: string | null): Promise<number>
}
```

The return value of a successful write is the number of bytes written. An empty file is valid. An empty expected string describes a file that exists and currently contains zero bytes. Null describes an attempt to create a new file. This distinction is essential for detecting accidental replacement during import.

| Direction | Operation | Data |
| --- | --- | --- |
| Files to Records | `listdir` | A permitted directory path |
| Files or Notebook to Records | `readfile` | A leaf name |
| Files or Notebook to Records | `writefile` | A name, body and expected prior body |
| Files to Notebook | `notebook.openfile` | A Markdown filename |
| Operator to Files | `files.read` | A filename, returning text |
| Operator to Files | `files.write` | A JSON string containing the guarded write |
| Operator to Files | `files.open` | A filename, returning the selected application |

Fleet's scalar signatures can carry a JSON string for a compound request. The native operation still checks the decoded fields. Requiring the old body on a write is practical because files are short. A numeric version stored in a separate table would require establishing a relationship between two independently updated persistent objects. Modification timestamps can have insufficient resolution for two nearby saves.

```text
write(name, body, expected):
    identify the caller from the session
    validate the document name and encoded size
    read the existing body, or record absence
    compare existing state with expected
    if they differ, report that the document changed
    write a temporary file in the same directory
    finish and close the temporary file
    rename the temporary file to the selected name
    return the byte count
```

Records handles requests serially. The comparison and replacement therefore belong in one native operation. Comparing in Files and subsequently submitting an unconditional write would allow Notebook's save to intervene. A successful comparison checks content equality. If another editor changes the text and restores it exactly, content comparison cannot distinguish that sequence. The controlled workload requires detection of differing current content.

The temporary file avoids exposing an incomplete rewrite of the destination to normal readers. Confirm that the guest VFS implements the required rename operation and test a replacement over a nonempty existing file. Do not infer a guarantee about power loss from a successful controlled reboot.

## 4. Editing and application association

Files maintains a directory selection and an optional selected document. The React editor owns its unsaved text. The last body acknowledged by Records is the base against which the next edit is checked. A new file begins with an absent base. The service must preserve the base separately from the current text.

A direct association table is enough here. A text file opens in Files. A Markdown file can be edited there or handed to Notebook. The manifest must declare the outgoing method used by Files and the corresponding export in Notebook. A generic MIME registry would need a discovery and preference protocol. With two supported types, a visible suffix mapping is easier to inspect and test.

```text
open observations.md
   Files chooses Notebook
   Fleet checks the import and export
   Notebook receives the name and reads the same guest file
   Notebook publishes the shared editor state
   user submits a save with the original body
   Records compares and replaces the file
   Files reloads to see the new content
```

The association passes a name. Copying the text into Notebook's private documents table would create another editable object and introduce synchronization work. The shared editor uses the original file. Keep it distinct from the indexed note editor so that a user can tell which data is subject to Notebook's autosave and indexing protocol. Preserve an outstanding private draft when a shared file arrives.

When a save conflicts, keep the unsaved text visible. Offer a deliberate reload of the current content. A timer that silently replaces the draft whenever a new snapshot arrives would defeat the conflict check.

## 5. Transfer through the operator

The developer's terminal already has a private connection to the manager. Add two commands to the existing Studio executable. The following examples assume the source root and the socket name chosen during the test.

```sh
studio=repos/gems/experiments/workspace/studio/studio
"$studio" --socket ../desk.operator import ./observations.md observations.md
"$studio" --socket ../desk.operator call files open '"observations.md"'
"$studio" --socket ../desk.operator export observations.md ./round-trip.md
cmp ./observations.md ./round-trip.md
```

Read the host source as bytes and decode it as UTF-8 before sending it as JSON. Write exported text as encoded bytes through exclusive creation of a destination. The host should never write to a path selected by a guest response. Only the human-supplied output path belongs in the local filesystem operation. A network upload endpoint would add a new trust boundary and is unnecessary for a local developer transfer.

## 6. Implementation order and evidence

1. Test the relevant libc and SQLite operations on the host. Confirm that a guard can distinguish an absent file from an empty file. Exercise exact UTF-8 byte accounting and filename validation.
2. Implement the native branch in Records. Keep existing list and private database operations covered. Verify the real labels used by the guest before attributing a denial to an application bug.
3. Add the shared SDK functions and the narrow manifest grant. Build both packages with `node studio/build.mjs` from the workspace and run the TypeScript check. Install Notebook before Files so its method is available.
4. Edit a real file in both applications. Keep one draft open while writing through the other. Verify the stale write is detected and then reload. Confirm that opening a shared file does not change the count of private notes.
5. Import a file containing non-ASCII text and both CRLF and LF line endings. Export it before editing and compare bytes. Repeat after editing using the new expected text. Record the guest directory listing, screenshot and exact commands.
6. Reboot the same writable disk, open the document by name and compare the contents again. A rebuilt catalog or a fresh disk would test a different property.

For review, begin with authorization and path selection in Records. Follow a single application call, then inspect the React draft handling. Finally read the operator transfer code and the two-boot evidence. A screenshot establishes presentation. The storage comparison and the recovered body establish persistence.

## Later

- Binary and large files need streaming and explicit backpressure beyond one Report message.
- Nested directory management needs a capability policy for traversal and links.
- Per-document delegation between mutually untrusted users needs narrower rights than these two trusted desktop packages.
- Concurrent merge editing needs a user-visible revision history and merge policy.
- Durable recovery under power failure needs independent tests against the actual filesystem and hardware.
