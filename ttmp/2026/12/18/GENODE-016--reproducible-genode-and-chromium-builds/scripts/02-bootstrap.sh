#!/bin/bash
# From sculpt-lab/source. Only input archives and host tools may be reused.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
local=$here/../sources/local
work=$PWD/build/clean16
pin=fe65bf67fd33698c336ac0d78bed4b3822261492
public=../genode-26.10/public
mkdir -p "$local"
sha256sum --check "$here/inputs.sha256"
mkdir "$work"
ln -s "$work" "$local/work"
git archive "$pin" | tar -x -C "$work"
overlay=repos/gems/experiments/blink/patches/third_party/openscreen/src/platform/base/error.h.patch
install -D -m644 "$here/openscreen.patch" "$work/$overlay"
install -D -m644 "$here/libphonenumber.patch" "$work/repos/gems/experiments/blink/patches/third_party/libphonenumber/BUILD.gn.patch"
install -D -m644 "$here/distiller.patch" "$work/repos/gems/experiments/blink/patches/components/resources/components_resources.grd.patch"
install -D -m644 "$here/speech-guard.patch" "$work/repos/gems/experiments/blink/patches/content/browser/browser_main_loop.h.patch"
install -D -m644 "$here/signin-namespace.patch" "$work/repos/gems/experiments/blink/patches/components/password_manager/core/browser/sync_credentials_filter.cc.patch"
install -D -m644 "$here/field-id.patch" "$work/repos/gems/experiments/blink/patches/components/autofill/core/common/unique_ids.h.patch"
install -D -m644 "$here/autofill-jumbo.patch" "$work/repos/gems/experiments/blink/patches/components/autofill/core/browser/BUILD.gn.patch"
install -D -m644 "$here/autofill-strike.patch" "$work/repos/gems/experiments/blink/patches/components/autofill/core/browser/strike_databases/strike_database_base.h.patch"
install -D -m644 "$here/autofill-body.patch" "$work/repos/gems/experiments/blink/patches/components/autofill/core/browser/data_model/autofill_i18n_api.cc.patch"
install -D -m644 "$here/autofill-header.patch" "$work/repos/gems/experiments/blink/patches/components/autofill/core/browser/data_model/autofill_i18n_api.h.patch"
install -D -m644 "$here/autofill-client.patch" "$work/repos/gems/experiments/blink/patches/components/autofill/core/browser/autofill_client.h.patch"
install -D -m644 "$here/autofill-resources.patch" "$work/repos/gems/experiments/blink/patches/components/resources/components_scaled_resources.grd.patch"
install -D -m644 "$here/search_engine_choice_service.patch" "$work/repos/gems/experiments/blink/patches/components/search_engines/search_engine_choice/search_engine_choice_service.h.patch"
install -D -m644 "$here/url_utils.patch" "$work/repos/gems/experiments/blink/patches/components/dom_distiller/core/url_utils.h.patch"
install -D -m644 "$here/uuid_index.patch" "$work/repos/gems/experiments/blink/patches/components/bookmarks/browser/uuid_index.h.patch"
install -D -m644 "$here/plus_address_types.patch" "$work/repos/gems/experiments/blink/patches/components/plus_addresses/plus_address_types.h.patch"
install -D -m644 "$here/ranker_example_util.patch" "$work/repos/gems/experiments/blink/patches/components/assist_ranker/ranker_example_util.cc.patch"
printf '%s\n' "$pin" > "$local/revision"
mkdir -p "$work/build/headless-lab/downloads" "$work/build/utils" "$work/build/venv"
cp build/headless-lab/downloads/{invalidation,libphonenumber,omnibox-common,policy-resources,sync,third_party-libphonenumber,translate}.tar.gz "$work/build/headless-lab/downloads/"
for path in cproc/api/{libc/2026-10-27,stdcxx/2026-09-28,nss3/2025-05-26,expat/2026-10-13,mesa-minimal/2026-10-13} cproc/src/qt6_webengine/2026-10-27-a; do
    dest=$work/depot/${path%/*}
    mkdir -p "$dest"
    tar -xJf "$public/$path.tar.xz" -C "$dest"
done
test ! -e "$work/depot/cproc/bin"
echo "Unpacked the pinned source and target headers"
bash "$here/03-isolate.sh" python3 -B repos/gems/experiments/native_html/build-v8.py --prepare-only
