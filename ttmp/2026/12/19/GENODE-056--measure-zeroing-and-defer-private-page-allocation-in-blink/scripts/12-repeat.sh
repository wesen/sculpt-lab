#!/bin/bash
# Repeat in reverse order. Byte-identical boot media, fresh overlays and services.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
out=$(realpath "$here/../sources/local")
replay=$(realpath "$here"/../../GENODE-049--*/scripts/01-replay.py)
if [[ $# == 0 ]];then set -- paged56 eager56; fi
for trial do
    [[ "$trial" == paged56 || "$trial" == eager56 ]]
    name=${trial}r
    sha256sum "$out/$trial.img"
    python3 -B "$replay" "$name" "$out/$trial.img" --hold-stop
    while tmux has-session -t "=$name" 2>/dev/null; do sleep 1; done
    python3 -B "$here/06-export.py" "$name"
    python3 -B "$here/08-verify.py" "$name"
    if [[ "$name" == paged56r ]];then python3 -B "$here/09-controls.py" "$name"; fi
done
