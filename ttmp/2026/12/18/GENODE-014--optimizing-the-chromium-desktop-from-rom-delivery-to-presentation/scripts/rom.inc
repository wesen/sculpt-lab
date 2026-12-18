set here14 [file normalize [file dirname [info script]]]
source [lindex [glob [file join $here14 ../.. GENODE-013--* scripts core caps.inc]] 0]
proc stage_rom_probe {cmd op} {
    global here14
    if {[lindex $cmd 1] eq "debug/core-sel4.a"} {return}
    set to [run_dir]/genode/cached_fs_rom
    if {![file isfile $to]} {error "Missing cached_fs_rom in boot modules"}
    set src [file normalize [file join $here14 ../sources/local/build/bin/cached_fs_rom]]
    puts "Original ROM server [exec sha256sum $to]"
    copy_file $src $to
    puts "Staged ROM probe [exec sha256sum $to]"
}
trace add execution build_core enter stage_rom_probe
