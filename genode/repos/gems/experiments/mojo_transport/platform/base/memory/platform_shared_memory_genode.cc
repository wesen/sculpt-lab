// Genode implementation of Chromium's platform region and mapper.
#include "base/memory/platform_shared_memory_mapper.h"
#include "base/memory/platform_shared_memory_region.h"
#include "transport/ipcz.h"

namespace Transport {
Link *active_link = nullptr;
}

namespace base {

void GenodeHandleTraits::Free(GenodeHandle* handle) {
  delete handle;
}

ScopedGenodeHandle CloneGenodeHandle(GenodeHandle* handle) {
  if (!handle || !handle->dataspace.valid())
    return {};
  return ScopedGenodeHandle(new GenodeHandle(*handle));
}

namespace subtle {

PlatformSharedMemoryRegion::PlatformSharedMemoryRegion(
    ScopedPlatformSharedMemoryHandle handle,
    Mode mode,
    size_t size,
    const UnguessableToken& guid)
    : handle_(std::move(handle)), mode_(mode), size_(size), guid_(guid) {}

// The broker owns RAM for the lifetime of this one connection. A remote
// reference never names a dataspace by a sender-supplied integer.
PlatformSharedMemoryRegion PlatformSharedMemoryRegion::Create(
    Mode mode, size_t size, bool executable) {
  auto* link = Transport::active_link;
  if (!link || !link->broker || !size || mode == Mode::kReadOnly || executable ||
      size > link->LIMIT - link->allocated)
    return {};

  for (auto& region : link->regions) {
    if (region.cap.valid())
      continue;
    const auto bytes = Genode::align_addr(size, Genode::AT_PAGE);
    link->env.ram().try_alloc(bytes).with_result(
        [&](auto& allocation) {
          region.cap = allocation.cap;
          allocation.deallocate = false;
        },
        [](auto) {});
    if (!region.cap.valid())
      return {};
    link->allocated += bytes;
    const auto guid = UnguessableToken::Create();
    region.info = {size, guid.GetHighForSerialization(), guid.GetLowForSerialization(),
                   static_cast<uint64_t>(mode)};
    Genode::log("Mojo broker allocated ", bytes, " bytes mode=", region.info.mode);
    return PlatformSharedMemoryRegion(
        ScopedGenodeHandle(new GenodeHandle{*link, region.cap}), mode, size, guid);
  }
  return {};
}

// The session records permissions with the issuing capability. Compare all
// metadata supplied by ipcz against the broker's copy before accepting it.
bool PlatformSharedMemoryRegion::CheckPlatformHandlePermissionsCorrespondToMode(
    PlatformSharedMemoryHandle handle, Mode mode, size_t size) {
  if (!handle || !handle->dataspace.valid() || !size)
    return false;
  const auto info = handle->link.session.describe(handle->dataspace);
  return info.size == size && info.mode == static_cast<uint64_t>(mode);
}

PlatformSharedMemoryRegion PlatformSharedMemoryRegion::Take(
    ScopedPlatformSharedMemoryHandle handle, Mode mode, size_t size,
    const UnguessableToken& guid) {
  if (!CheckPlatformHandlePermissionsCorrespondToMode(handle.get(), mode, size))
    return {};
  const auto info = handle.get()->link.session.describe(handle.get()->dataspace);
  if (info.high != guid.GetHighForSerialization() ||
      info.low != guid.GetLowForSerialization())
    return {};
  return PlatformSharedMemoryRegion(std::move(handle), mode, size, guid);
}

PlatformSharedMemoryHandle PlatformSharedMemoryRegion::GetPlatformHandle() const {
  return handle_.get();
}

bool PlatformSharedMemoryRegion::IsValid() const {
  return handle_.is_valid() && handle_.get()->dataspace.valid();
}

PlatformSharedMemoryRegion PlatformSharedMemoryRegion::Duplicate() const {
  if (!IsValid())
    return {};
  CHECK_NE(mode_, Mode::kWritable);
  return PlatformSharedMemoryRegion(CloneGenodeHandle(handle_.get()), mode_,
                                    size_, guid_);
}

bool PlatformSharedMemoryRegion::ConvertToReadOnly() {
  if (!IsValid() || mode_ != Mode::kWritable)
    return false;
  auto& handle = *handle_.get();
  auto* region = handle.link.lookup(handle.dataspace);
  if (!region)
    return false;
  handle.link.env.pd().seal_ram(region->cap);
  mode_ = Mode::kReadOnly;
  region->info.mode = static_cast<uint64_t>(mode_);
  return true;
}

bool PlatformSharedMemoryRegion::ConvertToUnsafe() {
  if (!IsValid() || mode_ != Mode::kWritable)
    return false;
  auto& handle = *handle_.get();
  auto* region = handle.link.lookup(handle.dataspace);
  if (!region)
    return false;
  mode_ = Mode::kUnsafe;
  region->info.mode = static_cast<uint64_t>(mode_);
  return true;
}

}  // namespace subtle

absl::optional<span<uint8_t>> PlatformSharedMemoryMapper::Map(
    subtle::PlatformSharedMemoryHandle handle, bool write_allowed,
    uint64_t offset, size_t size) {
  if (!handle || !handle->dataspace.valid() || !size)
    return absl::nullopt;
  const auto info = handle->link.session.describe(handle->dataspace);
  using Mode = subtle::PlatformSharedMemoryRegion::Mode;
  if (offset > info.size || size > info.size - offset ||
      (write_allowed && info.mode == static_cast<uint64_t>(Mode::kReadOnly)))
    return absl::nullopt;
  auto mapped = handle->link.env.rm().attach(
      handle->dataspace,
      {.size = size, .offset = offset, .writeable = write_allowed});
  return mapped.convert<absl::optional<span<uint8_t>>>(
      [&](auto& attachment) {
        // The caller releases this mapping via Unmap().
        attachment.deallocate = false;
        return make_span(reinterpret_cast<uint8_t*>(attachment.ptr), size);
      },
      [](auto) { return absl::nullopt; });
}

void PlatformSharedMemoryMapper::Unmap(span<uint8_t> mapping) {
  const auto p = reinterpret_cast<Genode::addr_t>(mapping.data());
  Transport::active_link->env.rm().detach(p & ~(Transport::PAGE - 1));
}

}  // namespace base
