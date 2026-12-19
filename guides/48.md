---
Title: Intern guide to Desktop Notes and native Atlas integration
Ticket: GENODE-048
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/examples/desktop-notes/actor.js
      Note: Original synchronous action semantics
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/examples/desktop-notes/desktop.js
      Note: Tray and quick actions
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/examples/desktop-notes/index.html
      Note: Original card UI
ExternalSources: []
Summary: Trace the Desktop Notes actor, its original page and the native Atlas integration.
LastUpdated: 2026-12-19T13:35:33-05:00
WhatFor: Study the lifetime of note data and the tray count.
WhenToUse: When testing the second Slop desktop app.
---

# Desktop Notes and native Atlas integration

## 1. A second application changes the question

Relay needs a model stream, a message history, tools and multiple document views. A successful Relay port establishes that a complex program can use those parts. It does not tell us which parts another application can share. Desktop Notes is an appropriate second test because it has no model dependency. It has a small page, a synchronous actor and desktop controls that affect what the user sees even when the page is hidden.

A useful test begins when an operator captures an idea. The editor should accept the text and return a note ID. The new note should appear in the recent list and the unread count should increase. Minimizing the window should leave the count available in Atlas. After another boot the note must be present and marked unread. Finally, Mark all read should remove the badge while preserving the note. Each observation checks a different lifecycle.

The port targets a single local owner in the current x86-64 base-hw Sculpt lab. The input is the Desktop Notes example in the slop-computer checkout, including its original JavaScript actor and HTML page. The additional desktop features are a local Notes entry in Atlas, quick entry, recent notes, templates and text transfer. The guest does not run Electron or the Slop Go server. Use the native Genode worker and window protocols that also deliver Relay. A separate desktop deployment on macOS or Linux has different shortcut handling, file chooser semantics and notifications.

## 2. Read the application before designing a runtime

Open `apps/examples/desktop-notes` in slop-computer. Measure the source inputs before making decisions about packaging. In the inspected tree `index.html` is 11,174 bytes, `actor.js` is 1,264 bytes and `desktop.js` is 3,594 bytes. The sizes matter for the worker package and the IPC capacity. They do not measure runtime memory.

| Source | What it decides |
| --- | --- |
| `app.json` | Page path, actor entry, document permissions and requested desktop features |
| `actor.js` | Text normalization, creation of IDs, read state and publication of the unread count |
| `index.html` | Color scheme, note cards, add form, list subscription, hash routes and keyboard input |
| `desktop.js` | Tray actions, templates, unread badge, shortcut, exports and the quick-note window |
| `fragments/confirm.js` | Confirmation behavior for destructive menu operations |
| `templates/idea.md`, `templates/meeting.md` | User-visible initial text for a new note |
| `icons/` | Original desktop tray artwork |

A Slop actor declares actions with `defineActor`. It obtains a database and desktop services through `use`. This means the service contains both application rules and a particular expectation about *when* a database call completes. Read the implementation of `recount` before changing the storage layer. It obtains an integer using an expression of this form.

```js
db.collection('notes').where('read', '==', false).get().size
```

The expression has no await. A method returning a promise here would cause the count to become undefined. In contrast, the page obtains `claude.use('db')` asynchronously and subscribes using `onSnapshot`. The name of the capability is the same. The required execution contracts differ.

The Slop actor also declares the level required for each action. Adding and marking read require interaction. Deleting all notes requires administrative permission. Keep this distinction in the invocation policy. A local, operator-installed Notes page can act as the local owner. An unrelated application should not be able to erase the notebook by supplying an action string. Only publish the methods required by other components.

## 3. Relate the Slop components to Sculpt

An immutable ROM is a collection of bytes the application can read from a supplied dataspace. A Report connection is a separate channel for changing requests and replies. Keep the complete HTML in its own ROM. The installation manifest describes the worker and its grants. Sending the whole page with each new note would move code repeatedly without changing the application logic.

```text
Slop checkout                         Prepared Genode image
  app.json --- build step ----------> manifest and worker package
  actor.js -----------+                 |
  templates/*.md ----+-----------------+
  index.html + page APIs ------------> Notes HTML ROM
                                            |
                                      Blink window
                                            |
                   action / read            |      changed
                           +----------------+--------^
                           v                         |
                     Notes worker ---- private DB ---+-- Records
                           |
                           +--- unread value ---> Fleet ---> Atlas
```

Two processes own the application's live state. The Blink process owns the text currently being edited and the DOM. The V8 worker owns actor invocation and saved documents. An independent Records service performs SQLite operations. Fleet creates and retires workers and tracks their execution epochs. Atlas uses the window registry to decide which application can receive input and which window to raise.

The nearest alternative is to render the whole application as another React view using Studio's standard client. This would require reproducing the example's DOM, card behavior and script, giving limited information about source portability. Instead compile the supplied actor and keep the supplied page. Adapt only the host-dependent entry points during the build. Use the original templates as data and emit reviewed operations for the requested desktop actions. A full port of Electron's tray menu compiler would require desktop services that have no caller in the guest at present.

## 4. Implement one synchronous turn

The simplest implementation of this actor reads the note documents into the worker before executing an action. A worker turn performs reads and writes against its in-memory view. The actor sees an ordinary synchronous document object. The asynchronous boundary occurs before and after this turn. The worker must serialize invocations so a second mutation cannot begin using an uncommitted view.

```text
when a command arrives:
    validate action, source and arguments
    get the current durable notes
    create a working view for the action
    give the actor its database, clock and desktop state handles
    run the declared JavaScript action
    record its proposed changes and unread count
    commit the durable change
    expose the new collection and count to the page and tray
```

The original actor applies `trim()` and then `slice(0, 2000)` to its input. That length is in JavaScript UTF-16 code units, as in the source. An empty result causes the actor to call its `ctx.fail` method. A newly created record contains text, `read: false` and the actor's timestamp. The record's document ID is a separate field, so restoring a document requires both ID and body.

A capture changes only one document. Mark all read and Delete all change a collection. Treat each action as one durable mutation. Running an UPDATE or DELETE for the affected collection in one SQLite statement is sufficient. A second option is to use a bounded batch of document mutations from GENODE-043. Choose the simpler operation for the current actor without committing one note at a time. The existing Records interface opens a new SQLite connection for each `api.query` call. Separate BEGIN and COMMIT calls therefore do not define an enclosing transaction.

Compute the unread count from durable note values at startup. This avoids a second independently persisted counter that can drift after a failed write. Recompute it on each actual actor change, then submit the resulting integer to the desktop. The receipt from the database identifies a successful commit. A later repaint is separate evidence that the UI observed it.

## 5. Feed the page and the tray

The page queries only the notes collection. A collection snapshot is an object with a `docs` array. Every row supplies `id` and `data()`. The arrow function in the original page sorts these rows by timestamp before it renders. The view's unread count is the number of records with a false read flag. This local count is a useful independent check of the corresponding tray value.

Keep a single writable actor. Quick entry and long-form entry must both call this actor. Creating an independent package for the quick form would cause Fleet to give the quick worker its own database owner. An operator could successfully save a note but still fail to find it in the main application.

The original route strings are `/`, `/quick` and `/note/<id>`. The page already defines separate styles for those cases. Adapt route selection to the guest document implementation. A visible Return control is necessary when the quick or detail route shares the same native window. Keyboard input must leave ordinary text entry intact. Use Ctrl+Enter for submission on this platform.

The desktop should render only validated metadata. A record with note text belongs in the private application. A submitted unread count is a nonnegative integer and should be associated with the current execution of the Notes worker. On retirement, the desktop discards stale state. The next execution recomputes its count from the same data file.

## 6. Preserve text across entry and export

The original desktop module accepts text from Markdown or plain-text files. On export it orders documents by timestamp and prefixes each body with a dash. A transfer should preserve the actor's normal text rule, and the operator should be able to examine the output. Select a filename or a transfer surface owned by the application. Do not grant arbitrary host filesystem access just to read one note.

The native Report channel holds 65,536 bytes, including serialization. A valid set of notes can exceed that size without any one note being large. Page the collection or transfer text through a bounded sequence. Measure the worst encoded request in the test, including control characters and non-ASCII text. When reusing the Files service, account for its separate limit of 2,048 UTF-8 bytes per shared document. Do not confuse that bound with the actor's 2,000 UTF-16 units. An imported or exported string can satisfy one constraint and exceed the other.

## 7. Code reading order

Paths on the Genode side below are relative to `repos/gems/experiments`.

| File | Implementation responsibility |
| --- | --- |
| `workspace/studio/desktop-notes/build.mjs` | Read the Slop example, include templates and produce the page and package |
| `workspace/studio/desktop-notes/` | The worker's actor bindings and the page's capability calls |
| `workspace/studio/fleet/worker.js` | Worker boot, call ordering, read and change notifications |
| `workspace/studio/fleet/manager.js` | Worker identity, control operations and desktop snapshots |
| `workspace/studio/fleet/policy.js` | Pair construction, route selection and resource checks |
| `services/include/database.h` | Caller-specific SQLite owner and one-statement query contract |
| `blink/src/app/blink_window/main.cc` | Native input, document loading and Report responses |
| `desktop_shell/ui/main.tsx` | Atlas application activation and shell controls |

A service manifest supplies the identity `desktop_notes`, a window, a private database and no network. Document any explicitly requested cross-application imports. The window should receive only its own HTML module. Confirm that opening Relay afterwards still displays the correct application.

## 8. Test the observable boundaries

1. Compile an ordinary page from the checkout. Confirm the resulting document contains the example's card renderer and original CSS. Check the embedded actor by invoking add with whitespace and then with a valid sentence.
2. Test multiple additions, a template, Unicode input, Mark all read and confirmation of a destructive command on disposable data. Verify that counts and IDs match the persisted rows.
3. Connect a host browser to the same worker API and drive the actual page controls. Verify that a refresh restores the cards and that quick input returns to the list.
4. Exercise the host transfer path and compare the text with the committed record. Inspect the output order after multiple additions.
5. Start the real Sculpt guest. Capture the page and tray after adding a note, dismissing the editor, reopening it and changing read state. Record any feature tested only on the host.
6. Shut the guest down after an acknowledged save. Reopen the same overlay and confirm that the worker's new epoch owns the expected records.

A mismatch in the displayed total with a correct actor response points to snapshot delivery. Correct notes with an absent icon point to Atlas or Fleet routing. A fresh empty list after reboot first requires checking the persistent disk and the caller's database label. A correct host test alone cannot establish any of these guest-specific observations.

## Later

- Cross-user sharing requires explicit visitor identity and permissions.
- A generic compiler for arbitrary desktop menu declarations needs further Slop applications to establish its API.
- Native transparent always-on-top child windows and operating-system drag targets need compositor integration beyond a single Notes view.
