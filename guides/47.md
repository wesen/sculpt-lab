---
Title: Intern guide to A programmable desktop with reviewed deployments
Ticket: GENODE-047
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/desktop_shell/ui/main.tsx
      Note: Review connection
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/apps/monitor/service.ts
      Note: Observation
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/manager.js
      Note: Staging and launch
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/agent.js
      Note: Tool mode checks
ExternalSources: []
Summary: A programmable desktop with reviewed deployments
LastUpdated: 2026-12-19T13:37:11.729032677-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to A programmable desktop with reviewed deployments

## 1. A concrete task for an agent

Ask Relay to build a system dashboard. Specify three observations in the request. The dashboard should show running applications, memory attributed to each child and the number of calls handled by each application. After the person reviews the proposal, the program should appear in Atlas, launch in its own window and remain available after a cold boot. This task tests whether a conversation can cause a persistent, useful change outside its own document.

The user of this experiment is the operator of one development desktop. The inputs are requests to a fixed list of system operations, plus dashboard descriptions containing a display name and supported metrics. Generated HTML that needs to execute as a general program belongs in the isolated preview service of GENODE-046. The durable installer supports a smaller, declarative class of dashboards. Its reviewed package contains the trusted code to interpret the selected metrics. It never needs to execute a model-provided installer inside the manager.

Read the following terms before tracing the request.

- A **tool** has a name, a JSON argument schema and a local implementation. The model selects it by name and proposes arguments.
- A **grant** describes what a particular application can request. A route determines which native service receives a session.
- A **candidate** is a package waiting for review. The installed catalog and the running graph are distinct. Approving installation does not require the program to start immediately.
- A **snapshot** here is an observation returned by a service. It does not give the recipient ownership of the observed service.

## 2. Follow the authority from the model to the provider

Relay already has a table of tools. The page converts descriptions into the schemas passed to the provider. The function handling a returned tool call checks the chat mode, creates a card, runs the selected local implementation, and returns the result to the agent session. Use that path for operating system operations. Adding a second command parser for text enclosed in code fences would bypass Ask and Read-only semantics.

```text
model proposes a tool with structured arguments
                 |
     Relay tool card and mode decision
                 |
      Relay service in standalone V8
                 |
    Fleet checks caller and named import
       /         |          |         \
    Files     Notebook    Tasks     Monitor
                 |
     bounded data returned to the page
```

The arrows represent operations on different objects. The model's tool list tells the model which requests exist. The Relay worker decides which arguments have an implementation. Fleet derives the sender from the Report label and current execution epoch. It checks a declared import and the provider's exported signature before dispatching a job. A fabricated tool name must never turn into an unrestricted RPC.

Start with the existing exported operations. A useful initial set is reading application counts, listing the guest Documents directory, sampling running processes and proposing a dashboard. If a mutation is offered, preserve the actual provider's validation rules and put the operation through Relay's write check. The operator must be able to see which app and which action a request will affect.

| Provider and method | Argument | Returned data and interpretation |
| --- | --- | --- |
| `monitor.sample` | null | Serialized Fleet observation with child report and broker profiles |
| `tasks.summary` | null | Serialized task totals and completion count |
| `notebook.summary` | null | Document totals and pending index count |
| `files.list` | Guest directory string | Directory metadata for names in the visible namespace |
| Atlas review | Candidate identity and version | The operator chooses to install or decline |

A direct call to arbitrary SQL would be simpler to implement for one spreadsheet. It would give Relay knowledge of each provider's internal schema and more access than it needs for a count. The exported methods are already part of the operational interface. An absent provider should be visible to the caller. Do not invent an empty sample.

## 3. Turn the description into a package

The proposal crosses a trust boundary even when the operator typed the original prompt. The model and the operator can describe different intentions. Use an allowlisted identifier, a bounded display title and explicit metrics. Build the selected UI from known rendering code. Treat labels and metric names as data. Avoid interpolating a title into executable JavaScript or native init markup.

The existing Fleet planner can check that a window, worker and declared providers fit the parent's remaining quotas. In the preceding experiment a service requested 64 MiB and 1,024 capabilities and a window requested 704 MiB and 2,048 capabilities. Nine workers and six windows consumed the full assignable capability budget. Use the planner rather than assuming the seventh window can always be created. For this experiment start only the providers the new program requires, and stop a preview before adding another graphical child if necessary.

```text
propose_dashboard(description)
    require Relay as the current requesting application
    validate the title, requested metrics and reserved naming policy
    construct an immutable proposal using the dashboard implementation
    declare only the Monitor import and the normal window resources
    validate the package and submit it for review
    return the proposed ID and version

operator accepts in Atlas
    match the selected candidate against the current proposal
    install it through the ordinary catalog transaction
    start it through the existing dependency planner when requested
    read monitor.sample again on refresh
```

Relay may request a proposal. The desktop obtains the proposal through a connection to the manager labeled for the trusted shell. Opening an additional dialog inside Relay alone would leave both sides of the decision inside the same application. Reuse Atlas review so the application requesting installation cannot also authorize it. A declined proposal must not become an installed package.

### Interpreting the dashboard

A child row in the nested init report contains a name, a child ID, resource information and a version. The service row and the corresponding window row are separate entries. The version here identifies an execution requested by Fleet. It can differ from the package version shown in the application catalog.

Read used memory separately from assigned memory. The amount of memory assigned is a budget. Reporting it as bytes already consumed makes a six-window system look much larger than the resource observations support. The call profile counts broker jobs. A GUI click, a direct read from Records or a kernel message may never pass through this broker. Label the counter accordingly and avoid implying that it covers every IPC event.

## 4. Files to read and implementation order

All paths in the first four rows are relative to `repos/gems/experiments` in Genode. The last two use the Slop checkout.

| Path | Why it matters |
| --- | --- |
| `workspace/studio/fleet/manager.js` | Source labels, permission checks, observation, staging, apply and lifecycle |
| `workspace/studio/fleet/policy.js` | Identifier grammar, flat RPC types, graph generation and admission |
| `workspace/studio/apps/monitor` | How to interpret the init report and obtain a current sample |
| `desktop_shell/ui/main.tsx` | Trusted Review, Install, Decline, Start and workspace controls |
| `apps/relay/js/core.js` | Tool descriptions and reducer |
| `apps/relay/js/agent.js` and `tools.js` | Tool dispatch, approval and returning results |

Read one ordinary method call before adding the agent request. Implement a test in which the service reads a summary using the same grant the real package will receive. Then generate a proposal, inspect it without applying it and exercise decline. A fresh proposal should pass through the ordinary Atlas installation screen. Use a dedicated namespace so a model cannot claim Console, the vault, Relay or another installed program.

### Test the evidence at each boundary

1. Compare what the page advertises with the actual allowed methods. Exercise an operation outside the list in the host fixture and observe rejection at the broker or local dispatch boundary.
2. Exercise the Read-only and Ask decisions on a write. A refused request must not reach the candidate queue.
3. Collect the provider's actual sample, including at least one application with separate worker and window rows. Compare the program's display with the provider data.
4. Open the proposed application in the Atlas review panel. Capture the title, version and grants. Verify both decline and installation in separate decisions.
5. Launch the approved program. Check its worker and view IDs and change the observed workload. A second sample must read live data rather than replaying the first observation.
6. Shut down the guest and reopen the same overlay. Confirm catalog persistence independently of automatic launch and inspect a new sample.

The actual assistant might choose another sequence of tools on a repeat run. Use a recorded or deterministic tool request for regression testing and identify the live model separately. A manually sent command to Fleet proves that the installer works, but does not exercise the Relay tool path.

## Later

- General third-party installations need a software trust policy beyond the reviewed dashboard type.
- Sharing an installed dashboard between users requires an owner and per-user grants.
- Whole-system IPC accounting requires trace events outside the application broker.
