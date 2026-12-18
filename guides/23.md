---
Title: Serving bounded HTTP requests from a JavaScript component
Ticket: GENODE-023
Status: active
Topics:
    - genode
DocType: design-doc
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Serving bounded HTTP requests from a JavaScript component"
LastUpdated: 2026-12-18T18:34:51.79233077-05:00
WhatFor: ""
WhenToUse: ""
---

# GENODE-023 — Serving bounded HTTP requests from a JavaScript component

V8 evaluates JavaScript. It does not provide a web server, network loop or Node runtime. The native host must accept a TCP connection, collect enough bytes to identify a complete HTTP request and invoke the application in its original isolate. Only this component needs a Nic route. The application process in 024 serves both local and remote clients through a separate session.

Sculpt already defines an HTTP network domain. Its router forwards uplink TCP port 80 to 10.0.80.2. The domain selects the child label http and assigns that address by DHCP. A host-only QEMU forward to port 80 can therefore exercise the complete path without changing the general router configuration.

## Supported experiment

Use a disposable x86-64 base-hw guest, localhost forwarding and generated data. Serve the packaged document and JSON API with HTTP GET and JSON POST. Support incremental delivery of headers and a fixed-length request body, one request per connection. Bound simultaneous connections, the byte counts and waiting time. This is a loopback research service.

```text
host browser -> 127.0.0.1:8080
                   | QEMU user networking
                   v
           Sculpt uplink TCP 80
                   | tcp-forward
                   v
        http / lwIP / Genode libc
                   | parsed request
                   v
             V8 route handler -> application session
```

## Source orientation

Paths below are relative to the Genode checkout. The services directory is the implementation target. The other entries are starting points for reading the existing system.

- `repos/gems/sculpt/network/default` — Read the http policy, domain, DHCP lease and tcp-forward line together.
- `repos/libports/src/test/lwip/http_srv/main.cc` — Socket example. Its assumption that one recv contains a request is unsuitable for an editor.
- `repos/gems/experiments/web_browser/raw/web_browser.config` — Follow the socket mount, lwIP DHCP and libc socket path.
- `repos/gems/experiments/web_browser/pkg/archives` — Find the version of vfs_lwip already staged.
- `repos/gems/experiments/services/` — Add the server role and JavaScript handler. Keep the transport from 021.

## Interface and control flow

Map a complete request to a plain JavaScript record containing method, target and body. Pass that record to an async handler. A handler can return an immediate health response or await a typed application operation. Let the host generate the HTTP status line, content type, byte length and connection header. Serve the fixed local asset from a ROM selected at build time. Never turn a request path into a filesystem path.

Prefer a proven incremental parser if the tree supplies one. For the restricted protocol keep framing separate from routing. A browser may split a request across arbitrary reads. A length measured in UTF-16 units is unsuitable for an HTTP Content-Length field. Reject ambiguous body framing, unsupported transfer encodings and oversize messages before application dispatch. Accept writes from the intended local origin, require JSON and avoid permissive cross-origin access.

```text
when ready to receive:
    read available bytes and retain incomplete input
    locate the header terminator
    parse method, target, host and body length
    wait for exactly the declared bytes
    invoke JavaScript once with an owned request
when handler completes:
    construct the response from trusted headers
    send the remaining bytes until complete or disconnected
    release connection state
```

## Design decisions

### Existing http domain

A new NAT configuration would duplicate the supplied forwarding rule. Keep the required child name.

### Native socket integration

A Node port would add an event loop and APIs the handler does not need. Return to the Genode entrypoint while awaiting a service callback.

### Loopback deployment

A public listener would need authentication and TLS. Restrict host forwarding to the test machine. Use the same origin for the document and JSON calls.

### One request per connection

Persistent HTTP needs more framing and queue management. Closing after the reply suffices for the initial measured workload.

## Implementation and qualification

1. Use the guest serial log to verify the assigned network domain and listen address. Fetch a health response through the host forward.
2. Split the request line and a multi-byte JSON body across writes. Compare the returned octet count with Content-Length.
3. Check malformed lengths, rejected origins and a disconnected client. Send a later valid request. Verify the JavaScript handler can await an application reply.

Run from the prepared x86-64 Genode development checkout. Use base-hw, QEMU/KVM, two vCPUs and 8 GiB of RAM to match the Notes control. Run long commands in tmux. Preserve generated text only in the disposable test image. Keep the component log and test scripts in this ticket. Compare the observed event order with the diagram before claiming the milestone.

## Later

- TLS termination, public deployment, HTTP pipelining and streaming request bodies are separate experiments.
