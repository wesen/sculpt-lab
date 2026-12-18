// Guest-only diagnostic. All callbacks run on Chromium's browser UI thread.
// Retain neither request identifiers nor text from pages or the network.
#include <cstdio>
#include <map>
#include <tuple>

#include "base/time/time.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/web_contents.h"
#include "content/public/browser/web_contents_observer.h"
#include "net/base/load_states.h"
#include "net/http/http_response_headers.h"
#include "services/network/public/cpp/request_destination.h"
#include "third_party/blink/public/mojom/devtools/console_message.mojom-shared.h"
#include "third_party/blink/public/mojom/loader/resource_load_info.mojom.h"

namespace genode_browser {
namespace {

class LoadProbe final : public content::WebContentsObserver {
 public:
  void Attach(content::WebContents* tab) { Observe(tab); }

  void Snapshot() {
    if (!web_contents())
      return;
    ++snapshot_;
    Summary("snapshot");
    for (const auto& [key, count] : window_.resources) {
      const auto& [destination, net, http] = key;
      std::fprintf(stderr,
                   "probe nav=%u sample=%u type=%s net=%d http=%d n=%u cached=%u\n",
                   nav_, snapshot_, network::RequestDestinationToStringForHistogram(destination),
                   net, http, count.complete, count.cached);
    }
    for (const auto& [destination, count] : window_.memory) {
      std::fprintf(stderr, "probe nav=%u sample=%u type=%s memory=%u\n",
                   nav_, snapshot_, network::RequestDestinationToStringForHistogram(destination),
                   count);
    }
    std::fprintf(stderr, "probe nav=%u sample=%u done\n", nav_, snapshot_);
  }

 private:
  using Destination = network::mojom::RequestDestination;
  struct Count {
    unsigned complete = 0, cached = 0;
  };
  struct Window {
    base::TimeTicks start;
    int64_t id = -1;
    long long ready = -1, finish = -1, dom = -1, paint = -1, onload = -1, stop = -1;
    bool committed = false, error = false;
    int net = 0, http = 0;
    unsigned redirects = 0, complete = 0, failed = 0, memory_hits = 0;
    unsigned verbose = 0, info = 0, warning = 0, errors = 0;
    std::map<std::tuple<Destination, int, int>, Count> resources;
    std::map<Destination, unsigned> memory;
  } window_;
  unsigned nav_ = 0, snapshot_ = 0;

  long long Elapsed() const {
    if (window_.start.is_null())
      return -1;
    return (base::TimeTicks::Now() - window_.start).InMilliseconds();
  }

  void Summary(const char* event) {
    auto* tab = web_contents();
    const auto& w = window_;
    const bool loading = tab->IsLoading();
    std::fprintf(stderr,
                 "probe nav=%u sample=%u event=%s ms=%lld loading=%d waiting=%d "
                 "progress=%d state=%d complete=%u failed=%u memory=%u\n",
                 nav_, snapshot_, event, Elapsed(), loading, tab->IsWaitingForResponse(),
                 static_cast<int>(tab->GetLoadProgress() * 100),
                 loading ? static_cast<int>(tab->GetLoadState().state) : -1,
                 w.complete, w.failed, w.memory_hits);
    std::fprintf(stderr,
                 "probe nav=%u timing_ms ready=%lld finish=%lld dom=%lld "
                 "paint=%lld onload=%lld stop=%lld redirects=%u committed=%d "
                 "error=%d net=%d http=%d\n",
                 nav_, w.ready, w.finish, w.dom, w.paint, w.onload, w.stop,
                 w.redirects, w.committed, w.error, w.net, w.http);
    std::fprintf(stderr,
                 "probe nav=%u console verbose=%u info=%u warning=%u error=%u\n",
                 nav_, w.verbose, w.info, w.warning, w.errors);
  }

  void DidStartNavigation(content::NavigationHandle* h) override {
    if (!h->IsInPrimaryMainFrame() || h->IsSameDocument())
      return;
    window_ = Window{};
    window_.start = h->NavigationStart();
    window_.id = h->GetNavigationId();
    std::fprintf(stderr, "probe nav=%u event=start ms=%lld\n", ++nav_, Elapsed());
  }

  void DidRedirectNavigation(content::NavigationHandle* h) override {
    if (h->GetNavigationId() == window_.id)
      ++window_.redirects;
  }

  void ReadyToCommitNavigation(content::NavigationHandle* h) override {
    if (h->GetNavigationId() == window_.id)
      window_.ready = Elapsed();
  }

  void DidFinishNavigation(content::NavigationHandle* h) override {
    if (!h->IsInPrimaryMainFrame() || h->IsSameDocument())
      return;
    // The initial tab may start navigating before the observer is attached.
    if (window_.start.is_null()) {
      window_.start = h->NavigationStart();
      window_.id = h->GetNavigationId();
    }
    if (h->GetNavigationId() != window_.id)
      return;
    window_.finish = Elapsed();
    window_.committed = h->HasCommitted();
    window_.error = h->IsErrorPage();
    window_.net = h->GetNetErrorCode();
    const auto* headers = h->GetResponseHeaders();
    window_.http = headers ? headers->response_code() : 0;
    std::fprintf(stderr,
                 "probe nav=%u event=finish ms=%lld committed=%d error=%d net=%d http=%d\n",
                 nav_, window_.finish, window_.committed, window_.error,
                 window_.net, window_.http);
  }

  void DOMContentLoaded(content::RenderFrameHost* frame) override {
    if (window_.committed && frame == web_contents()->GetPrimaryMainFrame())
      window_.dom = Elapsed();
  }

  void DidFirstVisuallyNonEmptyPaint() override {
    if (window_.committed)
      window_.paint = Elapsed();
  }

  void DocumentOnLoadCompletedInPrimaryMainFrame() override {
    if (window_.committed)
      window_.onload = Elapsed();
  }

  void DidStopLoading() override {
    if (window_.stop < 0) {
      window_.stop = Elapsed();
      Summary("stop");
    }
  }

  void ResourceLoadComplete(content::RenderFrameHost*, const content::GlobalRequestID&,
                            const blink::mojom::ResourceLoadInfo& info) override {
    auto& count = window_.resources[
        {info.request_destination, info.net_error, info.http_status_code}];
    ++count.complete;
    count.cached += info.was_cached;
    ++window_.complete;
    window_.failed += info.net_error != 0;
  }

  void DidLoadResourceFromMemoryCache(content::RenderFrameHost*, const GURL&,
                                      const std::string&, Destination type) override {
    ++window_.memory[type];
    ++window_.memory_hits;
  }

  void OnDidAddMessageToConsole(content::RenderFrameHost*,
                                blink::mojom::ConsoleMessageLevel severity,
                                const std::u16string&, int32_t, const std::u16string&,
                                const std::optional<std::u16string>&) override {
    using Level = blink::mojom::ConsoleMessageLevel;
    switch (severity) {
      case Level::kVerbose: ++window_.verbose; break;
      case Level::kInfo: ++window_.info; break;
      case Level::kWarning: ++window_.warning; break;
      case Level::kError: ++window_.errors; break;
    }
  }
};

}  // namespace
}  // namespace genode_browser
