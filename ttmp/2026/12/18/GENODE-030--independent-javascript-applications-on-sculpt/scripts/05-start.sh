#!/bin/bash
# Initial operator smoke test on a new overlay, from the Genode root.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
sdk=repos/gems/experiments/workspace/studio
serial="$here/../sources/local/$1.serial"
# Same boot guard as GENODE-026.
until grep -qs 'Fleet ready packages=' "$serial";do (( SECONDS < 300 ))||exit 1;sleep 1;done
studio_command(){ "$sdk/studio" --socket "../$1.operator" "${@:2}"; }
studio_command "$1" list
for app in tasks tally reader;do
  studio_command "$1" install "$sdk/apps/$app"
  studio_command "$1" start "$app"
done
studio_command "$1" inspect tasks
