#include <base/component.h>
#include <base/attached_ram_dataspace.h>
#include <os/static_root.h>
#include <bench.h>
using namespace Genode;

struct Rpc15_service : Rpc_object<Bench, Rpc15_service>
{
    Attached_ram_dataspace shared;
    Dataspace_capability fresh[count];
    Rpc15_service(Env &env) : shared(env.ram(), env.rm(), page * pages)
    {
        for (unsigned i = 0; i < pages; ++i)
            shared.local_addr<unsigned>()[i * page/sizeof(unsigned)] = i+1;
        for (auto &ds : fresh)
            ds = env.ram().alloc(page);
    }
    void empty() { }
    unsigned echo(unsigned x) { return x + 1; }
    Dataspace_capability fetch(unsigned index) {
        return index < count ? fresh[index] : Dataspace_capability(shared.cap());
    }
};

void Component::construct(Env &env)
{
    static Rpc15_service service(env);
    static Static_root<Bench> root(env.ep().manage(service));
    log("RPC15 server initialized caps=", env.pd().stats().caps.used.value);
    env.parent().announce(env.ep().manage(root));
}
