set probe_root [file normalize [file join [file dirname [info script]] ../../sources/local/rom]]
proc install_server {cmd op} {
    global probe_root
    if {[lindex $cmd 3] ne "[run_dir]/genode/core.elf"} {return}
    set to [run_dir]/genode/cached_fs_rom
    if {![file isfile $to]} {error "No cached_fs_rom in boot modules"}
    copy_file $probe_root/bin/cached_fs_rom $to
    puts "Staged transfer probe [exec sha256sum $to]"
}
trace add execution build_core enter install_server
