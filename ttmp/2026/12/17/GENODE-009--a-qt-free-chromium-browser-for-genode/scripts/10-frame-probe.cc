#include "content/browser/devtools/devtools_video_consumer.h"
#include "content/public/browser/render_widget_host.h"
#include "content/public/browser/render_widget_host_view.h"
#include "media/base/video_frame.h"
#include "components/viz/common/frame_sinks/begin_frame_args.h"
#include "base/functional/bind.h"

namespace genode_browser {
void ProbeFrameStream(content::RenderWidgetHostView* view, gfx::Size size);
void ProbeFrameStream(content::RenderWidgetHostView* view, gfx::Size size) {
  auto callback = base::BindRepeating([](scoped_refptr<media::VideoFrame> frame) {
    if (frame && frame->IsMappable() && frame->format() == media::PIXEL_FORMAT_ARGB &&
        frame->visible_rect().size().width() > 0 && frame->stride(0) > 0) {
      const auto* bytes = frame->visible_data(0);
      (void)bytes;
    }
  });
  content::DevToolsVideoConsumer consumer(callback);
  consumer.SetFormat(media::PIXEL_FORMAT_ARGB);
  consumer.SetMinAndMaxFrameSize(size, size);
  consumer.SetMinCapturePeriod(viz::BeginFrameArgs::DefaultInterval());
  consumer.SetFrameSinkId(view->GetRenderWidgetHost()->GetFrameSinkId());
  consumer.StartCapture();
  consumer.StopCapture();
}
}  // namespace genode_browser
