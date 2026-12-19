// Compile against the exact helper used in the Genode target.
#include "damage.h"
#include <cassert>
#include <chrono>
#include <cstdio>
#include <vector>

using Blink_window::copy_changes;
using Bytes = std::vector<unsigned char>;
constexpr unsigned height = 768, width = 800, row = 4 * width, bytes = row * height;

static void check(unsigned padding)
{
    unsigned stride = row + padding;
    Bytes src(height * stride), dst(bytes);
    auto verify = [&](bool force, unsigned first, unsigned past, unsigned count) {
        auto d = copy_changes(dst.data(), src.data(), row, stride, height, force);
        assert(d.first == first && d.past == past && d.rows == count);
        for (unsigned y = 0; y < height; ++y)
            assert(!std::memcmp(&dst[y * row], &src[y * stride], row));
    };
    verify(true, 0, height, height);
    if (padding) src[row] = 1;
    verify(false, height, 0, 0);
    src[0] = 1;
    verify(false, 0, 1, 1);
    src[(height - 1) * stride + row - 1] = 1;
    verify(false, height - 1, height, 1);
    src[0] = src[(height - 1) * stride + row - 1] = 0;
    verify(false, 0, height, 2);
    for (unsigned y = 1; y < height - 1; ++y) src[y * stride] = 1;
    verify(false, 1, height - 1, height - 2);
    for (unsigned y = 0; y < height; ++y) ++src[y * stride];
    verify(false, 0, height, height);
    verify(false, height, 0, 0);
}

int main()
{
    check(0);
    check(sizeof(uint32_t)); // one extra source pixel per row
    std::puts("PASS first, unchanged, first/last row, both edges, contiguous, dense, padded");
    // Twelve jobs per mode, matching the earlier GENODE-015 experiment.
    // Alternate order to avoid always timing one implementation first.
    constexpr int jobs = 12;
    for (unsigned changed : {0u, 1u, height}) {
        Bytes src(bytes), full(bytes), diff(bytes);
        long long all_ns = 0, diff_ns = 0;
        for (int i = 0; i < jobs; ++i) {
            for (unsigned y = 0; y < changed; ++y) ++src[y * row];
            for (int run = 0; run < 2; ++run) {
                bool selective = (run + i) % 2;
                using Clock = std::chrono::steady_clock;
                auto start = Clock::now();
                if (selective) {
                    auto d = copy_changes(diff.data(), src.data(), row, row, height, false);
                    assert(d.rows == changed);
                } else std::memcpy(full.data(), src.data(), bytes);
                auto elapsed = Clock::now() - start;
                (selective ? diff_ns : all_ns) +=
                    std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed).count();
            }
            assert(src == full && src == diff);
        }
        std::printf("rows=%u jobs=%d full_bytes=%u selective_bytes=%u full_mean_ns=%lld selective_mean_ns=%lld\n",
                    changed, jobs, bytes * jobs, row * changed * jobs, all_ns / jobs, diff_ns / jobs);
    }
}
