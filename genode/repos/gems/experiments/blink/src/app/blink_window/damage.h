/* Row comparison from GENODE-014 scripts/damage.h, specialized to CPU RAM.
 * Both mappings are validated by Window. Padding belongs to the source. */
#pragma once

#include <cstddef>
#include <cstring>

namespace Blink_window {

struct Damage {
    unsigned first, past, rows;
};

inline Damage copy_changes(unsigned char *dst, unsigned char const *src,
                           std::size_t row, std::size_t stride, unsigned height,
                           bool invalidate)
{
    Damage changed { height, 0, 0 };
    for (unsigned i = 0; i < height; ++i) {
        auto *to = dst + i * row;
        auto const *from = src + i * stride;
        if (!invalidate && !std::memcmp(to, from, row))
            continue;
        std::memcpy(to, from, row);
        if (!changed.rows++) changed.first = i;
        changed.past = i + 1;
    }
    return changed;
}

}
