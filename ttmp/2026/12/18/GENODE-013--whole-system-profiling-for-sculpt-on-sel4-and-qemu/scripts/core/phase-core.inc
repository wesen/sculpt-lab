set root [file normalize [file join [file dirname [info script]] ../../../..]]
source [lindex [glob [file join $root 17 GENODE-009--* scripts 09-selector-test selector-core.inc]] 0]
set selector_core [file normalize [file join [file dirname [info script]] ../../sources/local/core/core/sel4/core-sel4.a.stripped]]
