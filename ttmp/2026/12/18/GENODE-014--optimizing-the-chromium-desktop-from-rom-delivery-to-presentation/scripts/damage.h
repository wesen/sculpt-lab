// Input and destination have already passed Window::present's extent checks.
// first and past are relative to the callback's top row.
struct Damage {
    unsigned first, past, rows;
};

template<typename Copy, typename Compare>
Damage copy_changes(unsigned char *dst, unsigned char const *src,
                    size_t row, size_t stride, unsigned height, bool invalidate,
                    Copy copy, Compare compare)
{
    Damage changed { height, 0, 0 };
    for (unsigned i = 0; i < height; ++i) {
        auto *to = dst + i * row;
        auto const *from = src + i * stride;
        if (!invalidate && !compare(to, from, row))
            continue;
        copy(to, from, row);
        if (!changed.rows++) changed.first = i;
        changed.past = i + 1;
    }
    return changed;
}
