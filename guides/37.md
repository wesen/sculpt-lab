---
Title: Intern guide to Fleet application lifecycle and supervision
Ticket: GENODE-037
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/manager.js
      Note: Primary implementation
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/policy.js
      Note: Capacity and package validation
ExternalSources: []
Summary: Fleet application lifecycle and supervision
LastUpdated: 2026-12-18T21:33:16.894477659-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to Fleet application lifecycle and supervision

## 1. The problem a supervisor solves

Consider two installed packages. Notebook imports the method `indexer.index`. Indexer exports that method. The operator selects Notebook after a reboot. Both packages are on disk and neither has a process yet. A correct launch must turn a declaration of intent into a running provider and a running caller. A second test terminates the provider without asking the manager to stop it. The user still wants Notebook to run. How should the manager respond?

Fleet already manages deliberate starts, stops, restarts and live release changes. A supervisor adds a policy for the difference between the requested state and the observed state. It tracks which program was expected to be alive, recognizes a matching exit, and decides whether another start is appropriate. Its decisions affect real capability routes and real processes. Test it with an actual child exit as well as a simulated report.

This guide covers trusted locally built packages with the existing manifest alphabet, typed exports, declared imports and a finite acyclic set of startup dependencies. The user controls installation from the private operator or the trusted Atlas desktop. Database access, network access and graphical windows are explicit declarations. There is no multi-user identity system in the guest.

## 2. Three registries and two lifetimes

A package is the serialized output of the Studio build. It contains an ID, title, release version, a service factory, optional view assets and schema, and a declaration of the capabilities it needs. The operator holds the authority to submit code. A browser reaching the public HTTP listener is a different principal. Keep every package command on the trusted path.

```text
developer machine                    Sculpt
studio stage DIRECTORY -----> candidate map (volatile)
                                     |
                 Atlas review -------+ approve
                                     v
                              installed catalog ----> SQLite
                                     |
                                  launch plan
                                     v
                           running instances by ID
                                     |
                                config ROM
                                     v
                               Genode init
                                     |
                          child report with version
                                     v
                        supervised exit decision
```

A package can be waiting for approval, installed and stopped, or active. The installed version identifies the release selected by the developer. The worker epoch identifies one execution of that release. A reload can advance a release while retaining a process. A restart can advance an epoch while retaining a release. An exit report from the old epoch can arrive after the replacement has started. A restart decision based on the application name alone would incorrectly terminate the replacement.

The existing deployment supports a second child with a suffix of `_ui`. The pair shares the same lifecycle version in the generated init configuration. The native window and service are separate children, so their exits can appear independently. Detect both names and retire the pair once.

### Reading the existing evidence

The GENODE-035 transcript showed Indexer starting with child ID 1 and returning as ID 13 after a deliberate restart. Its package remained version 1. The actual report contains a version field that corresponds to the manager's launch epoch. Inspect `repos/os/src/lib/sandbox/child.cc` near the code that emits the child name, version and numeric ID. It emits an `exited` attribute when the child reports an exit value. Read this before choosing a polling heuristic. An empty or delayed report is not sufficient evidence of termination.

## 3. Installation and permission review

The existing CLI has two useful operations. Install inserts a new package in the catalog. Reload checks a compatible replacement, prepares it in the worker, updates the catalog and activates the new code. Stage already transports a candidate for an installed package. Extend staging to a previously unseen identity so the desktop can inspect the request before committing the first installation.

```text
on stage(package)
    validate fields, service syntax and declared exports
    evaluate a one-package graph and the transport envelope
    if an existing installation is being replaced
        apply the current compatibility check
    retain candidate for review

on approve(id, selected_version)
    find the staged candidate selected by the operator
    verify its current identity and version
    run the normal install or replacement transaction
    remove the accepted candidate from the pending list
```

The approval surface should expose at least the title, ID, version, requested database, window, network access, memory and capability allowances, and the names of imported methods. The operator must be able to decline a candidate. A proposal is still volatile until approval. Avoid running the candidate factory in the manager merely to display the list. Compiling a function to check syntax and invoking that function are different actions.

There is a simpler alternative. Every package could be installed directly from the trusted CLI. Retain that existing administrative operation because the replay scripts use it. The staged route adds a human review point to the desktop. Both use the same installation transaction. The current compatibility check intentionally excludes an increase in an existing package's authority during a normal reload.

### Removing a package

Treat removal of the installed release separately from destruction of its application data. An application may be stopped while an installed consumer still names it. Identify those consumers before an uninstall and provide their names to the operator. Check the active set and the dependency declarations. Leave application databases available for reinstallation. Deleting private records requires a distinct user decision that this ticket does not request.

## 4. Constructing the startup plan

An import has the form `provider.method`. Name resolution verifies the provider's installation and the named export. Invocation still checks the caller's grant and the argument and result types. Each check answers a different question. A method can be installed but not yet callable. A live service can expose methods the caller has no authority to use.

```text
                web
               /   \
          tasks   notebook
                      |
                   indexer

one valid order: tasks, indexer, notebook, web
```

A recursive traversal with a visiting set and a completed set is sufficient for this graph. The completed set prevents two consumers from creating two instances of a shared provider. The visiting set identifies a cycle. A missing export is a planning problem and should be reported before publishing the graph.

```text
visit(package)
    if already ordered, return
    if visiting, report a dependency cycle
    mark visiting
    for each import in package
        resolve the installed provider and method
        visit(provider)
    move the package from visiting to ordered

launch(root)
    construct the plan and check total capacity
    for each missing provider in order
        start a fresh epoch
        wait for actual readiness before dependent startup
```

The ordinary worker requests a package, constructs the service, runs any required database schema and prepares its first snapshot. It then opens its receive operation. The manager observes that receive and records readiness. Testing only the presence of a child in the parent report misses the time spent preparing the application.

The manager's existing `catalogQueue` serializes catalog writes. It is important to keep reply delivery outside that queue. An operation that waits for a provider must allow that provider to make progress. Avoid repeated timed sleeps as a substitute for an explicit readiness observation. A provider that never becomes ready needs an administrative escape path.

Stop has a different meaning from uninstall. The preceding desktop deliberately stopped Indexer and allowed Notebook to save a pending revision. Preserve that useful operation. Startup ordering should not force a running consumer to disappear when its provider is deliberately stopped.

## 5. Supervision and identification

A supervised exit must correspond to a current instance. Derive the identity from the child report routed from nested init. Ignore retirement of an old version. When recovering a pair, clear old pending work before advertising an available replacement. A caller awaiting an interrupted job must not receive a reply from a different instance. Avoid resubmitting an interrupted database mutation automatically. The old worker may have committed it before exiting.

A simple restart policy permits one automatic replacement after a failure and requires an explicit operator decision if the replacement itself fails again. This bound is structural. It exercises recovery once while preventing a permanently broken package from requesting an unbounded sequence of fresh processes. Preserve a visible record of the event and the resulting state. A future policy could use measured uptime to reset a restart budget.

```text
on child state line with exited value
    identify package from service or view child name
    find the current running instance
    compare the reported version with its epoch
    if this was a requested retirement, do nothing
    if automatic recovery is available
        retire pending requests and start the new versioned pair
    otherwise
        record the failure for operator intervention
```

Use a controlled exit in a disposable guest to test the real report format. The test command belongs to the private operator. It must not be available through the public projection. Exercise a second failure, a manual restart and a deliberate stop. Trace the unrelated children to ensure that their IDs remain stable.

## 6. Source and API reference

Most paths below are relative to `repos/gems/experiments`. Begin with the manager and follow one dispatch through the worker before changing native code.

| File | Responsibility |
| --- | --- |
| `workspace/studio/studio` | Operator verbs and CLI argument shapes |
| `workspace/studio/deploy.py` | Build package and exchange framed JSON with the serial socket |
| `workspace/studio/fleet/policy.js` | Candidate validation, permissions and graph capacity |
| `workspace/studio/fleet/manager.js` | Installed and running maps, lifecycle, receive, dispatch and staged activation |
| `workspace/studio/fleet/worker.js` | Boot, initialization, prepare, activate and method delivery |
| `services/include/agent.h` | Native state-report interception and V8 host operation |
| `services/js/runtime.js` | Mapping native event names to JavaScript handlers |
| `desktop_shell/ui/main.tsx` | Package review and activity surface |
| `repos/os/src/lib/sandbox/child.cc` from the root | Emission of version, ID and exit information |

The existing `studio list`, `inspect ID`, `logs ID`, `profile ID`, `start ID` and `restart ID` operations give an independent view of the manager. Add administrative commands for uninstall, staged selection and controlled failure where required. Use the same command handler from the trusted desktop instead of implementing a second package catalog.

## 7. Acceptance laboratory

Use a dedicated test dependency and a caller with a single declared import in the host fixture. Omit the provider once, use an invalid method once, and form a two-node cycle. Those cases cover the distinct branches of the planner. Then exercise a real chain on the guest. Verify that the caller becomes useful without manually launching all its providers.

Capture a candidate on the Atlas review screen. Decline or approve it and query the catalog. Confirm a dependency blocks removal. Exercise exit recovery and compare the application epoch, release version, parent IDs and persisted state. Record exactly what happened if the native parent reports an exit in a different form than expected. Treat the trace as evidence of a controlled failure, not a claim of tolerance to arbitrary hardware or kernel faults.

## Later

- A hung process needs a liveness policy beyond observed termination.
- Signed packages require a trust store and a key lifecycle.
- Database deletion and schema migration require explicit data-management operations.
