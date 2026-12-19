// Host fixture for the production allocator. Track attachment addresses,
// capabilities and offsets. Linux supplies ordinary writable memory for
// the bzero path. There is no actual Genode mapping or quota transfer here.
#include <cassert>
#include <bitset>
#include <cstring>
#include <iostream>
#include <map>
#include <optional>
#include <sys/mman.h>

namespace Genode {
using addr_t = unsigned long;
struct Noncopyable { };
struct Env { int pd_session_cap(){ return 0; } int rm(){ return 0; } };
struct Mutex { struct Guard { Guard(Mutex &){} }; };
struct Ram_quota { size_t bytes; };
struct Cap_quota { size_t caps; };
struct Ram_dataspace_capability {
    unsigned id = 0;
    bool valid() const { return id != 0; }
};
std::map<unsigned, size_t> live;
struct Range { size_t size, offset; bool use_at; addr_t at; bool executable, writeable; };
std::map<addr_t, std::pair<unsigned, size_t>> attached;
bool fail_alloc = false;
addr_t fail_at = ~0UL;
struct Pd_session_client {
    Pd_session_client(int) {}
    struct Result {
        unsigned id;
        void with_result(auto accept, auto reject) {
            if (id) accept(Ram_dataspace_capability{id});
            else reject(0);
        }
    };
    Result alloc_ram(size_t n) {
        static unsigned next;
        if (fail_alloc) return {0};
        live[++next] = n;
        return {next};
    }
    void free_ram(Ram_dataspace_capability cap) {
        for (auto const &e : attached) assert(e.second.first != cap.id);
        assert(live.erase(cap.id) == 1);
    }
};
struct Rm_connection {
    Rm_connection(Env &) {}
    size_t create(size_t bytes) { return bytes; }
    struct Upgrade { Ram_quota ram; Cap_quota caps; };
    void upgrade(Upgrade) {}
};
struct Region_map_client {
    size_t n;
    Region_map_client(size_t bytes) : n(bytes) {}
    size_t dataspace() { return n; }
    struct Result { bool ok() { return success; } bool success; };
    Result attach(Ram_dataspace_capability cap, Range r) {
        if (r.at == fail_at) return {false};
        assert(r.writeable && !r.executable && r.use_at);
        assert(r.size == 4096 && r.offset + r.size <= live.at(cap.id));
        assert(attached.emplace(r.at, std::pair{cap.id, r.offset}).second);
        return {true};
    }
    void detach(addr_t at) { assert(attached.erase(at) == 1); }
};
struct Attached_dataspace {
    void *ptr;
    size_t n;
    Attached_dataspace(int, size_t bytes): n(bytes) {
        ptr = mmap(nullptr, n, PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0);
        assert(ptr != MAP_FAILED);
    }
    ~Attached_dataspace() { assert(!munmap(ptr, n)); }
    template<class T> T *local_addr(){ return static_cast<T *>(ptr); }
};
template<size_t N> struct Bit_array {
    std::bitset<N> bits;
    bool get(size_t i, size_t n) const {
        while (n--) if (bits.test(i++)) return true;
        return false;
    }
    void set(size_t i, size_t n) { assert(n == 1 && !bits.test(i)); bits.set(i); }
    void clear(size_t i, size_t n) { assert(n == 1 && bits.test(i)); bits.reset(i); }
};
template<class T> struct Constructible : std::optional<T> {
    bool constructed() { return this->has_value(); }
    void construct(Env &e) { this->emplace(e); }
    void destruct() { this->reset(); }
};
void bzero(void *p, size_t n){ std::memset(p, 0, n); }
void log(auto... args){ (std::cout << ... << args) << '\n'; }
}

#include <pool.cc>

int main()
{
    Env env;
    init_chromium_pool(env);
    auto base = genode_pa_reserve(POOL);
    assert(base && !(base % POOL));
    auto at = [&](size_t p){ return state().pool->at(p); };
    auto change = [&](size_t p, size_t n, bool accessible){
        return genode_pa_set(base + PAGE * p, PAGE * n, accessible);
    };
    auto edge = PER_CHUNK;
    assert(change(edge - 2, 1, true) == 1);
    assert(live.size() == 1 && live.begin()->second == CHUNK);
    fail_alloc = true;
    assert(change(edge - 2, 3, true) == -1);
    fail_alloc = false;
    assert(live.size() == 1 && attached.size() == 1 && attached.count(at(edge - 2)));
    fail_at = at(edge);
    assert(change(edge - 2, 3, true) == -1);
    fail_at = ~0UL;
    assert(live.size() == 1 && attached.size() == 1 && attached.count(at(edge - 2)));
    assert(change(edge - 2, 3, true) == 1);
    assert(live.size() == 2 && attached.size() == 3);
    assert(attached.at(at(edge - 1)).second == CHUNK - PAGE);
    assert(attached.at(at(edge)).second == 0);
    auto *last = reinterpret_cast<unsigned char *>(base + CHUNK - 1);
    *last = 1;
    assert(change(edge - 1, 1, false) == 1);
    assert(!*last && live.size() == 2);
    assert(change(edge - 2, 1, false) == 1);
    assert(live.size() == 1);
    assert(change(PAGES - 1, 1, true) == 1);
    assert(attached.at(at(PAGES - 1)).second == CHUNK - PAGE);
    report_chromium_pool();
    assert(genode_pa_zero(base + POOL - SUPER, SUPER) == 1);
    assert(live.size() == 1);
    assert(genode_pa_release(base, POOL) == 1);
    assert(live.empty() && attached.empty());
    std::cout << "PASS chunk=" << CHUNK << " offsets, release, partial clear, rollback, last page\n";
}
