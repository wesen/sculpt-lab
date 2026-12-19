#!/bin/bash
# Boot in the Genode worktree. A named qcow2 overlay also permits a cold boot.
set -euo pipefail
# Interactive shortcut from the lab directory (try-web [--sel4|--fast|--trace] [vCPUs]).
# Headless: IMAGE NAME [OVERLAY [CPUS]]. Use an empty overlay for a snapshot.
cpus=2
display=none
machine=q35,accel=kvm
extra=()
ram=8192
if (( $# < 2 )) || [[ $1 == --sel4 || $1 == --trace || $1 == --fast ]]; then
    image=../desk-hw.img
    if [[ ${1:-} == --sel4 ]]; then
        image=../desk-budget.img
        shift
    elif [[ ${1:-} == --fast ]]; then
        image=../desk-grow14.qcow2
        shift
    elif [[ ${1:-} == --trace ]]; then
        image=../desk-observed.img
        shift
    fi
    (( $# <= 1 )) || exit 2
    cpus=${1:-$cpus}
    [[ $cpus =~ ^([1-9]|1[0-6])$ ]] || {
        echo "Usage: try-web [--sel4|--fast|--trace] [vCPUs 1..16]" >&2
        exit 2
    }
    scripts=$(dirname "$(realpath "$0")")
    cd "$(dirname "$0")/source"
    test -s "$image"
    test ! -e ../web.sock
    exec tmux -L sculpt-web new-session -d -s web -- \
        python3 -B "$scripts/10-serial/profile.py" web --window --memfd --image "$image" --cpus "$cpus"
else
    image=$1
    name=$2
    cpus=${4:-$cpus}
    ram=${5:-$ram}
    display=${8:-none}
    if [[ -n ${9:-} ]]; then
        extra+=(-S -gdb "unix:$9,server=on,wait=off")
    fi
    if [[ ${6:-demand} == memfd || ${6:-demand} == memfd-prealloc ]]; then
        machine+=,memory-backend=ram
        options=""
        if [[ $6 == memfd-prealloc ]]; then
            options=",prealloc=on,prealloc-threads=$cpus"
        fi
        extra+=(-object "memory-backend-memfd,id=ram,size=${ram}M$options")
    fi
    if [[ ${6:-demand} == prealloc ]]; then
        machine+=,memory-backend=ram
        extra+=(-object "memory-backend-ram,id=ram,size=${ram}M,prealloc=on,prealloc-threads=$cpus")
    fi
    if [[ -n ${7:-} ]]; then
        extra+=(-qmp "unix:$7,server=on,wait=off")
    fi
fi
test -s "$image"
test ! -e "../$name.sock"
format=raw
if [[ $image == *.qcow2 ]]; then format=qcow2; fi
drive="file=$image,format=$format,snapshot=on"
if [[ -n ${3:-} ]]; then
    if [[ ! -f $3 ]]; then
        qemu-img create -f qcow2 -F "$format" -b "$(realpath "$image")" "$3"
    fi
    drive="file=$3,format=qcow2"
fi
serial=(-serial stdio)
if [[ ${10:-} == studio || ${10:-} == fleet ]]; then serial+=(-serial "unix:../$name.operator,server=on,wait=off"); fi
nic=user,model=e1000
if [[ ${10:-} == notebook ]]; then nic+=,hostfwd=tcp:127.0.0.1:8080-:80; fi
if [[ ${10:-} == studio ]]; then nic+=,hostfwd=tcp:127.0.0.1:8081-:80; fi
if [[ ${10:-} == fleet ]]; then nic+=,hostfwd=tcp:127.0.0.1:8082-:80; fi
exec qemu-system-x86_64 -machine "$machine" "${extra[@]}" -cpu host \
    -smp "$cpus" -m "$ram" -vga none -device VGA,xres=1920,yres=1080 \
    -drive "$drive" -nic "$nic" \
    "${serial[@]}" -display "$display" -monitor unix:../"$name".sock,server=on,wait=off
