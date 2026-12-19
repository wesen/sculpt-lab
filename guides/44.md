---
Title: Intern guide to Streaming agent sessions with LunaRoute and Bling
Ticket: GENODE-044
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/services/include/channel.h
      Note: Native transport bounds
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/agent.js
      Note: Session opening, cancellation and tool declarations
    - Path: abs:///home/manuel/code/wesen/slop-computer/apps/relay/js/core.js
      Note: Session keys and event reducer
    - Path: abs:///home/manuel/code/wesen/slop-computer/pkg/llm/gepp/backend.go
      Note: Provider policy and LunaRoute metadata
ExternalSources: []
Summary: Follow a Relay message from its browser through a Genode worker to the host Pi SDK and back.
LastUpdated: 2026-12-19T13:35:56.364852136-05:00
WhatFor: ""
WhenToUse: ""
---

# Intern guide to streaming agent sessions with LunaRoute and Bling

## 1. Follow a conversation

Open Relay in a guest window. Ask the model for a table with a widget. A successful run can contain an explanation, a call to `show_widget`, the widget itself and a final sentence. To produce that sequence, a model service has to accept the prompt, report progress, identify which function to call and wait for the result. The function lives in the guest document. When it finishes, a second inference can use the result. One user action has initiated two model requests in two different execution contexts.

The host in this guide is the Linux computer running QEMU. The guest is Sculpt on Genode base-hw. The provider is a model service reachable by the host. Bling runs Qwen4. LunaRoute exposes several models. The **session** retains the conversation associated with a chat and model choice. A **run** is the work caused by one submitted message. A **round** is one provider call within a run. These distinctions are useful when you ask whether cancelling the current answer should delete earlier replies.

The supported input is a trusted, single-user Relay page running under the laboratory desktop, using its existing tools and ordinary chat, image, context and model options. The host owns model selection and provider access. It may be configured to use Pi's installed client after operator approval. The guest can choose a model advertised by the host. It cannot supply arbitrary network addresses or host commands. The deterministic fixture exercises the same event path without making model requests. It must identify its synthetic results so a screenshot cannot be mistaken for a provider test.

This ticket supplies the browser's agent capability and the host-side inference process. GENODE-042 packages the page. GENODE-043 persists its workspace. GENODE-045 integrates the page and user interaction. GENODE-046 owns generated applications and computation. GENODE-047 controls changes to the desktop. We will use one existing IPC route across these boundaries.

## 2. What already exists

Slop Computer's page API separates the code that asks a question from the mechanism that sends it. In `apps/relay/js/boot.js`, look for the call to `claude.use('agent')` as part of the capability list. Read `apps/relay/js/agent.js` next. It obtains a catalog, constructs an application-defined session key, registers functions and attaches an event listener. It uses an AbortSignal to stop a message. The function that generates a widget or asks the human for permission already belongs to Relay.

In the browser version, `web/runtime/src/agent.ts` imports a chat client and a transport that knows how to reach Slop's HTTP endpoints. Its lifetime concerns include a view grant, the associated HTTP stream and the server's chat timeline. Sculpt's local document has a Report connection to a worker. The browser cannot assume a normal site origin or a persistent fetch stream. We will supply this same application-facing capability over the native route. We can keep the page's event reducer, session naming, registered callbacks, approval UI, tool implementations and transcript rendering.

The provider integration has a separate reuse decision. The Go implementation in `pkg/llm/gepp` uses the local Pi model catalog and resolves requested effort. Calling the full Slop server would require its account, billing, view and transport lifecycle in the guest. Starting a coding-agent CLI for each prompt would give a different tool registry and system prompt. A host process using the installed Pi model SDK can load the same configured providers and use only the tool definitions supplied by the page. It can also submit the next round with the exact assistant message returned by the SDK, including provider-specific metadata. This is the part of the coding-agent installation we need. Host file access, shell execution and editor tools are not requested by the model path.

### Source map

Paths in the first column belong to `~/code/wesen/slop-computer`. Paths in the second group belong to `~/code/others/sculpt-lab/source/repos/gems/experiments`.

| Slop path | Start here |
| --- | --- |
| `apps/relay/js/core.js` | `sessionKey`, `openOptions`, `TOOL_SPECS`, `RunReducer.apply` and `segment` |
| `apps/relay/js/agent.js` | `refreshLimits`, `sessionFor`, `toolsFor`, `callTool`, `send` and `seedContext` |
| `apps/relay/js/tools.js` | Actual page-side tools, including image results and child runs |
| `web/runtime/src/agent.ts` | Public API, session lifecycle and terminal event contract |
| `pkg/doc/topics/31-capability-agent.md` | Existing session, image and request bounds |
| `pkg/llm/gepp/backend.go`, `engine.go` | Tier resolution, effort and LunaRoute headers |
| `doc/local-systemd.md` | Documented production tiers |
| `ttmp/2026/12/14/SLOP3-046--*/reference/01-diary.md` | Step 8 records the Bling model and the HTTPS path |

| Sculpt path | Role |
| --- | --- |
| `services/include/channel.h` | Native Report buffer, one outstanding request per channel |
| `workspace/studio/fleet/worker.js` | Existing serialized worker, control port and snapshot route |
| `workspace/studio/fleet/manager.js` | Worker label and execution epoch checks |
| `workspace/studio/deploy.py` | Existing operator socket framing |
| `workspace/studio/relay/agent.js` | Planned browser capability |
| `workspace/studio/relay/host/agent.mjs` | Planned long-lived host process |

## 3. Trace the control path

A request crosses the guest boundary as data. The page's tool functions remain attached to a local session object. The tool descriptions and JSON schemas travel to the host. A schema describes the arguments a model may produce. It does not grant permission to operate on the host.

```text
Sculpt guest
    Blink document
        Relay's JS tools and RunReducer
                  |
             relayAgent
                  |
        relayCall('agent', object)
                  |
        V8 worker -> Fleet manager
                  |
        QEMU operator connection
------------------|--------------------
Linux host        |
        operator dispatcher
                  |  one JSON line in each direction
        host/agent.mjs
                  |
        configured Pi model runtime
            /                \
       LunaRoute          Bling Qwen4
```

The manager and the operator dispatcher distinguish this service from administrative commands. The process on the host reads a line of JSON on standard input and returns a line of JSON on standard output. A diagnostic emitted on standard output would be indistinguishable from a reply, so diagnostic output belongs on standard error. Keep all credentials, auth headers and unfiltered provider errors out of page messages, stdout and diagnostic streams. Only the private first authorization line on stdin may carry credentials.

One channel accepts a single request at a time. If a send operation waited on that channel until the model finished, a request for human approval would cause a deadlock. The model would be waiting for the page while the page waited for its send request to finish. We use an early acknowledgement and a sequence of bounded reads. The host retains the active provider request between reads. A read with no events means there is currently nothing to display. The page can yield to its browser scheduler before asking again. It must not submit the original prompt again.

```text
page                 host                         provider
 | open(key, options) |                              |
 | <--- id, fresh ----|                              |
 | start(id, prompt)  |                              |
 | <--- run ID -------|---- stream round 1 --------> |
 | poll(run)          | <--- text and tool request --|
 | <--- events -------|                              |
 | execute tool       |        waits                 |
 | result(run, call)  |                              |
 | <--- accepted -----|---- stream round 2 --------> |
 | poll(run)          | <--- closing text -----------|
 | <--- events, end --|                              |
```

A second run may be active under another key while the first is waiting for a tool. This property is necessary for Relay's subagent tool. The child has its own system context, tool list, history and cancellation state. The host loop must continue processing incoming lines during the parent's wait.

## 4. Represent the public API

Read the page implementation before adding new methods. Our first target is the exact set of calls Relay makes. The following table describes the messages the page needs. `options` contains the system text, model or tier, effort where supplied, registered tools, maximum rounds and tool timeout.

| Browser operation | Purpose |
| --- | --- |
| `await agent.limits()` | Return availability and safe, displayable model metadata |
| `await agent.open(key, options)` | Select or reopen a conversation and expose `fresh` |
| `off = session.on(event => ...)` | Subscribe to the events for this run and return an unsubscribe function |
| `await session.send(text, {context, images, signal})` | Resolve with text and the truncation flag, or reject on failure or cancellation |
| `session.close()` | Release the local attachment so an idle view can be dropped |
| `agent.imageResult(value, images)` | Associate page-generated images with a tool result |

A callback in `tools` is called with the model's input and an object containing `signal` and `callId`. Capture the local callback in a name-indexed map. Send only its name, description and schema to the host. The host must verify that a provider request names a registered tool. The page verifies the name again before calling the function. A provider never supplies executable code to the host process. Evaluating generated JavaScript in the guest is a separately reviewed operation in GENODE-046.

### Identity and ordering

A session's key includes the prompt version, chat ID, model or tier, thinking level and branch. In this version of Relay the prefix is `relay:p2`. A new branch or model has a different key. Preserve the page-generated key verbatim. Keep host conversation history for as long as the bounded local session is retained. If a new host process has no matching history, the correct reply is `fresh: true`. Relay already supplies earlier chat messages through `seedContext` when that happens. The durable transcript belongs to the guest.

A run ID has a shorter lifetime. The existing reducer interprets a message ID beginning with `chat-msg-` as belonging to a particular run. Segment IDs can extend that name with a colon, the segment type and an index. Distinct segment IDs allow a reasoning part, an answer and a later answer after a tool call to remain distinct.

```text
start session send
    choose run ID and begin asynchronous provider loop
    for each provider round
        append accepted user or tool messages to the round context
        stream into the event queue
        preserve the SDK's full assistant message
        if there are no tool calls, finish
        for each registered tool requested
            publish request and suspend this run
            resume when the matching result arrives or the run stops
        include the tool results in the next round
    keep the completed history and publish one terminal event
```

The key word is *this* in “suspend this run”. The dispatcher must still handle a poll, a different session, the current result and cancellation. Bound the run by the application-supplied 30 rounds, as requested by `sessionFor`. Preserve the page's requested tool waiting period for human decisions. When stopping, interrupt the network call with its AbortSignal and wake the wait for an outstanding tool. A cancelled partial answer must not appear as an ordinary completed exchange in the next provider request.

### Event mapping

The page expects named objects whose payloads contain message or tool identities. One provider delta need not produce one IPC transfer. Several events can be sent in one reply if their serialized representation fits. A stable queue preserves ordering.

| Observation | Relay event | Significant field |
| --- | --- | --- |
| Begin a new message | `ChatRunStarted` | `messageId` and selected model |
| New text | `ChatTextPatch` | `text` with append mode and a stable segment ID |
| Visible reasoning supplied by the provider | `ChatReasoningPatch` | Separate segment ID |
| Tool arguments arrive | `ChatToolArgumentsPatch` | `toolCallId` and incremental arguments |
| Tool ready | `ChatFrontendToolCallRequested` | `toolName`, `toolCallId`, parsed input |
| Tool completed | `ChatFrontendToolResultReceived` | Matching ID and result status |
| One provider call ended | `ChatProviderCallFinished` | Input and output token counts when reported |
| End the message | `ChatRunFinished`, `ChatRunStopped`, `ChatRunFailed` | Truncation, cancellation or failure |

Never emit a second synthetic answer after a stream has already been delivered. In particular, a full assistant message that the SDK provides for context retention must not also be appended as a delta to the transcript. A successful reply can consist entirely of a tool result.

## 5. Select a provider without exposing credentials to Relay

The documented Slop configuration names two LunaRoute tiers. The earlier Relay experiment used a custom Pi provider called `bling` with model `q4`. On the host used for that run it reached the Qwen4 35B-A3B service through `https://bling.tail879302.ts.net/v1`. A LAN name alone does not identify the right HTTPS endpoint. We leave endpoint resolution with the configured provider. The prior observation of an available model is historical evidence. It does not establish current reachability.

| Display | Requested model policy |
| --- | --- |
| Fast | `lunaroute/glm-5.3-flash:low` |
| Balanced | `lunaroute/deepseek-4.1-flash:medium` |
| Deep in this lab | `bling/q4:low` |
| Explicit model | A model in the approved LunaRoute or Bling catalog, with a supported effort when selected |

Deep is a local lab choice. Slop's separate deployment uses an OpenAI model there. This ticket limits the provider set to the two providers requested for Sculpt. The UI must expose the actual selected model. Keep the configured model name and the supported thinking levels in each public catalog entry. Explicit choices take precedence over a tier. Reject a request for an unavailable provider in the host's model selection step with a clear diagnostic. An unavailable named provider must not quietly spend through a different provider.

When using the installed Pi SDK, locate the public `ModelRuntime` export in its Node package. The local installation declares `create`, `getAvailable` and `streamSimple`. The stream receives a context with system prompt, recorded messages and tool schemas. Configure the LunaRoute agent and session headers with the same names found in `pkg/llm/gepp/backend.go`. A provider catalog can reveal models and endpoints unrelated to this project. Export only fields that the picker uses. Keep error reporting narrow enough that a provider's raw request is never returned to the guest.

### Updated credential path requested after the first guide upload

The approved design now includes an isolated credential service **inside Sculpt**. It makes a distinction between the guest operating system and the Relay document. The vault may handle the configured provider keys. The page and its model tools must never receive them. The earlier proposal to leave all credentials on the host would have required fewer protocol messages, but could not exercise the guest's authority to grant or withhold model access.

```text
Trusted operator                   Isolated guest vault
    | import.mjs credentials()           |
    |----- private provisioning ------->|
    |                                    | check policy
    |<---- private authorization --------|
    |                                    |
    +---- first line to fresh agent.mjs  |
    |     authorize, credentials         |
    |                                    |
    +---- subsequent Relay operations ---+
          limits, open, send, poll,
          result, cancel and fragments
```

The operator calls `credentials(piPath)` on the trusted host. The function asks the installed SDK for the two configured provider credentials and returns a private object without printing its values. The operator sends this object over a private provisioning route, outside the application's requests. On an authorized start, it sends `{op: "authorize", credentials: …}` as the first direct line on a new agent's standard input. It admits ordinary page calls separately. Authorization cannot be sent inside a fragmented payload or as a later operation. The dispatcher must revoke access by ending the process when the vault locks or the grant changes. This also drops ephemeral inference history. The persisted transcript remains in Relay.

For each provider call, bind the exact configured model to the key supplied by the vault. Do not let caller-specified headers, endpoints, commands or a fallback credential resolver choose an alternative destination or grant. A successful startup returns only a status. Public discovery publishes only picker fields for the approved models. Do not record private provisioning lines in command history, guest traces, screen captures or the developer console. Treat the QEMU host, operator and vault as trusted components. This is a laboratory authorization path. It cannot protect a key against an administrator with control of the VM's memory.

A first probe of Pi 1.8.0 found the local Qwen4 entry through `ModelRuntime.create()`, but missed both requested LunaRoute models. The configured CLI could list them. A second probe used `createAgentSessionServices()` with ordinary interactive resources disabled. Registering provider extensions located both LunaRoute entries. The resulting provider objects supply the model stream functions without creating a coding session or enabling its shell tools. The implementation should preserve this dependency on provider registration.

## 6. Size, memory and scheduling

`Channel::capacity` in the native build is `16 × 4096 = 65536` bytes. The page's full `TOOL_SPECS` and system prompt occupied 11,437 bytes in one host probe. Adding the key and limits gave 11,522 bytes. Relay can add a separate 60,000-byte history seed. Packing both into one synthetic request yielded 71,535 bytes before crossing any outer channel. Even ordinary text may contain quotes or reverse solidus characters that expand during nested serialization.

Use an envelope below the native limit, with transferable chunks for larger requests. A 16 KiB raw chunk carries at most 21,848 Base64 characters by the formula `4 × ceil(n/3)`. This leaves room in the agreed 24 KiB envelope for framing and avoids growth from escaping inner JSON. The 24 KiB budget also leaves more than half the native Report available for the containing protocol. A direct short message needs no extra copies if its encoded size is known to fit. Use UTF-8 bytes when splitting a string. Test split points inside a multi-byte character. The receiver reconstructs bytes before decoding the logical request.

The application keeps a transcript in the guest. The host needs only the working context of active conversations. A finite provider context, the existing Slop request limits and the finite set of outstanding browser jobs give bounds for the model loop. Place limits on fragmented input and unread output as well. A client that leaves the page during a model call should not continue to grow an unbounded queue.

## 7. Implement and test in order

1. **Establish the data contract.** Import Relay's real `core.js` in Node. Collect the exact session key and tool schema bytes. Replay the existing reducer fixture before changing the provider.
2. **Exercise the browser capability.** Open a key, send a prompt, observe a text patch, complete one tool and close. Reopen the same key and check freshness. Repeat with a different branch. Include a cancelled provider and a cancelled pending tool.
3. **Check the transport.** Verify the size of every JSON line. Serialize a large Unicode tool result, transfer it through the real browser and host functions and compare the reconstructed value with the input.
4. **Check model discovery.** With operator permission, use the configured SDK to obtain the restricted public catalog. Record model IDs, supported levels and which aliases resolved. Do not print provider objects.
5. **Qualify live inference.** Use a short public prompt requesting a particular known response. Record selected model, time to first event, completion, tool ID and tool callback count. Repeat with real Relay tools and a second conversation. A successful catalog lookup does not prove inference.
6. **Check the guest.** Launch the integrated base-hw image with the agent dispatcher. Confirm a model name, streaming transcript, a real page operation and clean cancellation in the guest. Capture the whole display and distinguish host tests from guest evidence in the report.

When debugging a missing reply, identify the last completed boundary. A model picker entry proves limits arrived. A run-start event proves a send was accepted. Incremental text proves the event loop and reducer. A tool request without a completion directs the next investigation to the guest callback or the response route. An answer visible after reboot verifies the storage path in GENODE-043.

## Later

- Multi-user access and billing need separate identities, provider allowances and accounting policy.
- Rejoining a partially streamed run after host loss needs a durable event log and an explicit replay cursor.
- Running inference in a native guest component needs a separate network and credential architecture.
- A full Slop-compatible server also needs the administrative HTTP and account surfaces outside this desktop experiment.
