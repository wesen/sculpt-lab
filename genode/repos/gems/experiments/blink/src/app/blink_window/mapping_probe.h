/* Only the diagnostic executable wraps its direct calls. Calls made by
 * jemalloc inside libc do not cross this link boundary. */
#include <sys/mman.h>
#include <base/mutex.h>
namespace {
struct Mapping {
    void *start;
    size_t bytes;
#ifdef FLEET_PAGE_ACTIVITY
    Genode::addr_t site;
#endif
};
// Each live anonymous mapping owns a cap. Fleet budgets 2048 caps per view.
Mapping mappings[2048] {};
Genode::Mutex map_mutex;
unsigned dropped;
void report_mappings()
{
    Genode::Mutex::Guard guard(map_mutex);
    size_t bytes=0;
    unsigned n=0;
    for (auto const &m : mappings) if (m.bytes) { bytes+=m.bytes; ++n; }
    Genode::log("ANON bytes=",bytes," maps=",n," dropped=",dropped);
}
}
extern "C" void *__real_mmap(void *,size_t,int,int,int,off_t);
extern "C" int __real_munmap(void *,size_t);
extern "C" void *__wrap_mmap(void *a,size_t len,int prot,int flags,int fd,off_t offset)
{
    void *p=__real_mmap(a,len,prot,flags,fd,offset);
    if (p==MAP_FAILED || !(flags & MAP_ANON)) return p;
    Genode::Mutex::Guard guard(map_mutex);
    for (auto &m : mappings) if (!m.bytes) {
        m={p,(len+4095UL)&~4095UL
#ifdef FLEET_PAGE_ACTIVITY
           ,Genode::addr_t(__builtin_return_address(0))
#endif
        };
        return p;
    }
    ++dropped;
    return p;
}
extern "C" int __wrap_munmap(void *a,size_t len)
{
    Genode::Mutex::Guard guard(map_mutex);
    int ret=__real_munmap(a,len);
    if (!ret)
        for (auto &m : mappings) if (m.bytes && m.start==a) { m={}; break; }
    return ret;
}
