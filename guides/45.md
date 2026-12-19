---
Title: Intern guide to The Relay workbench on Sculpt
Ticket: GENODE-045
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/worker.js
      Note: Native request ordering
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/agent.js
      Note: Sessions and tools
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/boot.js
      Note: Page initialization
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/core.js
      Note: Event reducer
ExternalSources: []
Summary: The Relay workbench on Sculpt
LastUpdated: 2026-12-19T13:36:21.153367544-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to The Relay workbench on Sculpt

## 1. The workbench is an application with a long-lived document

The first time you open Relay, try the starter that asks for a table. The application creates a user message, a pending reply and a place to display the result. A model can return ordinary text, ask for a tool to be executed or request information from the person at the keyboard. Relay can put the resulting table in a separate pane. Closing the pane should not erase the conversation.

The supported user is the operator of a local Sculpt desktop. The port covers the original Relay workspace, named conversations, model selection, reasoning and text events, tools, documents, interactive forms, layouts and regeneration. A store represents that operator on this installation. Sharing with other authenticated users belongs to a different deployment. The first integration target is the Slop source in `apps/relay` at revision `a96d1eb5`. Its actor handles sharing. Its agent service supplies the model conversation. These two roles have different implementations and different authority.

The port has three dependencies. GENODE-042 delivers the original page to a separate Blink process. GENODE-043 stores the user's data in the guest. GENODE-044 supplies an agent session and the model transport. Read those guides first if the words ROM, Report, worker or session are new.

## 2. What to retain and where to make changes

The entry point is `apps/relay/js/boot.js`. It initializes the header and sidebar, registers keyboard and layout handlers, obtains capability objects, requests the stored workspace and creates a default layout when there is none to recover. The workbench already implements a split tree, drag handling, an inspector and a palette. Reuse those implementations. Rewriting the page as a new Studio React component would discard almost all of the behavior under test.

A capability in this application is a JavaScript object offering a particular set of operations. A Genode capability is a kernel-mediated reference to a service. The JavaScript reference alone cannot enforce what a modified page may request. Place the actual authority check in the worker, Fleet, Records or the vault, whichever owns the resource. Supply the supported parts of the page API from the existing native request operation, and leave unsupported capabilities unavailable.

```text
Sculpt application window
  original HTML and Relay scripts
      |
      +--- user and db ----------> private Relay worker --> Records
      +--- assets and downloads -> private files and blob operations
      +--- agent ----------------> credential vault --> inference client
      +--- compute --------------> disposable worker or preview
      +--- desktop tools --------> broker and Atlas review
```

There is one native application request in flight per connection. The page has many independent asynchronous callers. When boot requests several capabilities in parallel the caller must receive the result for its own request. A shared FIFO in the page is sufficient to order this traffic. Each call should terminate promptly. A model generating a long response must never hold the only native reply slot for the duration of generation.

### Follow the first message

Relay's `sessionFor(c)` computes a session key from the chat ID, model, selected thinking level and branch. It asks the agent to open a session with a system prompt, tool descriptions and callbacks. A session may already exist. The key determines whether the application can reuse it. A changed model or a regenerated branch can require a different conversation even though the user sees the same chat in the sidebar.

The function `toolsFor(chatId,isSub)` creates descriptions for the model and executable callbacks for the page. A function cannot be serialized as a JSON callback and reconstructed in a different address space. Keep the executable portion in the page. Send only names, descriptions, modes and schemas. A tool request arriving on the stream identifies a pending call, which the page resolves and acknowledges.

```text
on Send
    append the user's text to the selected chat
    choose or open a session for its current branch
    attach the event handler before starting generation
    send the prompt with context and attachment references
    while the model has more work
        append text and reasoning to the active reply
        on a tool request
            apply the mode and any required human confirmation
            execute the local handler and post the result
    retain the completed branch and schedule durable writes
```

Two details matter in practice. First, the callback must be attached before a fast model can produce its initial event. Second, a large tool result and a second model round are part of one user-visible reply. Ending the reply at the first tool request breaks the original application.

## 3. Rendering a tool result

Start in `js/core.js`. Locate the specification for `show_widget`, the normalizers and the RunReducer. The specification lists the fields that the model is expected to provide. A stream may arrive in parts. The reducer collects information into transcript parts, and the UI uses those parts to decide what to redraw. A partially received argument object cannot authorize a state-changing operation.

- `js/chat.js` owns the transcript and composer. Inspect these first when text is missing from an otherwise live chat.
- `js/agent.js` owns the active run, approvals, cancellation and regeneration. Observe the selected branch before diagnosing duplicate messages.
- `js/tools.js` contains executable page tools. The check for read-only mode belongs before a mutating tool runs.
- `js/views.js` and `js/ui.js` render widgets, documents and the dock. Changing the layout here should not create another native process for a tab.
- `js/docs.js` and `js/store.js` define the saved objects and their ordering. A restored chat can load messages lazily. Give the application a chance to finish loading them.

Atlas positions native views. The Relay dock positions elements inside one of those views. A generated document containing executable user content is different from a tab displaying known UI components. GENODE-046 assigns that program to an isolated execution context.

## 4. Contracts for the port

The table names the relevant calls in the original source. Inspect their callers before choosing a shape for the response. Return actual failures to Relay so its error handling can keep an unsent prompt available.

| Call | Meaning and implementation owner |
| --- | --- |
| `claude.use(name)` | Resolve one supported page capability or indicate its absence |
| `user.id()` and `user.me()` | Select the local workspace identity and level |
| `db.doc(path)` and `db.collection(path)` | Read and update the saved records through the private service |
| `agent.limits()` | Discover currently offered models, including available reasoning levels |
| `agent.open(key, options)` | Start or reattach to a named conversation |
| `session.on(handler)` | Observe progress, return a way to stop listening |
| `session.send(prompt, options)` | Drive generation with the selected context and cancellation signal |
| `window.relayCall(target, payload)` | Guest request carrying a bounded JSON operation |
| `genode.onstate(topic, text)` | Deliver a native response or change signal inside the original document |

The integration files live in `repos/gems/experiments/workspace/studio/relay`. The page bridge supplies these objects before boot. The service in that directory receives requests through `fleet/worker.js`. The guest-side manager in `fleet/manager.js` authenticates executing worker identities using Report session labels. The host inference client is the only part of this experiment that needs provider-specific libraries.

## 5. A diagnostic sequence for a new contributor

A working host browser and a working Genode window answer different questions. The former has a normal URL loader, standard browser tasks and device services. The embedded Blink application has the particular hooks implemented in `blink/renderer/document.cc`. Run the same interaction in both environments.

1. Run `node --test apps/relay/test/core.test.js` from Slop. A baseline run on Node 24.18.0 passed using the recorded Pi and fake streams. This test does not open a network connection.
2. Use deterministic model events to produce known text and one complete tool call. Check the result in both the transcript and the inspector. Exercise Ask, declining a request and read-only behavior separately.
3. Run real requests against Bling and LunaRoute when available. Record the returned model ID and completion evidence. An entry in the picker does not prove a functioning provider.
4. Create a document and a second chat. Wait for saved records, close the worker, start it and open the same objects. Repeat after shutting down the VM with its writable overlay retained.
5. Check a narrow and a wide layout for inaccessible controls. Capture the original window and record which model and transport produced the frame.

The simplest testing alternative is a screenshot of an empty page. It tests parsing and paint but says nothing about action routing or recovery. A fixture can reproduce partial events exactly. A live provider may use a different sequence, so keep the two results distinct.

## Later

- Multi-person sharing requires the Slop identity and sharing policy model.
- Full browser navigation and third-party origins require the browser host.
- A provider running entirely on bare metal requires a native inference transport independent of the development machine.
