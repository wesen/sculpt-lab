#include "content/public/renderer/render_frame.h"
#include "content/public/renderer/render_frame_observer.h"
#include "third_party/blink/public/platform/scheduler/web_agent_group_scheduler.h"
#include "sample.h"

namespace {
class HeapObserver final : public content::RenderFrameObserver {
 public:
  explicit HeapObserver(content::RenderFrame* frame) : RenderFrameObserver(frame) {}
  void DidFinishLoad() override {
    SampleMainHeap("loaded", render_frame()->GetAgentGroupScheduler().Isolate());
  }
  void OnDestruct() override { delete this; }
};
}  // namespace
