# OVMF reserved [0x800000, 0x808000) on the q35 8 GiB USB test.
# Choose the first 2 MiB boundary above that region for this particular VM.
proc bootstrap_link_address { } { return 0x00a00000 }
proc boot_output { } { return "serial serial_fallback" }
