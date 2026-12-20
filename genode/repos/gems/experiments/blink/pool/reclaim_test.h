/* The isolated test image calls this before creating Relay's first isolate.
   No other thread has started using the allocator state yet. */
void test_chromium_reclaim(Genode::Env &env)
{
    using namespace Genode_code;
    auto check = [] (bool ok, char const *what) {
        if (!ok) { Genode::error("CHECK59 ",what); throw Genode::Exception(); }
    };
    auto stats = [&] (char const *stage, size_t backing, size_t returned) {
        auto const budget=env.pd().stats();
        Genode::log("CHECK59 ",stage," backed=",backing," returned=",returned,
                    " pd=",budget.ram.used.value," caps=",budget.caps.used.value);
    };
    /* Both test pages occupy the same backing unit. Dirty a byte at either
       end of the first, and retain a distinct sentinel on the second. */
    auto exercise = [&] (addr_t base, auto set, auto inspect) {
        volatile unsigned char *p=reinterpret_cast<unsigned char *>(base);
        set(0,2*PAGE,true);
        check(!p[0] && !p[PAGE-1] && !p[PAGE],"fresh");
        p[0]=73; p[PAGE-1]=33; p[PAGE]=91;
        set(0,PAGE,false);
        check(p[PAGE]==91,"lost neighbor");
        inspect(true);
        set(0,PAGE,true);
        for (size_t j=0;j<PAGE;++j) check(!p[j],"stale byte");
        check(p[PAGE]==91,"neighbor on recommit");
        set(0,2*PAGE,false);
        inspect(false);
        set(0,2*PAGE,true);
        check(!p[0] && !p[PAGE],"new backing");
        set(0,2*PAGE,false);
    };
    for (unsigned round=0;round<2;++round) {
        stats("start",0,0);
        addr_t a=genode_pa_reserve(POOL);
        check(a,"PA reserve");
        exercise(a,[&](size_t off,size_t n,bool on) {
            check(genode_pa_set(a+off,n,on)==1,"PA set");
        },[&](bool keep) {
            auto &p=*state().pool;
            check(p.backing[0].valid()==keep,"PA retained");
            stats(keep?"pa_live":"pa_empty",keep?CHUNK:0,p.returned);
        });
        check(genode_pa_release(a,POOL)==1,"PA release");
        init_chromium_pool(env);
        bool const kinds[] = { true, false };
        for (bool code : kinds) {
            void *ptr=nullptr;
            size_t const n=code?capacity:Data_range::SLOT;
            if (code) check(reserve(n,PAGE,&ptr)==Result::OK,"code reserve");
            else ptr=genode_v8_data(n,n);
            check(ptr,"V8 reserve");
            auto &s=code_state();
            exercise(addr_t(ptr),[&](size_t off,size_t len,bool on) {
                auto op=on?Operation::RECOMMIT:Operation::DECOMMIT;
                check(Genode_code::apply(op,static_cast<char *>(ptr)+off,len,
                                         on?Rights::RW:Rights::NONE)==Result::OK,"V8 set");
            },[&](bool keep) {
                auto const backed=code?s.range->backed:s.data->backed;
                auto const returned=code?s.range->returned:s.data->returned;
                check(bool(backed)==keep,"V8 retained");
                stats(code?(keep?"code_live":"code_empty"):(keep?"data_live":"data_empty"),
                      backed,returned);
            });
            if (!code) {
                check(Genode_code::apply(Operation::PROTECT,ptr,PAGE,Rights::RX)==Result::FAILED,
                      "data execute");
                check(Genode_code::apply(Operation::SHRINK,ptr,n,Rights::NONE,n/2)==Result::OK,
                      "shrink");
                check(Genode_code::apply(Operation::RECOMMIT,static_cast<char *>(ptr)+n/2,
                                         PAGE,Rights::RW)==Result::FAILED,"tail");
            }
            check(Genode_code::apply(Operation::FREE,ptr,code?n:n/2)==Result::OK,"free");
        }
        stats("end",0,0);
    }
    Genode::log("CHECK59 PASS");
}
