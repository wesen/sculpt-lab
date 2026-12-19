/* Exercise the same native interface as Gin before the real reservation. */
#include "code.h"

extern "C" bool check_code_pages()
{
    using namespace Genode_code;
    void *base = nullptr;
    Genode::log("CODE_TEST begin");
    constexpr unsigned long page = 4096, unit = 256UL << 10;
    if (reserve(capacity, unit, &base) != Result::OK ||
        (reinterpret_cast<unsigned long>(base) & (unit - 1))) return false;
    auto p = static_cast<unsigned char *>(base);
    auto call = [&] (Operation op, unsigned long off, unsigned long len, Rights rights = Rights::NONE) {
        return apply(op, p+off, len, rights) == Result::OK;
    };
    if (!call(Operation::PROTECT, 0, 2*page, Rights::RW)) return false;
    p[0] = 1;
    p[page-1] = 3;
    p[page] = 2;
    if (!call(Operation::PROTECT, 0, page, Rights::RX) || p[0]!=1 || p[page-1]!=3) return false;
    if (!call(Operation::DECOMMIT, 0, page) || p[page]!=2) return false;
    if (!call(Operation::RECOMMIT, 0, page, Rights::RW)) return false;
    for (unsigned long i=0; i<page; ++i)
        if (p[i]) return false;
    if (p[page]!=2 || !call(Operation::DISCARD, page, page)) return false;
    p[page] = 4;
    if (!call(Operation::PROTECT, capacity-page, page, Rights::RW)) return false;
    p[capacity-1] = 5;
    if (apply(Operation::SHRINK, p, capacity, Rights::NONE, capacity-page) != Result::OK)
        return false;
    if (p[page]!=4 || !call(Operation::DECOMMIT, 0, 2*page)) return false;
    if (!call(Operation::FREE, 0, capacity-page)) return false;
    Genode::log("CODE_TEST pass");
    return true;
}
