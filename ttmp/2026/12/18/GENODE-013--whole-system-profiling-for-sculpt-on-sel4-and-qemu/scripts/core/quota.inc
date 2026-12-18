if {![info exists ::desktop_hw]} { source [file join [file dirname [info script]] phase-core.inc] }
proc reserve_rom {cmd code result op} {
    set dest [lindex $cmd 2]
    if {$code != 0 || ![string match */model/option/sculpt $dest]} { return }
    set fd [open $dest r]
    set body [read $fd]
    close $fd
    if {[regsub -all -line {^(\+ child depot_rom [^\n]*ram: )24M} $body {\1416M} updated] != 1} {
        error "Expected one depot_rom budget in $dest"
    }
    if {[info exists ::reserve_caps]} {
        if {[regsub -all -line {^(\+ child depot_rom [^\n]*caps: )200} $updated {\1464} updated] != 1} {
            error "Expected depot_rom caps in $dest"
        }
        puts "Reserved 464 caps for depot_rom"
    }
    set fd [open $dest.new w]
    puts -nonewline $fd $updated
    close $fd
    file rename -force $dest.new $dest
    puts "Reserved 416M for depot_rom in $dest"
}
trace add execution copy_config leave reserve_rom
