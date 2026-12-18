// Inserted before Services::Engine in a private js_service copy.
static unsigned long read_tsc()
{
    unsigned lo, hi;
    asm volatile("lfence; rdtsc; lfence" : "=a"(lo), "=d"(hi) : : "memory");
    return ((unsigned long)hi << 32) | lo;
}
static void probe_v8(v8::Isolate::CreateParams const &params)
{
    // One pass over the 256 possible byte values, whose exact sum is 32640.
    auto install = [](v8::Isolate *iso, v8::Local<v8::Context> ctx,
                      unsigned long &compile, unsigned long &run) {
        auto source = v8::String::NewFromUtf8Literal(iso,
            "globalThis.fold=function(){let s=0;for(let i=0;i<256;i++)s+=i;return s}");
        auto a = read_tsc();
        auto script = v8::Script::Compile(ctx,source).ToLocalChecked();
        auto b = read_tsc();
        if (script->Run(ctx).IsEmpty()) throw Failure {"install fold"};
        auto c = read_tsc();
        compile = b-a;
        run = c-b;
    };
    auto measure = [&](v8::StartupData *blob) {
        v8::Isolate::CreateParams p;
        p.array_buffer_allocator = params.array_buffer_allocator;
        p.snapshot_blob = blob;
        auto a = read_tsc();
        auto *iso = v8::Isolate::New(p);
        auto b = read_tsc();
        unsigned long context_ticks, compile=0, run=0, first, batch;
        {
            v8::Isolate::Scope entered(iso);
            v8::HandleScope scope(iso);
            auto start = read_tsc();
            auto ctx = v8::Context::New(iso);
            context_ticks = read_tsc()-start;
            v8::Context::Scope current_context(ctx);
            if (!blob) install(iso,ctx,compile,run);
            auto key = v8::String::NewFromUtf8Literal(iso,"fold");
            auto value = ctx->Global()->Get(ctx,key).ToLocalChecked();
            if (!value->IsFunction()) throw Failure {"missing fold"};
            auto fn = value.As<v8::Function>();
            auto once = [&]() {
                auto result = fn->Call(ctx,ctx->Global(),0,nullptr).ToLocalChecked();
                if (result->Int32Value(ctx).FromMaybe(-1)!=32640) throw Failure {"bad fold"};
            };
            start = read_tsc();
            once();
            first = read_tsc()-start;
            start = read_tsc();
            // As many checked calls as inputs per fold, giving 65536 additions.
            for (unsigned i=0;i<256;i++) once();
            batch = read_tsc()-start;
        }
        iso->Dispose();
        Genode::log("PERF v8=",blob?"restored":"builtin"," isolate=",b-a,
                    " context=",context_ticks," compile=",compile," run=",run,
                    " first=",first," batch=",batch," calls=256 sum=32640");
    };
    measure(nullptr);
    auto t0 = read_tsc();
    v8::StartupData blob;
    {
        v8::SnapshotCreator creator(params);
        auto *iso = creator.GetIsolate();
        {
            v8::HandleScope scope(iso);
            auto ctx = v8::Context::New(iso);
            v8::Context::Scope current_context(ctx);
            unsigned long compile, run;
            install(iso,ctx,compile,run);
            creator.SetDefaultContext(ctx);
        }
        blob=creator.CreateBlob(v8::SnapshotCreator::FunctionCodeHandling::kClear);
    }
    auto t1 = read_tsc();
    if (!blob.data || blob.raw_size<=0) throw Failure {"snapshot"};
    Genode::log("PERF v8=snapshot bytes=",blob.raw_size," generate=",t1-t0);
    std::unique_ptr<const char[]> owner(blob.data);
    measure(&blob);
    measure(&blob);
    measure(nullptr);
}
