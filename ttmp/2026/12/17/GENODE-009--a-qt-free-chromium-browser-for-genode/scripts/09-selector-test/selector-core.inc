# Genode run-tool include for this experiment only. The "build_core" call
# follows the depot import and the assembly of the ordinary boot modules.
# Leave the run tool's optional, separate debug link alone.
set selector_core [file normalize [file join [file dirname [info script]] \
    ../../sources/local/selectors/core/sel4/core-sel4.a.stripped]]
proc stage_selector_core {invocation operation} {
    global selector_core
    set archive [lindex $invocation 1]
    if {$archive eq "debug/core-sel4.a"} { return }
    if {![have_spec x86_64] || $archive ne "[run_dir]/genode/core-sel4.a"} {
        error "Expected the x86-64 seL4 core in the private run directory"
    }
    puts "Selector test original [exec sha256sum $archive]"
    copy_file $selector_core $archive
    puts "Selector test staged   [exec sha256sum $archive]"
}
trace add execution build_core enter stage_selector_core
