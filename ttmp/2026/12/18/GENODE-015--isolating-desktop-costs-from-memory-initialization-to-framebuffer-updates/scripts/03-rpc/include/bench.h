#pragma once
#include <session/session.h>
#include <dataspace/capability.h>

struct Bench : Genode::Session
{
    // One complete executable fill took 97 packet replies in GENODE-014.
    static constexpr unsigned count = 97;
    static constexpr unsigned page = 4096;
    static constexpr unsigned pages = 512; // 2 MiB, round up 2,095,584-byte packet
    static constexpr unsigned CAP_QUOTA = 3; // same as Rom_session
    static char const *service_name() { return "Rpc15"; }
    GENODE_RPC(Rpc_empty, void, empty);
    GENODE_RPC(Rpc_echo, unsigned, echo, unsigned);
    GENODE_RPC(Rpc_fetch, Genode::Dataspace_capability, fetch, unsigned);
    GENODE_RPC_INTERFACE(Rpc_empty, Rpc_echo, Rpc_fetch);
};
