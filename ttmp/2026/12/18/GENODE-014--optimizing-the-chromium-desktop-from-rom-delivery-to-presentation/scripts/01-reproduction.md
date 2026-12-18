---
Title: Reproduce the Sculpt performance experiments
Ticket: GENODE-014
Status: active
Topics: [genode]
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Compiler, boot and framebuffer experiments with the Chromium desktop."
LastUpdated: 2026-12-18T14:27:00-05:00
WhatFor: "Local lab experiments"
WhenToUse: "Reproducing GENODE-014"
---

# GENODE-014 reproduction notes

Start in the prepared Genode worktree. Use a tmux shell. The existing lab already has the images. For a fresh series choose unused output and run names. Every file in this directory belongs to GENODE-014 except the two referenced earlier tools. Keep normal controls unchanged.

```bash
cd ~/code/others/sculpt-lab/source
root=~/code/wesen/2026-12-15--genode-falkon-sel4/ttmp/2026/12
obs=$(realpath "$root"/18/GENODE-013--*)
g=$(realpath "$root"/18/GENODE-014--*)
s=$g/scripts
bash "$s/audit.sh"
python3 -B "$s/test_phases.py"
bash "$s/cpu-pairs.sh" ../desk-budget.img study_ 1a 2a 2b 1b
python3 -B "$s/phases.py" study_{1a,2a,2b,1b}
```

## ROM experiment

Run the build first. It also creates the private make configuration used by the kernel experiment. The pack step needs an idle source checkout and scratch space for the disk readback. It applies and reverses the GENODE-013 manager patch during packaging. It is optional for the clock-only experiment. The hook stages a server into the run directory before the boot modules are linked. The reference and intervention use the same 41-file runtime manifest.

```bash
bash "$s/build-rom.sh"
bash "$obs/scripts/core/pack-reserve.sh" ../study-rom.img --caps "$s/rom.inc"
bash "$s/cpu-pairs.sh" ../study-rom.img studyrom_ 2a 2b
python3 -B "$s/phases.py" --transfers studyrom_2a
```

Use the transfer report on captures with complete pairs. For an interrupted series, query events for PERF rom= to locate the outstanding ID. The two incomplete ROM runs are preserved in sources/incomplete.txt.

## Kernel experiment

```bash
bash "$s/build-clock.sh"
bash "$s/clock-pairs.sh" studyclock
python3 -B "$s/phases.py" studyclock_2{a,b,c,d}
python3 -B "$s/limit-overlay.py" --clock ../desk-budget.img ../study-grow.qcow2
bash "$s/cpu-pairs.sh" ../study-grow.qcow2 studygrow_ 2a 2b
```

Both overlays use an absolute backing path. Keep the original immutable. The verified PC lab image has a 4 KiB ext2 block size. Its first twelve kernel data blocks are contiguous, followed by an indirect block and contiguous remaining bytes. The clock tool locates the complete original ELF in that layout, requires equal sizes and verifies both replacement ranges through QEMU. It does not implement a general filesystem writer. A new layout calls for repacking from source. The capability experiment requires exactly one matching ASCII option and changes the three digits in the managed maximum. The tar entry length stays fixed.

The experimental kernel reads the TSC between LFENCE instructions instead of serializing with CPUID twice. This changes ordering costs. It does not preserve all serialization semantics of CPUID, including waiting for prior stores to become globally visible. Treat it as an elapsed-time experiment on this guest CPU. Avoid comparing kernel utilization values as though both clocks had been calibrated identically. Use the independent host timeline for the performance claim. The stock and experimental kernels both carry an RWE LOAD segment in the ELF program headers. The private kernel inherits Genode's SMP and utilization settings and is outside any assurance claim for a verified configuration.

## Interactive and host tests

The installed `~/code/others/sculpt-lab/try-web --fast` selects ../desk-grow14.qcow2. To recreate that exact name in a fresh lab, substitute it for ../study-grow.qcow2 above. Use --sel4 for the original image. The plain launcher uses base-hw. Both use two vCPUs, KVM, memfd, and disposable disk writes. The following headless smoke test selects the fast image, assumes the initial component graph is open and sends input through the private HMP socket. It checks both frames, closes the graph and requests example.org. Inspect the resulting screenshots for focus, URL, page and fonts. Input delays allow the PS/2 events to be consumed and are excluded from boot measurements.

```bash
bash "$obs/scripts/check-launch.sh"
bash "$s/smoke.sh" newweb ../desk-grow14.qcow2
bash "$s/present.sh"
bash "$s/build-service.sh"
```

The last two scripts are host-side experiments. The C++ test verifies a candidate row-copy implementation against the original full-copy semantics. The service build compares native host sizes using the same standalone V8 archive. Neither changes the deployed application binaries.

## Comparing the visible menu with published boot times

Run `python3 -B "$s/menu.py" mymenu ../desk-grow14.qcow2 8192` from the lab source root. Use a fresh capture name. The script uses the existing recorder QMP API and Pillow to compare the Files and Components interior at the fixed desktop geometry. It terminates at the menu and does not measure application readiness. The two 4096 MiB controls produced session warnings. Keep the interactive default at 8192 MiB.

The C++ benchmark compares copies of 932 BGRA rows, with an unchanged top area and one padding pixel in each source row. Its synthetic all-row case changes the first byte of each row, favorable to early comparison exit. Rebuilds of the JS host use isolated depot directories and the same standalone V8 archive. Neither the host microbenchmark nor service sizes supply guest interaction timings.

## Primary base-hw desktop

Use the prepared source checkout and the same 41 binaries as the seL4 reference. Run inside tmux, with the checkout idle. The script verifies the staged binaries, reuses the existing base-hw build tree in private RAM-backed scratch space, applies the manager reset patch during packaging and restores the source on exit. The scratch directory contains a copy of the standard packer and checker so their build-relative readback also stays in RAM. The depot and toolchain are shared with the checkout. The seL4 core hook is excluded. The remaining deployment hook supplies the same 416 MiB and 464 caps as the reference. The final image is a sparse raw disk. Use a fresh path for a new candidate.

```bash
bash "$s/06-pack-hw.sh" ../candidate-hw.img
bash "$s/smoke.sh" candidateweb ../candidate-hw.img
bash "$obs/scripts/check-launch.sh"
```

The installed default is ../desk-hw.img. Run `bash "$s/06-pack-hw.sh"` without an argument to create it in a fresh prepared lab. A desktop boot with the default recorder uses `python3 -B "$root"/17/GENODE-010--*/scripts/10-serial/profile.py candidatehw --memfd` with an unused capture name. The three measured runs are in [primary-hw.txt](../sources/primary-hw.txt). The [guest screenshot](../sources/screenshots/primary14aweb-page.png) shows the site, remaining font gaps and the online Folio services.
