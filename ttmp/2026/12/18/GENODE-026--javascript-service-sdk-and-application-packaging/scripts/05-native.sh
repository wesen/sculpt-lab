#!/bin/bash
set -euo pipefail
bin=depot/lab/bin/x86_64
for elf in js_service records blink_window desktop_shell; do sha256sum "$bin/$elf/local/$elf";done
