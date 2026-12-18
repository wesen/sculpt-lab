// Read sizes from the cross-compiled ELF without running it on the host.
#include "base/memory/platform_shared_memory_region.h"
#include "mojo/public/cpp/platform/platform_channel_endpoint.h"

using Region = base::subtle::PlatformSharedMemoryRegion;
using ScopedRegionHandle = base::subtle::ScopedPlatformSharedMemoryHandle;
using Endpoint = mojo::PlatformChannelEndpoint;
using Handle = mojo::PlatformHandle;
extern "C" {
char abi_platform_handle_size[sizeof(Handle)];
char abi_platform_handle_align[alignof(Handle)];
char abi_endpoint_size[sizeof(Endpoint)];
char abi_endpoint_align[alignof(Endpoint)];
char abi_region_size[sizeof(Region)];
char abi_region_align[alignof(Region)];
char abi_region_handle_size[sizeof(ScopedRegionHandle)];
char abi_region_handle_align[alignof(ScopedRegionHandle)];
}
