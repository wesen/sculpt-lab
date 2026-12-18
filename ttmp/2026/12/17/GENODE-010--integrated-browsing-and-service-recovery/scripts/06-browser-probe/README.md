---
Title: "Inspect a guest tab without recording page content"
Ticket: GENODE-010
Status: active
Topics: [genode]
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Inspect a guest tab without recording page content"
LastUpdated: 2026-12-17T19:23:13-05:00
---

# Inspect a guest tab without recording page content

`prepare.py` instruments a private copy of the Chromium embedder in `repos/gems/experiments/web_browser/gn/browser.cc` or the corresponding wb04 snapshot. The anchors describe the current host and are checked individually. The source and the regular browser build remain unchanged.

## Build the wb04 object

Run in a dedicated `tmux -L sculpt-lab` session from the Genode source checkout. Set `ticket` to the absolute path of GENODE-010. The sibling GENODE-009 driver uses the captured compile configuration and generated files in the existing private build. Keep the source under `gen/frames` so it includes the wb04 desktop API.

```sh
early=build/headless-lab/early
source=gen/frames/wb04_probe.cc
driver="$(dirname "$ticket")"/GENODE-009--a-qt-free-chromium-browser-for-genode/scripts/06-diagnostic/compile.py
python=build/venv/bin/python3
"$python" -B "$ticket/scripts/06-browser-probe/prepare.py" \
    "$early/gen/frames/browser.cc" "$early/$source" \
    --layout "$ticket/scripts/07-layout/layout.inc"
"$python" -Bu "$driver" syntax "$source"
"$python" -Bu "$driver" compile "$source"
nm -C --defined-only "$early/obj/$source.o" | grep -E 'browser_main|LoadProbe|ReportLayout'
```

The output replaces `obj/gen/frames/browser.cc.o` once in a **copy** of `browser-wb04.rsp`. Keep that response file's other inputs intact. No additional entry point, JS binding, debugging port or network service is required. Regenerate the source after either included probe changes because this private driver checks the timestamp of the generated source alone. For a clean build, generate from the clean host into its separate source overlay and compile using its own GN graph. The wb04 object is specific to the earlier ABI.

## Capture

Focus the browser and send F8 (`sendkey f8` in a QEMU monitor). F8 key down emits a snapshot and both edges are consumed before keyboard shortcuts or page input. The optional `--layout` include then runs `SnapshotLayout(web_contents())`. Omit the argument to run the observer independently. Layout results are asynchronous and have an independent sequence number. A local start page can emit observer counts without a layout sample.

Automatic `probe` lines record the primary navigation start and finish, followed by a compact summary at the first observed loading stop. F8 works during a slow load and adds one row per distinct resource result and memory-cache destination. A final `done` row delimits each observer sample. F8 does not reset counters.

| Field | Interpretation |
| --- | --- |
| `nav` | Local ordinal of a primary cross-document start. Zero covers attachment during the initial navigation. Same-document history and fragment changes retain the current window. |
| `sample` | Number of F8 captures in this process. The same value can also appear in a subsequent automatic stop line. |
| `ms`, `timing_ms` | Guest monotonic milliseconds since Chromium's `NavigationStart()`. Minus one means the milestone has not been observed. `ready` is ready to commit, `finish` ends navigation, `dom` is main-frame DOMContentLoaded, `paint` is first visually nonempty paint, `onload` ends primary onload handlers, `stop` is the first tab loading stop. |
| `loading`, `waiting`, `progress`, `state` | Current tab loading flag, primary navigation waiting for a response, integer progress percentage and numeric `net::LoadState` from `net/base/load_states_list.h`. State is sampled while loading and is -1 otherwise. |
| `redirects`, `committed`, `error`, `net`, `http` | Primary navigation redirect count, commit flag, error page flag, Chromium network result and response status. HTTP zero means no status was available. A successful network transfer can still have HTTP 404. |
| `complete`, `failed` | Count of resource completion notifications, including the subset where `net_error != 0`. |
| `type`, `net`, `http`, `n`, `cached` | Fetch destination as named by Chromium, numeric network result, HTTP status, completion count and subset with `was_cached`. The `empty` destination covers more than XHR or fetch. |
| `memory` | Separate `DidLoadResourceFromMemoryCache` notification count. Keep this separate from `was_cached`. |
| `console` | Counts by Chromium console severity across all frames. These do not identify JS exception classes. |

The window covers tab activity after a navigation attempt starts. Late completions from older pages can cross that boundary. The navigation ID check protects milestone recording when navigation attempts overlap. Subframe resources are included. A stop can precede dynamically scheduled activity, so compare F8 samples at matched stages.

Chromium 122 forwards completion notifications at `content/renderer/render_frame_impl.cc` and `content/browser/web_contents/web_contents_impl.cc`. Cancellation goes to `DidCancelResponse` without a matching observer event. This API does not deliver a start record for every request, so pending counts, full request totals and Playwright-equivalent failure counts cannot be inferred. `SetAlwaysSendSubresourceNotifications` changes a different response-started IPC. No switch is necessary for resource completions.

The observer emits only local counters, timings, fixed labels, enums and status numbers. It ignores console text, stack traces, URLs, headers other than HTTP status, cookies, load-state strings and all page data. The generated copy also removes the previous origin print. Keep using public inputs. These guarantees cover the probe's own lines. Check unrelated guest output before publication.
