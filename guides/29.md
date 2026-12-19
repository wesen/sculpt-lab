---
Title: Updating service code and user interfaces without rebuilding the guest
Ticket: GENODE-029
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/blink/src/app/blink_window/main.cc
      Note: Local renderer
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/js_services/build
      Note: Runtime packaging
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/agent.h
      Note: Native service boundary
ExternalSources: []
Summary: Updating service code and user interfaces without rebuilding the guest
LastUpdated: 2026-12-18T19:21:04.913906437-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-029 — Updating service code and user interfaces without rebuilding the guest

A developer should be able to change the code of a running application, see the new behavior in both views and keep the data already committed. The central problem is agreeing on which version owns a command while the replacement is in progress. Replacing an HTML string alone cannot update the service closure in another process.

## Scope and prerequisites

Begin with the Studio test image and persistent catalog from GENODE-028. The developer owns the source and uses a local tool to send a new version of the active package through the dedicated development channel. The new package may change service logic, React code, HTML and CSS. Use the same application identifier and a compatible schema. Persistent rows must remain associated with that identifier. A replacement can discard unsaved UI state and service-local counters. A new deployment is an explicit developer action.

The native Blink window contains a long-lived document. Its JavaScript API and input callbacks refer to that document's original main world. Replacing the entire native renderer would lose those bindings and complicate the test of whether hot reload really took place. Keep a permanent document root with a component for the selected package. Replace the package subtree, its trusted HTML and style content and the service instance. The Chrome page should observe the same replacement through the event stream. No browser navigation is needed.

```text
source tree        developer compiler          running supervisor
   |                      |                            |
   +-- edit ------------> build and check              |
                          |                            |
                          +-- complete package ------> prepare
                                                       |
                                               serialize with saves
                                                       |
                                              update catalog version
                                                       |
                                +----------------------+
                                v
                       committed generation
                        /                 \
                  native watch         browser stream
                       |                      |
                 remount view           remount view
```

## Three independent numbers

An application identifier selects a database. A package version identifies the supplied source. An instance number changes when a package is launched again even if the source version is unchanged. An observation generation changes on any successful state invalidation. Keep these distinctions visible in the diagnostic response. Comparing a database row number to a package version would confuse two independent lifetimes.

| Value | Changes when | Used by |
|---|---|---|
| Package version | The operator deploys new code | Catalog and status display |
| Instance identity | A new service is constructed | Stale command detection and React key |
| Observation generation | A write or a lifecycle event completes | Subscribers |

A view may receive an event while a previous snapshot is still travelling. Reuse the pending-refresh mechanism from 027. A serialized client can request another snapshot once the earlier one arrives. Keying the view by instance makes React drop an old draft when the replacement becomes current. Ordinary saves should keep the same component identity so the user can continue typing.

## Prepare a replacement

Run the normal package compiler over an application directory. A one-shot command is the smallest reliable way to exercise hot reload. A file watcher is useful when it invokes the same command and coalesces related edits. Avoid a second deployment implementation. Compile all relevant source files before contacting the guest. A broken TypeScript file is detected here by the compiler. Include the source diagnostic in the ticket and correct the file before the next send.

Trusted application source and user data have different origins. The developer module can construct a view. A task title is an ordinary string and must be rendered using React text children. Never insert user-supplied HTML into the package shell. Keep application source out of the ordinary browser mutation path. Inspect the resulting network snapshot and ensure that only resources needed to render the view are downloaded. The service implementation and database statements belong inside the guest.

```text
reload(candidate)
    verify that the installed identity matches
    prepare a fresh service factory for the new version
    check compatibility with the current schema
    serialize the change with ordinary commands
    persist the replacement package
    publish the new instance
    increment the change generation once

on snapshot with new instance
    load trusted view code and its style and HTML
    remount the package root with the new identity
    render data from the existing database
```

Do not attempt a live migration in this test. A general migration needs a schema version, a transaction boundary across application tables and a recovery protocol. The first exercise changes behavior with the schema held constant. Prefer a complete replacement over patching functions in an existing closure. A patch could leave listeners and captured state tied to previous code. Constructing a new instance makes the lifetime visible and gives restart and reload the same implementation path.

## Where to work

Use the common directory repos/gems/experiments in the source checkout. Each entry below identifies a concrete boundary to follow.

- workspace/studio contains the application package compiler and shared service and UI programs. The build emits JavaScript modules from TypeScript. Confirm that updates include both markup and CSS.
- services/js/runtime.js provides Promise settlement and the inbound request dispatcher. The supervisor from 028 receives the development message there through Agent::event.
- services/include/channel.h bounds the encoded object and associates each response with its request. Check the versioned package after JSON escaping.
- blink/renderer/document.cc at blink_state checks that the callback is a function created in the original main world. The update should leave that check unchanged.
- blink/src/app/blink_window/main.cc owns the native GUI surface. Compare its startup log before and after the replacement.
- GENODE-028/scripts contains the deployment and lifecycle replay. Add a separate 029 replay that records browser navigation, document identity and the host image hash.

## Make the result falsifiable

A screenshot of a new title could come from a new VM. Keep independent evidence for each claim. Start a browser session and give the document a test-only identity. Capture the old HTML, computed style and a method result. Insert a row that will be checked after reload. Submit a deliberately broken build and verify that the tool reports the compiler diagnostic. Then publish a valid revision with visibly new HTML, a new CSS value and a changed service response. Wait for the UI to update without calling page.reload. Check the same document identity, the new method result, the old row and the new incarnation. Capture the native view as well.

Hash the read-only backing image and the native ELF files before and after the development cycle. Include the QEMU session identity and the count of startup messages. Use a separate cold boot only after the live change has been demonstrated. Verify that the catalog selected the new version and the same durable database. Measure the interval from deployment to visible update on a single host clock. A single run documents latency for that setup. It does not establish a percentile distribution.

## Later

- Live preservation of unsaved drafts needs explicit state transfer between application versions.
- Browser debugging protocols and source-map inspection can be added after basic delivery and lifetime behavior are stable.
