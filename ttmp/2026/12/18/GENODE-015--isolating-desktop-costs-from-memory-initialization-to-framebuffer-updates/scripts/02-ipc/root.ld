ENTRY(_start)
PHDRS { text PT_LOAD FLAGS(5); data PT_LOAD FLAGS(6); }
SECTIONS {
    . = 0x2000000;
    program = .;
    .text : { *(.entry) *(.text*) *(.rodata*) } :text
    . = ALIGN(4096);
    shared_start = .;
    .server : { *(.server) } :text
    . = ALIGN(4096);
    .stamp : { *(.stamp) } :data
    . = ALIGN(4096);
    shared_end = .;
    .data : { *(.data*) } :data
    .bss : { *(.bss*) . = ALIGN(4096); . += 16384; client_stack_end = .; } :data
    server_stack_end = shared_end + 4096;
    ASSERT((shared_start >> 21) == ((server_stack_end - 1) >> 21), "one page table required")
    /DISCARD/ : { *(.note*) *(.eh_frame*) *(.comment*) }
}
