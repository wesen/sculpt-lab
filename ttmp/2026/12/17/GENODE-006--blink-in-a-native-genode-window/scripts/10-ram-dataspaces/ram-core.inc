# Reuse the tested final-link hook. Select only this private diagnostic core.
set ram_probe_dir [file dirname [info script]]
source [file join $ram_probe_dir \
    ../../../GENODE-009--a-qt-free-chromium-browser-for-genode/scripts/09-selector-test/selector-core.inc]
set selector_core [file normalize [file join $ram_probe_dir \
    ../../sources/local/ram-dataspaces/core/sel4/core-sel4.a.stripped]]
