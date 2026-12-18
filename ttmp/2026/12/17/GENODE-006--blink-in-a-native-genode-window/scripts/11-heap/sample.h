// Private diagnostic for the main Blink thread in one Genode process.
// No addresses, document content, DOM evaluation or forced collection.
#include <bitset>
#include <cstdio>
#include "base/allocator/partition_allocator/src/partition_alloc/address_pool_manager.h"
#include "third_party/blink/renderer/platform/wtf/allocator/partitions.h"
#include "v8/include/v8.h"

namespace {
void SampleMainHeap(const char* event, v8::Isolate* isolate) {
  namespace pa = partition_alloc::internal;
  auto& pools = pa::AddressPoolManager::GetInstance();
  std::bitset<pa::kMaxSuperPagesInPool> regular, brp;
  pools.GetPoolUsedSuperPages(pa::kRegularPoolHandle, regular);
  pools.GetPoolUsedSuperPages(pa::kBRPPoolHandle, brp);
  v8::HeapStatistics js;
  isolate->GetHeapStatistics(&js);
  std::fprintf(stderr,
               "main_heap event=%s regular=%zu brp=%zu blink_commit=%zu "
               "blink_active=%zu v8_heap=%zu v8_used=%zu v8_external=%zu\n",
               event, regular.count() * pa::kSuperPageSize,
               brp.count() * pa::kSuperPageSize,
               WTF::Partitions::TotalSizeOfCommittedPages(),
               WTF::Partitions::TotalActiveBytes(), js.total_heap_size(),
               js.used_heap_size(), js.external_memory());
}
}  // namespace
