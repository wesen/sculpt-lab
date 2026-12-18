---
Title: "Resume the Genode x86-64 build on uu.local"
Ticket: GENODE-010
Status: active
Topics: [genode]
DocType: reference
Intent: long-term
Owners: []
RelatedFiles: []
ExternalSources: []
Summary: "Resume the Genode x86-64 build on uu.local"
LastUpdated: 2026-12-17T19:23:13-05:00
---

# Resume the Genode x86-64 build on uu.local

These scripts target the existing GN output in build/blink/out, the Genode 25.05 SDK with GCC 14.2.0, Ubuntu Noble locally and Jammy on uu.local. Run from the source root. Use a trusted SSH host with an already verified host key. Source is preprocessed locally, sent to the desktop and returned as an object. Host tools, generation and linking stay local.

Set D to this ticket's absolute scripts/09-distcc path. With Ninja stopped, run the following inside tmux. Skip stage.sh if the remote directory recorded in build/remote/server still exists and the compiler is staged.

```sh
bash "$D/stage.sh"
bash "$D/build.sh"
```

The current build log is in sources/uu-build01.log. Inspect progress with `grep '^\[' sources/uu-build01.log | tail` from the ticket. Inspect the worker with `ssh uu.local 'ps -C ld-linux-x86-64.so.2 -o comm,pcpu,rss'`. The remote compiler appears under the loader name.

The Jammy package checks for system compiler symlinks even on a pipe. The package switch --enable-tcp-insecure skips that check. Use this command only with --inetd inside the authenticated SSH session. It inherits SSH streams and exits after a job. Do not run it as a listening service. The worker script requests DISTCC_CMDLIST with the two SDK drivers. No system service is installed. The temporary directory can disappear at reboot. Re-run staging in that case.

The original build.ninja and SDK stay untouched. graph.py clones the two target compile rules in a separate graph. It freezes already built paths once in uu/local-objects, leaving host actions unchanged. Preserve that file across restarts of this output tree. After rerunning GN, run build.sh again to regenerate the alternate graph. Running ordinary Ninja will rebuild objects whose command now differs. Never run both graphs concurrently in this tree.

For a repeat of the object comparison run `bash "$D/compare.sh"` from the source root with the worker staged and the local V8 jumbo 5 reference present. Probe outputs go to build/remote.
