#!/bin/bash
# Two paired boots, reversing order in the second pair.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
driver=$(realpath "$here"/../../GENODE-049--*/scripts/01-replay.py)
out="$here/../sources/local"
for entry in ctrl54:a slab54:b slab54:c ctrl54:d; do
  id="lat54${entry#*:}"
  # One hundred calls give five observations in the upper 5% per boot.
  python3 -B "$driver" "$id" "$out/${entry%:*}.img" --status-calls 100
  while tmux has-session -t "=$id" 2>/dev/null; do sleep 1;done
done
