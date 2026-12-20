/* Optional PC base-hw diagnostic. No observer is present in the normal build. */
#pragma once
#include <hw_native_pd/client.h>
#include <base/attached_ram_dataspace.h>
#include <input/event.h>

namespace Page_activity {
using namespace Genode;
using A = Pd_session::Native_pd::Activity;
constexpr size_t page = 4096, span = page*512;
static uint64_t now()
{
    unsigned l,h;
    asm volatile ("lfence; rdtsc; lfence" : "=a"(l), "=d"(h) : : "memory");
    return (uint64_t(h)<<32)|l;
}

struct Count {
    size_t present=0, accessed=0, dirty=0;
    void update(unsigned bits) {
        present += !!(bits&A::PRESENT);
        accessed += !!(bits&A::ACCESSED);
        dirty += !!(bits&A::DIRTY);
    }
    void print(Output &o) const { Genode::print(o,present,"/",accessed,"/",dirty); }
};

struct Monitor {
    Env &env;
    unsigned sample=0, pulse=0, interval=4;
    bool periodic=false;
    Monitor(Env &e) : env(e) { }

    void check()
    {
        Hw_native_pd_client pd(env.pd().native_pd());
        Attached_ram_dataspace ds(env.ram(),env.rm(),3*page);
        volatile unsigned char *p=ds.local_addr<unsigned char>();
        auto read = [&](size_t n, bool reset) {
            addr_t a=addr_t(p)+n*page;
            auto r=pd.activity(a & ~(span-1),reset);
            return unsigned(r.state[(a%span)/page]) & (A::PRESENT|A::ACCESSED|A::DIRTY);
        };
        auto before=read(0,true);
        auto value=p[0];
        p[page]=value+1;
        auto r=read(0,false), w=read(1,false), hole=read(2,false);
        read(0,true);
        read(1,true);
        auto quiet=read(1,false);
        p[page]=value+2;
        auto again=read(1,false);
        log("ADTEST before=",before," read=",r," write=",w," third=",hole,
            " quiet=",quiet," again=",again);
    }

    void snapshot(bool clear, bool detail, addr_t raster, size_t length)
    {
        Hw_native_pd_client pd(env.pd().native_pd());
        ++sample;
        unsigned calls=0;
        Count all, rw, rx, paint, direct;
        size_t coarse=0;
        uint64_t walk=0;
        addr_t address=0;
        uint64_t const started=now();
        if (detail) log("ADRANGE ",sample," raster ",raster," ",length);
        do {
            auto const begin=now();
            A const a=pd.activity(address,clear);
            walk+=now()-begin;
            ++calls;
            if (a.granule==page) {
                /* One row covers 2 MiB. Each 64 KiB cell retains the three
                   exact counts for its 16 base pages, encoded in base 17. */
                char row[32*3+1] {};
                for (size_t j=0;j<32;++j) {
                    Count cell;
                    for (size_t k=0;k<16;++k) {
                        size_t i=j*16+k;
                        unsigned b=a.state[i];
                        if (!b) continue;
                        addr_t const at=address+i*page;
                        cell.update(b);
                        all.update(b);
                        if (b&A::WRITE) rw.update(b);
                        if (b&A::EXEC) rx.update(b);
                        if (at>=raster && at-raster<length) paint.update(b);
                    }
                    char const digits[]="0123456789abcdefg";
                    row[j*3]=digits[cell.present];
                    row[j*3+1]=digits[cell.accessed];
                    row[j*3+2]=digits[cell.dirty];
                }
                if (detail) log("ADMAP ",sample," ",address," ",static_cast<char const *>(row));
#ifdef FLEET_NATIVE
                Mutex::Guard guard(map_mutex);
                for (auto const &m:mappings) {
                    addr_t const start=addr_t(m.start);
                    if (!m.bytes || start>=address+span || start+m.bytes<=address) continue;
                    Count region;
                    for (addr_t x=max(start,address); x<min(start+m.bytes,address+span); x+=page) {
                        unsigned b=a.state[(x-address)/page];
                        region.update(b); direct.update(b);
                    }
                    if (detail) log("ADANON ",sample," ",start," ",m.bytes," ",m.site,
                                    " ",address," ",region);
                }
#endif
            } else if (a.granule) coarse+=a.granule;
            if (a.next && a.next<=address) { error("Activity cursor"); return; }
            address=a.next;
        } while (address);
        auto const elapsed=now()-started;
        log("ADTIME ",sample," reset=",unsigned(clear)," calls=",calls,
            " walk=",walk," elapsed=",elapsed," coarse=",coarse);
        log("ADCOUNT ",sample," all=",all," writable=",rw," executable=",rx,
            " raster=",paint," anon=",direct);
    }

    void timer(bool relay, addr_t raster, size_t bytes)
    {
        ++pulse;
#ifdef FLEET_ACTIVITY_REPLAY
        if (pulse==1 && relay) check();
        if (pulse==4 || pulse==8) {
            snapshot(pulse==4,relay,raster,bytes);
            return;
        }
#else
        (void)relay;
#endif
        if (periodic && pulse%interval==0) snapshot(true,false,raster,bytes);
    }

    bool input(Input::Event const &e, addr_t raster, size_t bytes)
    {
        bool handled=false;
        e.handle_press([&](Input::Keycode k,Input::Codepoint) {
            if (k==Input::KEY_F7 || k==Input::KEY_F8) snapshot(k==Input::KEY_F8,true,raster,bytes);
            else if (k==Input::KEY_F9) periodic=!periodic;
            else if (k==Input::KEY_F10) interval=interval==4 ? 16 : 4;
            else return;
            handled=true;
            log("ADMODE periodic=",unsigned(periodic)," pulses=",interval);
        });
        return handled;
    }
};
}
