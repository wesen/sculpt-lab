---
Title: Intern guide to Atlas desktop and session restoration
Ticket: GENODE-036
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/desktop_shell/ui/main.tsx
      Note: Primary implementation
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/policy.js
      Note: Capacity and package validation
ExternalSources: []
Summary: Atlas desktop and session restoration
LastUpdated: 2026-12-18T21:33:02.397945893-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to Atlas desktop and session restoration

## The first desktop interaction

A new user opens Atlas and searches for Tasks. Tasks was installed yesterday, but its two processes have not started since the machine booted. The launcher should still list it. Selecting the entry must start its service and open its window. Selecting it a second time should focus the existing window. If the user moves the window, chooses a desktop appearance and saves the workspace, another boot should reconstruct that choice.

This exercise separates three independent kinds of state. A package can exist on disk. A running program can have a live service connection. A window can be visible, obscured or minimized. The old launcher could enumerate windows already registered with Atlas. Its data source could never enumerate an installed program that had no window.

### The starting evidence

GENODE-035 at Genode revision `cf19161` ran seven V8 workers and five Blink clients in a two-vCPU base-hw guest. Its initial report recorded 940.39 MiB charged to these twelve children. A second VM process read the installed packages from the same writable disk. The replay still called start once per application. Its code lives in the preceding ticket's `scripts/05-replay.py`. Use that experiment as the control.

The supported desktop here is the trusted local developer's Fleet deployment at 1920 by 1080. Each graphical Fleet package has one window. Headless services have no window. The session describes the applications the operator selected for restoration and the placement and visibility of their windows. Documents remain the responsibility of each application. A single named user does not need a login database to save this layout.

## Components and authority

Sculpt supplies an outer runtime. The existing `manager` process runs JavaScript in standalone V8 and owns the installed package catalog. A second instance of Genode init reads a configuration that this manager publishes. A change to that configuration starts or removes the actual application children. Atlas has a native shell program and a trusted local HTML document rendered by Blink. It manages window placement through a Gui connection with the desktop role.

```text
Keyboard or pointer
        |
        v
Atlas document (React, Redux) ------> native scene validation
        |                                      |
        | desktop command                      v
        v                              Gui view associations
Report client in shell
        | label assigned by route
        v
Fleet manager ---- SQL via Records ---- app-_studio.db
        |
        | configuration ROM
        v
nested init --------> tasks + tasks_ui
                             |
                             +---- Gui ----> window registry ----> Atlas
```

A Report session is a shared dataspace with a submission and an optional reply notification. The existing `Channel::Client` owns this transport. It permits one outstanding operation. The manager gets an identity from the label attached to that session. Do not trust an identity field supplied by the requesting document. The trusted shell gets its own route. It may issue desktop operations. No normal application should be able to construct that label merely by passing a string to a method.

The host has a separate operator connection over QEMU's private serial socket. Routing ordinary GUI actions out through the host CLI would be straightforward in a test fixture. It would leave the desktop unable to launch programs on a machine without a host. Use the same manager logic through a direct Genode connection instead. The older native scene and resize messages still belong to the window manager. Keep those messages on their existing path.

## Data model

Choose application IDs as persistence keys. The previous Tasks service and renderer had child IDs 2 and 3 during one parent lifetime. The shell could assign the Tasks window a different number. A new parent can reuse either number for a different program. A saved reference to `tasks` can be resolved against today's installed catalog and then matched to the window whose native label is `fleet/tasks`.

A logical saved record can be described without the transient child handles.

```json
{
  "restore": true,
  "theme": "sage",
  "apps": ["indexer", "tasks", "notebook"],
  "layout": [
    {"id":"tasks","x":148,"y":139,"hidden":false},
    {"id":"notebook","x":972,"y":173,"hidden":false}
  ]
}
```

The concrete representation may combine the settings into one JSON value. Use the existing manager database connection and one row for the current desktop. A local SQLite probe inserted a JSON record using INSERT ON CONFLICT DO UPDATE and read the saved application order through RETURNING. The actual guest path still needs a reboot test. Writing one record for each mouse movement would create repeated SQLite work inside an interactive drag. Save the complete arrangement at an explicit session boundary and label that operation clearly. Settings should make it possible to turn automatic restoration off.

### A normal launch

1. Read the installed programs and current running states from the manager. Use the title and permanent ID for search. A running headless service needs a status and a lifecycle control, but it does not need a dock entry for an imaginary window.
2. If Atlas already has the window, activate it locally. The existing reducer moves the selected entry to the end of the stack and clears its hidden flag.
3. If the package is stopped, submit a start operation. The reply indicates the manager's decision. Wait for the window registry to supply a live handle before publishing geometry.
4. Apply the saved placement when the handle arrives. Keep the title bar reachable and preserve Atlas's existing bounds checks. Match each saved ID at most once on a registry update.
5. Expose the result in the activity center. Include the application name and the change that occurred. Keep the dock, settings and management controls visually distinct from the application content.

```text
activate_or_launch(id)
    if a matching live window exists
        activate its current handle
    else if catalog shows stopped
        send a start request for id

receive_window_registry(list)
    remove retired handles
    for each newly registered application
        look up the saved position by application ID
        choose a reachable position on this screen
    publish ordered chrome and client rectangles
```

### Restoring a session

When the manager starts, read the complete catalog before resolving saved IDs. Services such as Web may call another provider during their own startup. GENODE-037 describes the ordering rule. Startup commands and the callbacks that make a worker ready cannot wait behind the same unresolved promise. Otherwise the first application waiting for readiness can block the event that would make it ready.

An important race exists even when every component starts successfully. The first desktop snapshot and the first registry report can arrive in either order. The renderer must reconcile the initial layout in both orders. Subsequent refreshes of the activity center must not repeatedly undo an unsaved drag. A fresh shell should load saved geometry once and leave present interaction to the user.

## User interface and implementation map

Retain the Atlas top strip as the running application dock. Its buttons already support activation and minimization. The new launcher should list both active and inactive packages, expose status in words and accept keyboard input. A dedicated settings surface should show appearance, session restoration and the save operation together. Place install review and activity history where a user can distinguish an application that is ready to install from one that is already running.

The application list and notification history come from the manager. The geometry comes from Atlas. A small, dedicated action in the shell is preferable to a second window-management application with a duplicate window registry. GENODE-037 supplies the staged package review operation, including declared permissions.

| Location in the Genode tree | API or behavior to inspect |
| --- | --- |
| `repos/gems/sculpt/option/atlas_wm` | Shell session routing and the layouter |
| `repos/gems/sculpt/deploy/fleet` | Location of manager, records and nested init |
| `repos/gems/experiments/desktop_shell/ui/main.tsx` | Redux slice, activation, registry, keyboard and scene production |
| `repos/gems/experiments/desktop_shell/ui/workspace.css` | Header heights, active state, task strip, component inspector |
| `repos/gems/experiments/desktop_shell/src/app/desktop_shell/main.cc` | Blink request callback, trusted native labels, present and flush |
| `repos/gems/experiments/services/include/channel.h` | Client::send, response signal, lifetime of the shared buffer |
| `repos/gems/experiments/workspace/studio/fleet/manager.js` | restore, describe, lifecycle, broker and catalog serialization |
| `repos/gems/experiments/workspace/build.mjs` | Shell HTML bundling and the Fleet build flag |

The implementation contract should cover a desktop snapshot, lifecycle commands for installed IDs, save and restore preferences, and review of a staged candidate. The native path can distinguish a JSON desktop request from an existing HID resize request at the callback, before constructing a Genode Node. Dispatch the JSON only on the desktop channel. Return the response as a separate Blink event. Parse the application data as JSON and render labels as text.

## Laboratory procedure

Use the prepared Genode source checkout. The shell UI already has React, Redux Toolkit, TypeScript and a Playwright fixture. The shared shell build has different entry modes. Compile the Fleet document from the shell UI directory before staging the runtime. The native shell link uses the existing source-built Blink document archive.

```sh
cd repos/gems/experiments/desktop_shell/ui
pnpm run check
node ../../workspace/build.mjs Fleet
```

Use the GENODE-019 relink script for native changes. Check the generated HID and stage the new shell before packing the Fleet profile. The preceding experiment caught a stale Blink binary during disk readback. A successful frontend build alone supplies no evidence about which executable or HTML reached the disk.

Run a fixture with a stopped package, a live window and a headless service. Verify the search results, activation, minimize and appearance controls. Save a moved window, provide a new handle for the same application and inspect the emitted scene. Then repeat on base-hw. Capture the real launcher, a saved arrangement, and the recovered desktop without sending start commands. Correlate the saved IDs with the native window registry and the catalog returned over the private socket. Record any intentional difference between hidden, stopped and removed applications.

## Later

- Multiple physical monitors need an output identity and geometry policy.
- Per-user session separation requires distinct authenticated owners.
- Application-specific unsaved text needs its own recovery mechanism.
