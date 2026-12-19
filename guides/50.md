---
Title: Moving the Relay provider connection into a Sculpt service
Ticket: GENODE-050
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles:
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/fleet/manager.js
      Note: Private inference dispatch
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/relay/host/providers.mjs
      Note: Pi model registry and provider invocation
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/relay/host/sessions.mjs
      Note: Tool rounds and stream events
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace/studio/relay/vault/service.ts
      Note: Grant lifetime
    - Path: abs:///home/manuel/code/others/sculpt-lab/source/repos/libports/src/app/fetchurl/component.cc
      Note: Existing curl client and TLS option example
ExternalSources: []
Summary: Move provider streaming and model session execution into the guest.
LastUpdated: 2026-12-19T14:38:26.197285173-05:00
WhatFor: Separate operator provisioning from live model traffic.
WhenToUse: When building an independent Relay client.
---

# Moving the Relay provider connection into a Sculpt service

## 1. What should work when Linux is absent?

A user opens Relay on Sculpt, chooses a configured model, sends a question and sees the answer appear incrementally. A model can request a page tool, wait for a result and continue the conversation. A user can cancel a run and lock the credential vault. Today that sequence needs a Linux program even when the selected model is on a different machine. This project moves the provider connection and session execution into Sculpt. The inference server itself remains external.

This is an implementation guide for a proposed change. The current reference is Genode revision `7c32875` in the lab. The supported target is the x86-64 base-hw Fleet deployment, the existing Relay document and worker, and explicitly configured LunaRoute and Bling routes. Start with a synthetic HTTPS endpoint serving an agreed streaming transcript. Qualify each real model protocol independently before declaring that route supported. No live credentials or private provider configuration were read for this design.

There are two independent dependencies.

- **Provisioning** supplies an approved credential to the volatile vault. The existing development workflow can do this at boot. Bare metal also needs an operator-controlled guest provisioning method.
- **Inference** accepts a session operation, calls the model, processes the stream and returns events. The acceptance test removes the Linux bridge during this entire operation after provisioning.

A successful guest download exercises only a portion of the second dependency. A functioning Relay requires the whole exchange, including tool continuation and cancellation.

## 2. Read the present implementation in request order

The paths below are relative to `repos/gems/experiments/workspace/studio` unless marked otherwise. Open the files in this order. A report contains small messages between components. A capability is the right to invoke a specific service. An operator socket is a host-side connection to the guest's extra serial device.

```text
Sculpt
  Relay document                         relay/channel.js
        | Report call
  Relay V8 worker                        relay/service.ts
        | vault.run through Fleet
  vault V8 worker                        relay/vault/service.ts
        | api.transport
  manager + studio_serial                fleet/manager.js
======== QEMU operator serial boundary =====================
Linux
  host/bridge.mjs ---- .ctl for ordinary Studio commands
        | private JSON lines
  host/agent.mjs --> host/sessions.mjs --> host/providers.mjs
                                                  |
                                        Pi provider extension
                                                  |
                                             model server
```

The files denoted `host/` are under `relay/host/`. The UI contains no networking implementation for this operation. `window.relayCall(target,payload)` serializes requests through one Report client. `relay/manifest.json` imports `vault.run` and explicitly sets `network` to false. Fleet checks the requesting package and method. `relay/vault/service.ts` keeps an in-memory grant and an attachment flag. A first live call uses `authorize` to convey approved material to the inference worker. Subsequent calls use the attached session. The existing host therefore sees the grant as well as the traffic.

The bridge opens the operator socket, provisions the vault and creates a restricted control socket. It correlates unsolicited inference requests by number and delegates to a persistent Node process. Locking terminates this process. The model worker reconstructs fragments, uses `Sessions.dispatch` and returns a stream by polling. The Node process uses Pi's model registry and `backend.streamSimple`. The provider client implements protocol details that the Blink document never sees.

| Tier | Current provider and ID | Default effort |
|---|---|---|
| Quick | lunaroute / glm-5.3-flash | low |
| Default | lunaroute / deepseek-4.1-flash | medium |
| Complex | bling / q4 | low |

The route names are identifiers. They do not identify an HTTP path, message schema or TLS configuration. The two LunaRoute session headers and the `lunaroute-agent` header are set in `providers.mjs`. Preserve a per-session identifier with the matching provider. Do not send those headers to Bling. The name `bling.local` is a host naming choice. Test resolution from Sculpt itself. Guest DHCP and ordinary DNS can behave differently from the host's local-name resolver.

## 3. Replace the smallest useful boundary

The simplest way to preserve today's results is to leave the Node worker in place. That fails the unplugged test. Giving the page a generic HTTP function would couple the UI to provider credentials, expose general network access and still leave the Pi session implementation on Linux. Instead, keep the page and worker contract. Move session behavior into a dedicated V8 worker and provide a small native HTTP client with a private service route. Keep network authority out of the ordinary package graph.

```text
  Relay worker ---- vault.run ----> volatile vault
                                       |
                              approved session operation
                                       v
                         trusted model session worker
                         | history, tool state, events
                         | private request / response chunks
                         v
                        model_http   <--- read-only route policy
                         |           <--- trust roots, RTC, entropy
                         v
                    Nic / lwIP ------> approved endpoint
```

The model worker has no user-provided scripts. Make it a fixed package with a dedicated role and no Studio deployment rights. Restrict calls to the vault. Separate the native client so a stalled name lookup cannot stop Fleet or application dispatch. Route a private authorization message from the vault to the native component. The worker requests a route identifier and submits approved model content. Keep the credential out of the worker's general event queue. The trusted manager may control routing, but routine inference must no longer serialize the grant on the operator port.

The easiest integration reuses the channel shape already present in the project. Inspect `fleet/manager.js` functions `inference`, `bridgeReply` and `disconnectVault`, the call routing in `fleet/policy.js`, and the implementation of `repos/gems/experiments/services/src/app/records`. Use the existing Report and response mechanisms, with a single owner for each outstanding operation. Place the network component alongside records as a fixed child in `repos/gems/sculpt/deploy/fleet`. Add explicit routes for the two trusted clients. Check the originating capability and its configured label. A JSON field claiming to be the vault is insufficient.

One deployment issue matters early. The current `graph` admits at most one networked Fleet worker. The deployed network connection is labelled `http`. A model client needs its own NIC session, network policy and resource budget to coexist with the existing web server. Add a client-only network route to the system deployment. Verify DHCP and outbound operation concurrently with an HTTP request to the existing server. Avoid silently consuming the existing app's route.

## 4. Build an authenticated native HTTP client

The existing `repos/libports/src/app/fetchurl/target.mk` names `base curl-minimal libc`. The 64-bit makefile selects `repos/libports/lib/mk/curl-minimal.inc`, which links `libssl-minimal` and zlib. The local 64-bit curl configuration enables OpenSSL. This provides a concrete starting point. An intern should first build a small target against the actual port, run `curl_version_info` and report TLS availability, HTTP support and the resolver implementation from inside the guest. A host curl binary proves nothing about these guest features.

Use `fetchurl/component.cc` to learn the libc initialization, callback wiring and transfer lifetime. Its example explicitly disables peer and hostname verification, follows redirects and can produce verbose traces. A credentialed model client requires a different configuration. Curl documents independent [certificate chain verification](https://curl.se/libcurl/c/CURLOPT_SSL_VERIFYPEER.html) and [hostname verification](https://curl.se/libcurl/c/CURLOPT_SSL_VERIFYHOST.html). Both must succeed. The hostname is the configured identity even if a static address is used for routing.

1. Add a target under `repos/gems/experiments/services/src/app/model_http`. Provide a runtime recipe, required shared libraries and a VFS configuration. Study the generated `depot/lab/raw/fleet/local/web.config` and its generator in `fleet/stage.py`. Mount sockets, a pipe, a trustworthy clock, appropriate entropy and a read-only CA bundle. Audit the actual TLS randomness source before live use. The web demo's generic pseudo-random device is not evidence of suitability for TLS.
2. Supply route policy as operator-owned read-only data. Bind provider, scheme, hostname, port, resource path, supported model IDs, authentication method and parser. Keep URL and headers out of app arguments. Confirm the actual provider request schema using a sanitized local fixture and the provider extension. If a local server speaks only plaintext, configure a verified TLS endpoint before sending credentials.
3. Initialize curl once under the libc component runtime. Set `CURLOPT_SSL_VERIFYPEER` to 1, `CURLOPT_SSL_VERIFYHOST` to 2 and `CURLOPT_CAINFO` to the mounted file. Leave redirects disabled. Use POST with an explicit length and retain request memory until completion. Construct authorization at the client. Reject line breaks in header values. Enable neither verbose output nor payload logging.
4. Register a body callback and a progress callback. Verify with the actual build that a stalled transfer can be cancelled. Run blocking curl work outside the Genode entrypoint and report completion on a signal. The entrypoint remains available for lock, poll and cancel. If the resolver blocks cancellation, move the transfer into a disposable supervised child whose lifetime the supervisor can end.
5. Measure connection establishment, first response byte, first complete model event, final event and cancellation completion using a monotonic timer. Use the RTC for certificate time checks. Return counts and elapsed time to the profiling interface without headers, content or raw errors.

### Suggested internal API

These operations describe the proposed contract between trusted components. Keep the app-facing API unchanged.

| Operation | Caller | Effect |
|---|---|---|
| `authorize(route, generation, credential)` | Vault | Bind an approved grant to a provider and session generation |
| `begin(run, generation, route, body)` | Session worker | Submit validated provider data and schedule network work |
| `read(run, generation)` | Session worker | Consume ordered response fragments or observe completion |
| `cancel(run, generation)` | Session worker | Stop a specific in-flight request |
| `lock(generation)` | Vault | Retire runs, discard queued data and remove the grant |

A generation distinguishes work started before a lock from work authorized after a subsequent provisioning. Check it at submission and when delivering completions. Destroying a JS reference alone cannot prove that every copy of a secret has been erased. Keep credentials out of persistent application databases, screenshots, diagnostic reports and crash messages. Terminate and recreate the trusted transport on revocation if that is the simplest auditable lifetime.

## 5. Turn transport fragments into Relay events

The protocol must be established separately for each provider. The first fixture should use a server-sent event stream with UTF-8 JSON data. The curl [write callback](https://curl.se/libcurl/c/CURLOPT_WRITEFUNCTION.html) provides fragments of a body. A callback may contain part of a code point or several records. For this fixture, parse according to the [event stream algorithm](https://html.spec.whatwg.org/multipage/server-sent-events.html#event-stream-interpretation). Leave HTTP transfer coding to curl. Reuse a streaming decoder and JSON parser already available to the session runtime, or add them to the trusted worker's build if absent.

```text
on transport data for the active generation:
    retain partial UTF-8 sequences across callbacks
    consume complete lines, including split CRLF
    collect data fields until an empty line
    join data lines with a newline
    interpret a provider terminal marker before JSON parsing
    parse the completed provider record
    append normalized text, reasoning or tool deltas
    make the next poll return queued events in order

on completed tool request:
    preserve the provider tool call identifier
    publish ChatFrontendToolCallRequested
    wait for matching result, cancellation or tool deadline
    append tool result to this conversation
    begin the next provider round under the same grant
```

Example. A controlled server sends `data: {"delta":"he` and then `llo"}` followed by a blank line. The application should receive a single decoded text contribution containing `hello`. A second fixture should split a multi-byte character between callbacks, and another should send multiple events together. Feed the identical byte sequence at every split boundary to test the parser independently of the timing of a particular network.

Study `relay/host/sessions.mjs` before implementing normalization. `Run.round` currently consumes Pi events and emits `ChatTextPatch`, `ChatReasoningPatch`, tool argument events and `ChatProviderCallFinished`. `Run.execute` handles multiple rounds. `Sessions.dispatch` handles `limits`, `open`, `send`, `poll`, `result` and `cancel`. The existing `fragment` and `next` operations handle messages larger than the serial frame. They describe local message framing, not the server's event format. Retain only the framing required by the actual guest channels.

Bound in-flight buffers at each producer. Start from the measured or existing contract limits. The UI channel checks a 65,536-byte report, and the host transport currently uses a 24 KiB frame with 16 KiB raw blocks because Base64 expands them to 21,848 bytes before framing. `sessions.mjs` permits 16 MiB requests to accommodate a bounded image set and escaped input. This does not justify allocating a full request per outstanding session in a 64 MiB worker. Measure peak heap and pending output under a deliberately slow poller before selecting quotas. Stop accepting new body data when the receiver has exhausted its available capacity. Never silently drop tool argument fragments.

## 6. Implementation order and review exercises

### Stage A. Establish the wire contract

Read the current route registry, tool loop and fixture in `relay/host/{providers,sessions,fixture}.mjs`. Use `GENODE-044/scripts/check-agent.mjs`, `check-bridge.mjs` and `check-browser.mjs` as reference tests. Record expected event sequences using synthetic messages only. Establish which provider implements which request format and which endpoint is reachable from the guest. Do not infer wire compatibility from a model name.

### Stage B. Qualify the native dependency

Build the guest with a local test CA and controlled streaming server. Check successful certificate validation, wrong hostname, unknown issuer and an incorrect guest clock. Check that a request to the wrong identity never carries the approved model operation. The observable message at connection verification should identify the failed verification without including request headers. Confirm that DNS failure, cancellation during idle receive and an interrupted response do not freeze the manager.

### Stage C. Integrate a complete user action

Run a fixture conversation through the real Relay window. Include text streaming, one page tool that creates a statistics card, its returned result and a follow-up answer. Compare normalized events with the Stage A fixture. Demonstrate lock during an outstanding response. Unlock again and confirm that no previous generation contributes a patch to the new conversation. Confirm that ordinary applications, generated previews and Notes cannot request arbitrary connections.

### Stage D. Prove independence

Provision an approved test grant, then stop the Linux inference bridge before opening a new chat. Leave QEMU networking enabled. Use the guest UI to complete a request and inspect provider-side counts on the controlled test server. Separately run the two configured providers with explicit authorization and redacted evidence. Verify that the ordinary web server can run at the same time. Report which endpoint, model, tools and cancellations actually passed. A test with a Linux bridge attached does not meet this milestone.

## Later

- Replace development provisioning with a guest-local operator workflow for booting without the Studio serial client.
- Add durable encrypted storage only after defining how the operator unlocks and revokes it.
- Qualify image requests with bounded transport and memory measurements after text and tools work.
- Consider a general HTTP service only when a second client needs the same policy and streaming contract.
