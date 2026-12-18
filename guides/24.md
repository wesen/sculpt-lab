---
Title: Sharing documents between Blink and a network client
Ticket: GENODE-024
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Sharing documents between Blink and a network client"
LastUpdated: 2026-12-18T18:34:55.160048112-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-024 — Sharing documents between Blink and a network client

The GENODE-018 editor displays a single note, and the service recognizes a single writer. With a second writer, an acknowledgment can arrive after another client has changed the document. Preserve the useful separation between the accepted document and the draft, and move the comparison into a conditional database update. Both clients should be able to save different documents independently and to observe a conflict on the same document.

The application runs in three JavaScript environments. A standalone service checks commands and calls the database. A trusted local document uses Blink's native callback. A normal web page uses same-origin HTTP. Bundle the editor once and choose the transport at startup. Only the trusted local package receives Genode bindings.

## Supported experiment

Two clients, one packaged Atlas view and one ordinary host browser, edit a small collection of plain UTF-8 notes. A note has an integer identifier, revision, folder name, title and body. Creation, selection, full-text search and explicit saves are supported. There is no concurrent character merge. The prototype uses synthetic data on a disposable volume.

```text
Atlas Notes -- genode.request -> application -- call -> SQLite
     ^                          /     |
     | state ROM               /      +-> publish on accepted changes
     +------------------------+
host Notes -- fetch -> http --+-> same application methods
     ^                              |
     +---- refresh by revision -----+
```

## Source orientation

Paths below are relative to the Genode checkout. The services directory is the implementation target. The other entries are starting points for reading the existing system.

- `repos/gems/experiments/workspace/notes/view.tsx` — Study the pending flag and the ordering of React flush and native paint.
- `repos/gems/experiments/workspace/notes/view-test.mjs` — A delayed response must preserve typing, even a change back to the previous saved value.
- `repos/gems/experiments/blink/src/app/blink_window/main.cc` — Window::send and Subscription::update define the local command and state endpoints.
- `repos/gems/experiments/desktop_shell/ui/main.tsx` — The notes app already has an Atlas identity. Reuse its client rectangle and window controls.
- `repos/gems/experiments/services/` — Place common types, application policy and editor here. Use the workspace pnpm dependencies and build with esbuild.

## Interface and control flow

Use stable application operations such as list, get, create, save and search. A save contains the document identifier, observed revision and draft fields. A response identifies the affected document and current revision. Derive the target selection from its ID, never a row position. Treat a revision as scoped to a document. Match each local request to its writer generation and operation number and route the HTTP response to its connection.

The user interface should show a compact header, search and document list, folder, title, body and visible save state. Keep selection changes deliberate when there are unsaved edits. A conflicting response keeps the current draft. Reload explicitly adopts the authoritative version. A save that completes while the user is typing advances the accepted revision without replacing later keystrokes. Render document text as data through React.

```text
open(id):
    load the document at id
    set accepted and draft from the response
on background change:
    refresh summaries and the selected revision
    if clean and no request pending: replace draft
    otherwise keep edits and indicate a newer revision
on Save:
    capture the current revision, ID and draft
    await conditional update
    reconcile only the corresponding response
    refresh the remote client's summaries
```

## Design decisions

### One shared editor

Two independently maintained UIs would complicate conflict tests. A small transport boundary is needed because a normal page has no Genode session.

### Notifications locally and polling remotely

ROM signals already exist inside Sculpt. A bounded refresh request over HTTP avoids a second wire protocol. Permit only one refresh at a time.

### Explicit conflicts

Last-writer-wins silently loses an existing edit. A collaborative text algorithm would require operation histories and a new document model.

### Bounded messages

The existing local channel carries 4,096 bytes. Check the actual encoded snapshot and command. Increase the Notes-specific capacity only if a measured list or document requires it.

## Implementation and qualification

1. Create two documents in distinct folders and search for a word that occurs in only one body. Verify the same data in the local view and a host browser.
2. Edit the same revision from both clients. Check that one update wins, the second gets a conflict and the rejected draft remains editable.
3. Capture an actual QEMU frame after a remote save and the host page after a local save. Recreate a view and open the retained disk again.

Run from the prepared x86-64 Genode development checkout. Use base-hw, QEMU/KVM, two vCPUs and 8 GiB of RAM to match the Notes control. Run long commands in tmux. Preserve generated text only in the disposable test image. Keep the component log and test scripts in this ticket. Compare the observed event order with the diagram before claiming the milestone.

## Later

- Offline edits, user accounts, ACLs, rich text and synchronized character-level editing require a different product scope.
