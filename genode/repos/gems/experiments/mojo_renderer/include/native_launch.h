#ifndef _GENODE_RENDERER_NATIVE_LAUNCH_H_
#define _GENODE_RENDERER_NATIVE_LAUNCH_H_

#include "base/command_line.h"
#include "base/process/process.h"
#include "mojo/public/cpp/platform/platform_channel_endpoint.h"

namespace genode_renderer {

constexpr int kRendererPid = 2;  // Genode init supplies this libc PID.
int Run(bool browser, std::vector<std::string> args);
base::Process Launch(const base::CommandLine& command);
mojo::PlatformChannelEndpoint Endpoint();

}  // namespace genode_renderer

#endif
