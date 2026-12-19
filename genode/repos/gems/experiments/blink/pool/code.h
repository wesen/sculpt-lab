/* Contract between Gin and the Genode component. No Chromium or Genode headers. */
#ifndef GENODE_BLINK_CODE_H
#define GENODE_BLINK_CODE_H

namespace Genode_code {
    enum class Rights { NONE, R, RW, RWX, RX };
    enum class Operation { PROTECT, RECOMMIT, DECOMMIT, DISCARD, SHRINK, FREE };
    enum class Result { OTHER, OK, FAILED };

    /* The x86-64 Genode limit in v8/src/common/globals.h. */
    constexpr unsigned long capacity = 64UL << 20;

    Result reserve(unsigned long length, unsigned long alignment, void **out);
    Result apply(Operation, void *address, unsigned long length,
                 Rights = Rights::NONE, unsigned long new_length = 0);
}
#endif
