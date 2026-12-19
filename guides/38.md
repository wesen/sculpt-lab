---
Title: Intern guide to An in-guest JavaScript development workstation
Ticket: GENODE-038
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/apps/console/view.tsx
      Note: Primary implementation
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/policy.js
      Note: Capacity and package validation
ExternalSources: []
Summary: An in-guest JavaScript development workstation
LastUpdated: 2026-12-18T21:33:42.131616302-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to An in-guest JavaScript development workstation

## 1. Development inside a running desktop

Open the developer console. Write a JavaScript service with an integer in memory, a snapshot function and an increment action. Write a view that displays the integer and a button. Select Run. The expected result is a new program with a separate service process, a separate Blink window and its own entry in the desktop launcher. Change the amount added by the action and run the project again. This time the program should update in its existing processes.

This experiment starts from GENODE-035. Its console can activate a compatible package, but a Linux process still reads a directory, runs esbuild and transports the resulting code through a serial socket. The new path must work after the guest has booted with the editor installed even if the host never sends another package. A host test can observe the results. It must not secretly perform the compilation or release step under test.

The supported input is trusted JavaScript entered by the local developer. A project has a short valid application name, service factory source and view factory source. It uses the existing Studio worker and React rendering contract. Write plain ECMAScript expressions or function bodies in the syntax shown by the editor. TypeScript, JSX transformation, Node modules and package registry resolution are separate tasks. A package for a new program has a fixed minimum set of privileges. A user-authored program cannot replace a system application by choosing its name.

## 2. Where code executes

The editor itself has two processes. A Blink document owns the form controls and local drafts. The Console worker owns the interaction with Fleet and any durable source records. Sending an action transmits strings. It does not transmit a JavaScript function object that remains connected to the original heap.

```text
Developer types JavaScript into Console
        |
        | action carrying source text
        v
Console service in standalone V8
        | compile syntax and construct release
        | trusted development operation
        v
Fleet manager ---- installed package database
        |
        +--- new project ---> generated init configuration
        |                       |                 |
        |                   new V8 worker     new Blink client
        |
        +--- existing project ---> prepare, persist, activate
```

The eventual program runs in two more processes. One evaluates the service factory in a standalone V8 context. The other evaluates the view factory in Blink's JavaScript context with the project's React dependency supplied by the shared Studio client. They use the same ECMAScript language but have different globals. The service has the granted API. The view has DOM access, React and its own local state. The view requests an operation using the supplied action function and renders the next snapshot.

### Follow the existing compiler output

The host compiler is in `repos/gems/experiments/workspace/studio/build.mjs`. Locate the IIFE output and the final return statement. The consumer in `fleet/worker.js` evaluates the stored source with the Function constructor to obtain a function, then calls that function with the service API. The client uses the same pattern with React supplied as an argument. For a plain JavaScript project, the consumer already has the needed compiler.

A small host probe created a function whose body returned an API factory. Calling the factory with a title produced a service whose snapshot returned “Hello”. This demonstrates the required evaluation shape. The actual guest must still prove that the generated package reaches both of the intended V8 contexts.

## 3. A minimal program

The following JavaScript illustrates the source format. Each editor supplies a function body that returns a factory or component. The exact starter project should appear directly in the application so the first run needs no copied host file.

```js
return function createService(api) {
  let value = 0
  return {
    methods: {},
    snapshot: async () => ({ value }),
    actions: {
      increment: async () => { value += 1 }
    }
  }
}
```

The service object owns the number. The view receives a serializable snapshot. It does not have a reference to the closure containing the number. With no private database the value is local to this service instance and may reset on replacement or restart. That is useful in a test because it makes state lifetime visible.

```js
return function View({ state, act, busy }) {
  return React.createElement('section', null,
    React.createElement('h1', null, String(state.value)),
    React.createElement('button', {
      disabled: busy,
      onClick: () => act('increment')
    }, 'Increment'))
}
```

React's element-construction API avoids a second source transformation. The simplest alternative would be to run the code directly inside Console and display a preview there. That would put program execution in the developer application's authority and would bypass process creation. Here the Run operation must enter the real packaging and lifecycle path.

A second alternative is to port the full host TypeScript and JSX pipeline before showing a working editor. That would add source resolution, a filesystem dependency, a compiler bundle and another supply path. For plain JavaScript the VM already accepts the exact language needed. Preserve the host tool for rich projects and keep the in-guest compiler small by targeting the existing execution format.

## 4. Packaging and authority

A real application package includes more than two source strings. It needs the identity used by the catalog, a monotonically increasing release number, a window request, a service quota, network and storage declarations, imports and exports, and the view assets expected by Studio. Place construction at a trusted boundary, reuse `check` and `graph`, and keep developer projects in a reserved namespace. The developer UI should receive a release description, not access to the manager's complete internal tables.

```text
run(project)
    validate the project name and source size
    compile service and view bodies for syntax diagnostics
    derive the application identity within the development namespace
    determine the next release from the installed catalog
    construct a trusted minimal manifest
    check manifest, transport capacity and new process budget
    if new
        install and start the project
    otherwise
        use the existing compatible reload operation
    display the release identity and runtime messages
```

The service cannot import methods unless its manifest declares them. A development project should start with an empty import list and without networking. The editor has additional authority to submit the project. Verify the Console identity through the existing native control-session label and the worker epoch before allowing this operation. The public Web worker has no reason to participate. Avoid exposing generic evaluation or arbitrary management commands over HTTP.

Syntax checking is different from executing the code. The Function constructor parses a body. Calling the resulting function can run arbitrary statements. The manager should only validate and construct packages. Let the newly created worker run the developer service and let its associated browser run the view. The trusted local developer assumption still matters. A valid loop can run indefinitely, a factory can throw, and an application can create data too large for its transport.

### Message budgets

The native Report session has a 65,536-byte buffer. A JavaScript string length measures UTF-16 code units. The transport consumes serialized UTF-8 bytes, and the source can be escaped more than once as it moves through the catalog operation. Check the final encoded envelope at the actual boundary. Include space for metadata and the view snapshot. Reject a project that cannot fit in this transport rather than silently truncating the program. A fixed-size program consisting only of ASCII is insufficient to test this limit.

The previous desktop admitted five windows. A sixth window requires a fresh capacity calculation in the policy generator. The guest may also have additional headless services from GENODE-040. Compare the generated assignments with the parent's RAM and capability allowance. Measure the running children and retain the raw report. An idle application's memory reading cannot be used as its maximum safe allocation.

## 5. The development loop

The useful sequence is edit, check, run, inspect and revise. The console already has a service list and a release selector. Add an editor surface with service and view source, a visible project identity, a run control and a diagnostics area. Preserve unfinished source while switching between the editor and runtime inspection. Persist the source for an accepted project so a newly booted developer can reopen it. The active package itself is a possible source record when the source is stored verbatim.

A usable inspection path shows the worker epoch and version, recent logs, completion counts and errors. Direct the developer to the selected project after a successful run. Show which source failed to compile. The diagnostic for a bad service should be distinguishable from a failed manager operation. A console that only reports “Run failed” forces the user back to the host.

Use an existing snapshot or the service's own explicit log calls for a first debugging session. For example, include a message when the increment operation changes its value. An operator can then compare the event sequence with the rendered number and the selected service identity. An interactive machine-code debugger and a browser DevTools port would solve different problems.

## 6. Read the implementation in order

All paths in this table are relative to `repos/gems/experiments`.

| File | Interface or question |
| --- | --- |
| `workspace/studio/apps/console/view.tsx` | Where are editor fields retained during a refresh? |
| `workspace/studio/apps/console/service.ts` | Which action validates, packages and submits a project? |
| `workspace/studio/api.ts` | What does a privileged operator receive from the worker? |
| `workspace/studio/fleet/worker.js` | How does the service obtain its restricted control operations? |
| `workspace/studio/fleet/manager.js` | Which identities can create projects and select existing releases? |
| `workspace/studio/fleet/policy.js` | How are syntax, resources and permission compatibility checked? |
| `workspace/studio/client.tsx` | How does a snapshot provide a new view without reloading the browser executable? |
| `services/include/channel.h` | How many bytes can a request occupy? |
| `desktop_shell/ui/main.tsx` | How does the new window enter the dock? |

## 7. Acceptance sequence

Start the existing desktop with Console installed. Use the guest UI to create a small interactive application. The host may generate keyboard and mouse events through QEMU and read the operator socket for assertions. Record whether the host compiled any code after the experiment began.

1. Capture the initial child set. Compile a deliberately malformed body and check that a diagnostic identifies the source. Inspect the package list.
2. Run the starter project. Verify that a new worker and renderer appear and that pressing the button changes the displayed value. Read the project's log from Console.
3. Change the increment from one to five. Run the edited project and check the higher package version, the new behavior and the same pair of process IDs.
4. Reopen the saved project. Compare the restored source with the submitted text. Compare the before and after child reports with the manager's application state.
5. Check that the project cannot claim an existing system identity or obtain a network grant through a source field.

Save full frames of the editor, diagnostics and running application. A syntax-only test cannot establish that actual application creation works inside Sculpt. Conversely, a successful screenshot alone cannot establish that a host compiler was absent. Record the exact action sequence and its transport alongside the images.

## Later

- Multi-file TypeScript and JSX projects require a resolver and a guest compiler.
- Breakpoints and stepping require a separate debugger transport and pause policy.
- Execution of untrusted third-party code requires a narrower authority model and resource enforcement.
