#!/bin/bash
# Run from the private directory on uu, inside tmux started with its own TMUX_TMPDIR and PATH.
set -euo pipefail
sha256sum -c boot-images.sha256
uptime
bin/qemu-system-x86_64 --version
lscpu | grep 'Model name'
replay=$(realpath 19/GENODE-049--*/scripts/01-replay.py)
cd source
for trial in "${@}"; do
    case "$trial" in
        uuslab59?) image=slab59.img;;
        uujem59?) image=fine59.img;;
        *) exit 2;;
    esac
    # The guest may have quit before the recorder released its exclusive operator lock.
    flock /tmp/genode-fleet.lock true
    echo "Starting $trial"
    date
    python3 -B "$replay" "$trial" "../$image" --hold-stop
    flock /tmp/genode-fleet.lock true
    uptime
    echo "Finished $trial"
done
echo PASS
