---
Title: Operating and checking the local ticket gallery
Ticket: GENODE-042
Status: complete
Topics:
    - genode
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Run the loopback gallery and verify image updates and document rendering."
LastUpdated: 2026-12-19T14:30:00-05:00
WhatFor: "Gallery operation and verification"
WhenToUse: "When following a guest experiment or reviewing ticket material"
---

# Local Sculpt Lab gallery

From this directory, start the viewer in tmux.

```sh
tmux new-session -d -s relay-gallery ./start
```

Visit <http://127.0.0.1:8844/>. The process binds only to the local IPv4 loopback address. Run `tmux kill-session -t relay-gallery` to stop this copy.

- **Following** shows the newest screenshot in the matching ticket set. Select a thumbnail to pause. Use **Follow latest** to resume.
- The arrow keys move between results. Click an image to toggle actual size. Press Escape to leave focus view or zoom.
- Type `/` to search by ticket, title or filename. Open **Documents** for the rendered Markdown. The link button copies a URL for the item being viewed.
- Each browser polls a small revision value every two seconds. A changed revision fetches the new index. Selecting a document keeps that selection as other tickets change.

The server indexes PNG files beneath ticket `sources/`, including local captures, and Markdown in the docmgr ticket structure and top level of `sources/`. Logs, disk images, hidden files, script trees and symlinks are outside the index. The application serves files by index ID and rewrites document links to indexed files. Diagrams written in Markdown code fences remain readable source. This viewer is intended for a single user's trusted local workspace. Screenshots can contain anything that was on screen.

The launcher reuses the existing pnpm installation in `/home/manuel/code/others/sculpt-lab/source/repos/gems/experiments/workspace`. It aliases React and its companion packages to that installation to avoid picking up a second copy via another node_modules ancestor. The Python server uses Pillow for thumbnails, and Pandoc with Beautiful Soup for local Markdown rendering. Chrome is needed only by the Playwright verification. The launcher builds generated files in ignored `dist/`.

Run `pnpm exec tsc -p check-types.json` with the workspace's TypeScript installation for a strict type check. With the app running, `node check.mjs` opens a headless Chrome and checks the live feed by adding and removing one temporary PNG in this ticket's `sources/local`. It also checks a guide, tables, code blocks, the mobile layout and request destinations. The screen captures of the viewer itself are placed in `dist/` so they never enter the feed.
