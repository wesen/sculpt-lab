#pragma once
#include <stddef.h>

/* This POD crosses the Blink C boundary. Each V8 build fills it locally,
 * without exposing a V8 type or invoking JS from the sampler. */
struct Fleet_heap_sample {
    size_t used, total, physical, external, native, executable, limit, contexts;

    template <typename Statistics, typename Isolate>
    void read(Isolate *vm)
    {
        Statistics s;
        vm->GetHeapStatistics(&s);
        *this = {s.used_heap_size(), s.total_heap_size(), s.total_physical_size(),
                 s.external_memory(), s.malloced_memory(), s.total_heap_size_executable(),
                 s.heap_size_limit(), s.number_of_native_contexts()};
    }
};
