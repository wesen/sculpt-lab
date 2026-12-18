// Host experiment for the wb04 BGRA callback. Never reads guest or user content.
#include <algorithm>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <vector>
#include "damage.h"

using Bytes = std::vector<unsigned char>;
constexpr size_t row = 1024 * 4, stride = row + 4; // one padding pixel
constexpr unsigned top = 60, height = 992 - top;
constexpr unsigned frames = 60; // one second of callbacks at the 60 Hz test rate

static Damage update(Bytes &dst, Bytes const &src, bool invalidate)
{
    return copy_changes(dst.data()+top*row, src.data(), row, stride, height,
                        invalidate, std::memcpy, std::memcmp);
}

static void full(Bytes &dst, Bytes const &src)
{
    for (unsigned i=0; i<height; ++i)
        std::memcpy(dst.data()+(top+i)*row, src.data()+i*stride, row);
}

static void verify()
{
    Bytes src(height*stride), dst(row*(height+top), 1), reference(dst);
    auto check = [&](bool invalidate, unsigned count, unsigned first, unsigned past) {
        full(reference, src);
        auto d = update(dst, src, invalidate);
        assert(dst == reference && d.rows == count);
        if (count) assert(d.first == first && d.past == past);
    };
    check(true,height,0,height);
    src[row] = 1; // padding
    check(false,0,0,0);
    src[(height-1)*stride+row-1] = 2;
    check(false,1,height-1,height);
    src[0] = 3;
    src[(height-1)*stride] = 4;
    check(false,2,0,height);
    std::fill(dst.begin()+top*row,dst.end(),0);
    check(true,height,0,height);
}

int main()
{
    verify();
    using namespace std::chrono;
    std::puts("pattern,mode,frames,bytes_written,refresh_rows,microseconds");
    for (unsigned lines : {0u,1u,height}) {
        Bytes a(stride*height), b(a);
        for (unsigned i=0; i<lines; ++i)
            b[i*stride] = 1;
        // Reverse order to expose the first-run penalty.
        for (bool partial : {false,true,true,false}) {
            Bytes dst(row*(height+top));
            full(dst,a);
            size_t written=0, refreshed=0;
            auto start=steady_clock::now();
            for (unsigned i=0; i<frames; ++i) {
                auto const &src = (i%2) ? a : b;
                if (partial) {
                    auto d=update(dst,src,false);
                    written += d.rows*row;
                    if (d.rows) refreshed += d.past-d.first;
                } else {
                    full(dst,src);
                    written += height*row;
                    refreshed += height;
                }
                // Expose every frame to prevent dead store elimination.
                asm volatile("" : : "r"(dst.data()) : "memory");
            }
            auto us=duration_cast<microseconds>(steady_clock::now()-start).count();
            assert(partial ? written == lines*row*frames : written == height*row*frames);
            std::printf("%u,%s,%u,%zu,%zu,%lld\n",lines,partial?"compare":"full",
                        frames,written,refreshed,(long long)us);
        }
    }
}
