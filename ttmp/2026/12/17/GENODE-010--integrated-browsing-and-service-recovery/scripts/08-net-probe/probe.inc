// Call immediately after the non-blocking UDP connect, before MapSystemError.
// Only numeric counts cross the diagnostic boundary. Don't consume SO_ERROR.
#include <atomic>
#include <cstdio>
#include <poll.h>

namespace {
void ProbeUdpConnect(int fd, int result, int saved_errno, bool random_bind,
                     bool has_source) {
  static std::atomic<unsigned> attempts{}, pending{}, writable{}, waiting{},
      poll_failed{}, random{}, no_source{};
  constexpr auto order = std::memory_order_relaxed;
  attempts.fetch_add(1, order);
  if (result < 0 && saved_errno == EINPROGRESS) {
    pending.fetch_add(1, order);
    random.fetch_add(random_bind, order);
    no_source.fetch_add(!has_source, order);
    pollfd status{fd, POLLOUT, 0};
    const int count = poll(&status, 1, 0);
    if (count < 0)
      poll_failed.fetch_add(1, order);
    else if (count > 0 && (status.revents & POLLOUT))
      writable.fetch_add(1, order);
    else
      waiting.fetch_add(1, order);
    std::fprintf(stderr,
                 "udp_connect attempts=%u pending=%u writable=%u waiting=%u "
                 "poll_failed=%u random=%u no_source=%u\n",
                 attempts.load(order), pending.load(order), writable.load(order),
                 waiting.load(order), poll_failed.load(order), random.load(order),
                 no_source.load(order));
  }
  errno = saved_errno;
}
}  // namespace
