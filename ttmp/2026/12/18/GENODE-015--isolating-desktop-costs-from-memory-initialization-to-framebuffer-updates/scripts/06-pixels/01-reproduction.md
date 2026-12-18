---
Title: Reproduce the Chromium presentation experiment
Ticket: GENODE-015
Status: active
Topics: [genode]
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Private browser build, live replay and measurement definitions."
LastUpdated: 2026-12-18T15:14:00-05:00
WhatFor: "Selective row writes in the Genode guest"
WhenToUse: "Measuring browser presentation"
---

# Chromium guest framebuffer experiment

Run these steps in a tmux shell in the prepared Genode source checkout on the lab host. Use private scratch space, a fresh run name and exclusive access to the test guest lock. The example assumes the existing desk-hw image and the source-built Chromium response file used by GENODE-010. The scripts do not modify either artifact.

```bash
cd ~/code/others/sculpt-lab/source
r=~/code/wesen/2026-12-15--genode-falkon-sel4/ttmp/2026/12
h=$(realpath "$r"/18/GENODE-015--*)
s="$h/scripts/06-pixels"
tmp=$(mktemp -d /dev/shm/genode15pixels.XXXXXXXX)
name=px15repeat
mkdir -p "$h/sources/local/pixels" "$h/sources/local/pixels/$name-results"
bash "$s/build.sh" "$tmp"
flock /tmp/genode15-qemu.lock python3 -B "$s/run.py" "$tmp" "$name"
python3 -B "$s/check.py" "$h/sources/local/pixels/$name" \
    "$h/sources/local/pixels/$name-results"
```

## Implementation

The private build links the existing GENODE-010/sources/local/observed/browser.rsp objects with one modified host translation unit from build/headless-lab/early/wb04-snapshot/repos/gems/experiments/web_browser/src/app/web_browser/main.cc. The browser and V8 objects are from the prepared source build. The application is installed in a private copy of the third ext2 partition of desk-hw.img. The packer checks the replacement with debugfs, cmp and e2fsck. The launcher is GENODE-010/scripts/03-boot.sh with host CPU, two KVM vCPUs, 8192 MiB memfd, snapshot mode and the 1920 by 1080 display.

In the test executable only, F9 selects the original full copy and F10 selects row comparison. The next frame always performs a full copy. Window::present retains its existing extent checks and the unchanged toolbar path. For content frames, Window::paint compares rows with GENODE-014/scripts/damage.h, writes only changed rows, and calls refresh on one enclosing vertical interval. Widely separated changed rows may still refresh every row. For a frame with no changes there is no refresh call. A post-copy check compares each destination row to the supplied source, ignoring padding. Its cost is outside the two guest timing windows. The same verification runs for both modes.

F7 runs a separate deterministic test against a second attachment of the existing framebuffer capability. The source stride includes one extra pixel. The first update invalidates all rows. The tests cover padding-only changes, changes at both edges, disjoint changes, a one-row rotation, changes to every row and restoration of the original content. The mapping test reattaches the current dataspace and does not exercise a resize of the Chromium viewport.

## Live replay and measurements

A host HTTP server bound to loopback serves fixture.html through the QEMU user network. The guest Chromium page draws a 1024 by 932 canvas. After returning to a uniform background the script sends R (reset), 1 (first row), 2 (last row), 3 (both edges), 4 (scroll canvas by the toolbar height) and 5 (full repaint). It runs full, selective, selective, full to expose order effects. The two passes per policy are descriptive. They cannot establish a general latency improvement.

- frames.csv contains the serial callback measurements, including warm-up frames after switching modes. A nonempty key identifies frames in the measured live sequences. Unsuffixed byte counts are logical payload bytes. Writes are exact. Reads are bounded because memcmp can exit early on unequal rows. For each unchanged row the comparison reads two rows. For each changed row it may inspect two rows in addition to the source read during the copy. Neither bound includes the out-of-band verification pass or compositor reads.
- Elapsed times use guest LFENCE/RDTSC/LFENCE deltas and the kernel-reported TSC frequency. The copy interval includes row comparison where enabled. The refresh interval measures the time to return from refresh, including any preemption. It cannot measure completion at the display. The unchanged case pays timer overhead without entering the refresh RPC.
- events.csv reports the start of the last unchanged QMP capture and the end of the first changed one, relative to injecting a key. Each capture can span a change. The bounds include input dispatch, Chromium, the guest compositor and QEMU display capture. The CPU column reports QEMU process CPU including guest execution over this interval, sampled with the GENODE-010 host sampler. It includes other components and capture work. The process clock is coarse and the first-change observation is sampled.
- Settled images are captured separately after one second, following the existing desk smoke test’s input pacing. Their digest covers only the page area from (32,114) inclusive to (1056,1046) exclusive. This removes independent Folio status, the frame decorations and the toolbar. check.py verifies the per-key page digests across all four passes, framebuffer row comparisons and refresh behavior.
- The raw screen dumps and full console stay under sources/local/pixels. The ticket stores compact serial output and representative captures in sources/06-pixels. No experimental mode is enabled in the default browser.
