// Syntax check only. Call the V8 APIs from the owning thread in the renderer.
#include "v8-isolate.h"
#include "v8-statistics.h"
#include "v8-cppgc.h"

void sample(v8::Isolate *isolate, void (*record)(const char *, size_t))
{
    v8::HeapStatistics js;
    isolate->GetHeapStatistics(&js);
    record("js_used", js.used_heap_size());
    record("js_total", js.total_heap_size());
    record("js_physical", js.total_physical_size());
    record("js_external", js.external_memory());
    if (auto *heap = isolate->GetCppHeap()) {
        auto stats = heap->CollectStatistics(cppgc::HeapStatistics::kBrief);
        record("cpp_used", stats.used_size_bytes);
        record("cpp_committed", stats.committed_size_bytes);
        record("cpp_resident", stats.resident_size_bytes);
    }
}
