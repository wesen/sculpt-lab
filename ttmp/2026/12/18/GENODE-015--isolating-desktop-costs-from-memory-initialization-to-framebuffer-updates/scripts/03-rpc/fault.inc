    // Only the client uses these fixed addresses in our minimal guest.
    // A separate sentinel mapping flushes the counter after each batch.
    static unsigned long observed;
    addr_t const va = pager.fault_addr();
    if (va >= 0x20000000UL && va < 0x20200000UL)
        __atomic_fetch_add(&observed, 1UL, __ATOMIC_RELAXED);
    if (va == 0x20600000UL) {
        Genode::log("RPC15 faults count=",
                    __atomic_exchange_n(&observed, 0UL, __ATOMIC_RELAXED));
    }
