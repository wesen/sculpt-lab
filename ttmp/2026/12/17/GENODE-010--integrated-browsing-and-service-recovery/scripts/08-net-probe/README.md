---
Title: "Locate the nonblocking UDP connect warning"
Ticket: GENODE-010
Status: active
Topics: [genode]
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Locate the nonblocking UDP connect warning"
LastUpdated: 2026-12-17T19:23:13-05:00
---

# Locate the nonblocking UDP connect warning

This diagnostic targets the private wb04 Chromium build for x86_64 Genode. It inspects the return from the existing IPv4 datagram connect call. It initiates no connections, reads no payload and makes no changes to Chromium's handling of failed connects. It records aggregate counters and the result of a zero-timeout readiness check. It deliberately leaves the original warning in place.

## Evidence before instrumentation

A byte scan for `Unknown error Operation now in progress (36) mapped to net::ERR_FAILED` found five occurrences in `sources/desk05.log` and six in `sources/catalog01.log`. Each log had two `dns_config_service_posix.cc(206)` warnings and no `WatchFileDescriptor failed` or connect-file read failures. The first four errno warnings occurred in the same order relative to navigation and first frame in both runs. This does not establish that any particular page resource failed.

The active package is `depot/lab/pkg/desk_browser/local`. Its archives and the wb04 browser package select `cproc/src/libc/2026-10-27-a` and `cproc/src/vfs_lwip/2026-10-22`. The browser mounts the lwIP VFS at `/socket`, and libc uses that mount. The VFS package links `cproc/api/lwip/2026-08-24`. The packaged libc files `socket.cc`, `socket_operations.cc`, `socket_errno.cc`, `poll.cc` and `select.cc` match their counterparts under `repos/libports/src/lib/libc` byte for byte. The libc API in `depot/cproc/api/libc/2026-10-27/include/libc/sys/errno.h` assigns 35 to EAGAIN and 36 to EINPROGRESS.

## Why UDP is a candidate

1. Chromium `net/socket/udp_socket_posix.cc:190` makes the descriptor nonblocking. At lines 473–475, `UDPSocketPosix::InternalConnect` sends every negative result to `MapSystemError(errno)`. Chromium's generic `net/base/net_errors_posix.cc` maps EAGAIN to ERR_IO_PENDING. EINPROGRESS reaches the warning at line 127 and produces ERR_FAILED.
2. Genode libc `socket.cc:726–801` writes a CONNECT file for a fresh IPv4 socket and reports EINPROGRESS on a complete write. This happens for UDP and TCP. `socket_operations.cc:181–214` waits only for a blocking descriptor. An IPv6 address is rejected by the same connect path before this write.
3. `depot/cproc/src/vfs_lwip/2026-10-22/src/lib/vfs/ip/vfs.cc:629–718` maps CONNECT readiness to the backend's writable flag. `depot/cproc/api/lwip/2026-08-24/src/lib/lwip/socket_udp.cc:151–162,275–284` calls lwIP's synchronous UDP connect and advertises writability even with no queued packet. A successful write may therefore produce an immediately writable descriptor and EINPROGRESS.
4. A zero-timeout poll can observe this condition. A read of SO_ERROR has a different effect. In libc `socket.cc:1066–1085`, reading the CONNECT status advances the socket to CONNECTED or CONNECT_ABORTED. The probe avoids that operation. Writability alone is insufficient evidence of a successful connection.

The TCP path treats EINPROGRESS explicitly. In `net/socket/socket_posix.cc:52–66,194–246,468–494`, `MapConnectError` returns ERR_IO_PENDING. A writable notification triggers `getsockopt(SO_ERROR)`. Chromium sets errno to the returned socket error on success and uses the call's errno on failure. Genode skips the early pre-read because the CONNECT file may not yet be readable. Registration failure could still pass stale errno to the generic mapper, but would also emit a watcher error. Other generic mapping sites include TCP read and write failures.

The captured configuration has `use_glib=false`. The in-process NetworkService selects a dedicated I/O thread or the browser I/O task runner in `content/browser/network_service_instance_impl.cc:345–358`. `base/message_loop/message_pump_for_io.h` selects libevent. The captured event archive references poll and select, with poll first in `third_party/libevent/event.c`. The FreeBSD config disables the working-kqueue option. The initial UDP connect warning can arise before any readiness watcher is registered.

## Prepare and build

From the Genode source root, set `ticket` to GENODE-010's absolute path. The first command prepares one source copy and can be inspected without a compiler. The second command builds it in a single compiler slot, under the project's tmux server.

```sh
probe="$ticket/scripts/08-net-probe/prepare.py"
build/venv/bin/python3 -B "$probe"
tmux -L sculpt-lab new-session -d -s web-udp-probe -c "$PWD" \
    nice -n 10 build/venv/bin/python3 -Bu "$probe" --compile
```

The driver extracts `obj/net/net/udp_socket_posix.o`'s original compile command through `ninja -t commands -s`. It preserves the flags and generated include paths. It replaces both output paths and checks the captured Ninja log metadata after compilation. The private output is `build/headless-lab/early/net-probe/udp_socket_posix.o`. Place its absolute path before `obj/net/libnet.a` in a private response file so the existing archive member is not selected. No other link inputs change.

## Interpret the results

The probe emits one `udp_connect` line for each negative UDP connect return with EINPROGRESS. The log includes no descriptor number, address, port, hostname, request identifier, content, or source identifier. `errno` is restored immediately before Chromium resumes. Counters are process-wide relaxed atomics. Simultaneous calls can temporarily make the fields disagree.

| Field | Meaning |
| --- | --- |
| `attempts` | Number of calls reaching the underlying UDP connect so far, across address families. |
| `pending` | Cumulative count of those returning EINPROGRESS. This is historical, not a live queue length. |
| `writable`, `waiting`, `poll_failed` | Pending results whose single poll respectively returned POLLOUT, lacked POLLOUT, or failed. |
| `random` | Pending results using RANDOM_BIND, as in Chromium's datagram DNS transaction. |
| `no_source` | Pending results created without a valid Chromium NetLog source, as in AddressSorterPosix. No source ID is read or recorded. |

Compare the number of probe lines with the count of exact warnings over the same run. If every warning has a matching probe and all pending sockets are writable, the immediate UDP return is implicated. Extra unmatched warnings need separate call-site evidence. Do not assign a request, page or transport to a count solely from its bind mode.

## Decide what to test next

- Chromium's Genode port explicitly returns an invalid resolver state in `net/dns/public/scoped_res_state.cc:21–23`. This explains the DNS configuration warning independently of libc resolution. The system resolver can call `::getaddrinfo` through `net/dns/address_info.cc:208`. Genode libc defaults to `/socket/nameserver` through `internal/config.h:46`, `kernel.cc:534` and `lib/libc/resolv/res_init.c:321`.
- A random bind is consistent with `net/dns/dns_transaction.cc:1408–1409`. An unlogged default bind is consistent with `net/dns/address_sorter_posix.cc:382–397`. A logged default bind is consistent with QUIC's `net/quic/quic_session_pool.cc:1609–1610`, among other users. A matched run with the standard `--disable-quic` flag can isolate the contribution of HTTP/3 attempts.
- A narrowly scoped fix for the mounted lwIP backend could use an already-readable CONNECT result for UDP at the libc boundary. It would have to check the actual connect status. A Chromium-side experiment can poll for POLLOUT and read SO_ERROR only on readiness. Never return an unqualified pending result because `net/socket/udp_client_socket.cc:155–159` forwards `ConnectAsync` to synchronous `Connect` and installs no later completion callback.
- QUIC additionally requires socket receive and send buffers. `net/quic/quic_session_pool.cc:1446,1543` checks the receive-buffer result. `net/socket/socket_options.cc:59–76` uses SO_RCVBUF and SO_SNDBUF. Genode `socket.cc:1118–1153` does not implement these options. A UDP connect fix alone cannot demonstrate working HTTP/3. Measure HTTP/2 fallback and resource completeness independently.
