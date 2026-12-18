    // Only the test image handles these keys. Keep the actual browser toolbar.
    bool selective = false, invalid = true;
    unsigned sequence = 0;
    static Genode::uint64_t tsc()
    {
        unsigned lo, hi;
        asm volatile ("lfence; rdtsc; lfence" : "=a"(lo), "=d"(hi) : : "memory");
        return (Genode::uint64_t(hi) << 32) | lo;
    }
    void paint(unsigned char *dst, unsigned char const *src, unsigned width,
               unsigned height, size_t stride, unsigned top, char const *kind)
    {
        size_t const row = size_t(width) * sizeof(Pixel);
        bool const check = selective && !invalid;
        unsigned const id = ++sequence;
        auto const a = tsc();
        Damage changed { 0, height, height };
        if (check)
            changed = copy_changes(dst, src, row, stride, height, false,
                [](void *d, void const *s, size_t n) { Genode::memcpy(d,s,n); },
                [](void const *d, void const *s, size_t n) { return ::memcmp(d,s,n); });
        else
            for (unsigned i = 0; i < height; ++i)
                Genode::memcpy(dst + i * row, src + i * stride, row);
        auto const b = tsc();
        unsigned const span = changed.rows ? changed.past - changed.first : 0;
        unsigned const first = changed.rows ? top + changed.first : 0;
        if (span)
            gui.framebuffer.refresh({ { 0, int(first) }, { width, span } });
        auto const c = tsc();
        // Check each row against its full-copy source outside both measured regions.
        unsigned mismatches = 0;
        for (unsigned i = 0; i < height; ++i)
            mismatches += (::memcmp(dst + i*row, src + i*stride, row) != 0);
        Genode::log("PXL ", id, " ", kind, " ", selective ? 1 : 0, " ", check ? 1 : 0,
                    " ", height, " ", row, " ", changed.rows, " ", first, " ", span,
                    " ", b-a, " ", c-b, " ", mismatches);
        invalid = false;
    }

    void replay()
    {
        // A second attachment of the same framebuffer tests invalidation on remap.
        if (!desktop) return;
        Genode::Attached_dataspace mapped { env.rm(), fb.cap() };
        unsigned const width=area.w, top=60, h=area.h-top;
        size_t const row = width*sizeof(Pixel), stride=row+sizeof(Pixel);
        auto *dst=mapped.local_addr<unsigned char>() + top*row;
        auto *copy=static_cast<unsigned char *>(::malloc(h*(stride+row)));
        if (!copy) { Genode::log("PXL allocation failed"); return; }
        auto *saved=copy+h*stride;
        Genode::memcpy(saved,dst,row*h);
        for (unsigned i=0; i<h; ++i) Genode::memcpy(copy+i*stride,dst+i*row,row);
        invalid=true;
        auto show = [&](char const *name){ paint(dst,copy,width,h,stride,top,name); };
        show("remap");
        copy[row]=42; // source padding must be ignored
        show("same");
        copy[0]^=255;
        show("first");
        copy[(h-1)*stride+row-4]^=255;
        show("last");
        copy[0]^=255;
        copy[(h-1)*stride+row-4]^=255;
        show("disjoint");
        for (unsigned i=0; i<h; ++i)
            Genode::memcpy(copy+i*stride, saved+((i+1)%h)*row, row);
        show("scroll");
        for (unsigned i=0; i<h; ++i) copy[i*stride]^=255;
        show("all");
        paint(dst, saved, width, h, row, top, "restore");
        ::free(copy);
        invalid=true;
        Genode::log("PXL replay done");
    }
