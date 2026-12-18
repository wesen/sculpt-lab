#!/bin/bash
# Supply the prepared host tools and an empty private root to the guest compiler.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
work=$(realpath "$here/../sources/local/work")
node=/home/manuel/.nvm/versions/node/v24.18.0
python=/home/manuel/.pyenv/versions/3.13.2
mkdir -p "$work/build/home"
args=()
if [[ $1 == --remote ]]; then
    args+=(--ro-bind "$work/build/remote/passwd" /etc/passwd)
    shift
fi
exec bwrap --die-with-parent --unshare-net --clearenv \
    --ro-bind /usr /usr --ro-bind /bin /bin --ro-bind /lib /lib --ro-bind /lib64 /lib64 \
    --ro-bind /etc/alternatives /etc/alternatives --ro-bind /etc/ld.so.cache /etc/ld.so.cache \
    --dev /dev --proc /proc --tmpfs /tmp --bind "$work" /work \
    --ro-bind "$PWD/build/utils" /work/build/utils --ro-bind "$PWD/build/venv" /work/build/venv \
    --ro-bind "$node" /node --ro-bind "$python" "$python" \
    --setenv npm_config_offline true \
    --setenv HOME /work/build/home --setenv LC_ALL C.UTF-8 --setenv PYTHONDONTWRITEBYTECODE 1 \
    --setenv PATH /work/build/venv/bin:/node/bin:/usr/local/bin:/usr/bin:/bin \
    "${args[@]}" --chdir /work "$@"
