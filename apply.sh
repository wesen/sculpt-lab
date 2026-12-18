#!/bin/sh
# Apply the overlay to a disposable upstream checkout. Leave the changes staged.
set -eu
root=$(cd "$(dirname "$0")" && pwd)
checkout=${1:?usage: ./apply.sh path-to-clean-genode-checkout}
test "$(git -C "$checkout" rev-parse HEAD)" = "$(cat "$root/UPSTREAM")" || {
    echo "Expected the Sculpt 26.10 commit recorded in UPSTREAM" >&2; exit 1;
}
test -z "$(git -C "$checkout" status --porcelain --ignored)" || {
    echo "Use a clean checkout without build products" >&2; exit 1;
}
cp -a "$root/genode/." "$checkout/"
git -C "$checkout" add -f -- .
test "$(git -C "$checkout" write-tree)" = "$(cat "$root/TREE")" || {
    echo "Overlay did not reproduce TREE" >&2; exit 1;
}
echo "Verified Sculpt Lab source tree"
