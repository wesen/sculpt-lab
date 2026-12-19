#!/bin/bash
# From the source root, compare the public source overlay to the pinned Genode tree.
set -euo pipefail
repo=$(realpath "$1")
here=$(dirname "$(realpath "$0")")
mkdir -p "$here/../sources/local"
check=$(mktemp -d "$here/../sources/local/apply-XXXXXXXX")
test "$(git rev-parse HEAD^{tree})" = "$(cat "$repo/TREE")"
git clone -q --shared --no-checkout "$PWD" "$check"
git -C "$check" switch --detach "$(cat "$repo/UPSTREAM")"
"$repo/apply.sh" "$check"
git -C "$check" write-tree
