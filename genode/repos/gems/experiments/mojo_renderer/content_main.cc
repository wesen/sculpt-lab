// Both Genode components enter upstream ContentMain. Only the browser
// creates a Headless browsing context and a WebContents.
#include "native_launch.h"

#include <cstdio>
#include <memory>
#include <unistd.h>

#include "base/functional/bind.h"
#include "base/memory/weak_ptr.h"
#include "base/path_service.h"
#include "components/viz/common/frame_sinks/begin_frame_args.h"
#include "content/browser/devtools/devtools_video_consumer.h"
#include "content/public/app/content_main.h"
#include "content/public/browser/navigation_entry.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/network_service_util.h"
#include "content/public/browser/render_frame_host.h"
#include "content/public/browser/render_process_host.h"
#include "content/public/browser/render_widget_host.h"
#include "content/public/browser/render_widget_host_view.h"
#include "content/public/browser/web_contents.h"
#include "content/public/browser/web_contents_observer.h"
#include "headless/lib/browser/headless_browser_impl.h"
#include "headless/lib/browser/headless_web_contents_impl.h"
#include "headless/lib/headless_content_main_delegate.h"
#include "media/base/video_frame.h"
#include "mojo/core/embedder/embedder.h"
#include "third_party/blink/public/common/input/web_mouse_event.h"

namespace genode_renderer {
namespace {

// The CSS content box has a one-pixel border on each side. The first
// quadrant of the viewport holds the element, the rest stays white.
constexpr int kSide = 135 + 2;
constexpr gfx::Size kViewport(2 * kSide, 2 * kSide);

// Force a layout flush and a script-generated title. The expected title
// does not appear in the source. No browser-side script injection.
constexpr char kDocument[] =
    "data:text/html;charset=utf-8,<!doctype html>"
    "<body style='margin:0;background:white'>"
    "<div style='width:135px;height:135px;border:1px solid;background:red'>"
    "Genode</div>"
    "<script>const d=document.querySelector('div');"
    "d.onclick=()=>{d.style.background='blue'};"
    "document.title=d.textContent%2B' split '%2Bd.getBoundingClientRect().width"
    "</script>";

class Probe final : public content::WebContentsObserver {
 public:
  void Start(headless::HeadlessBrowser* browser) {
    CHECK(mojo::core::IsMojoIpczEnabled());
    auto* context = browser->CreateBrowserContextBuilder()
                        .SetIncognitoMode(true)
                        .SetBlockNewWebContents(true)
                        .SetUserDataDir(base::FilePath("/tmp/browser"))
                        .Build();
    CHECK(context);
    browser->SetDefaultBrowserContext(context);
    auto* tab = context->CreateWebContentsBuilder()
                    .SetWindowSize(kViewport)
                    .SetInitialURL(GURL(kDocument)).Build();
    CHECK(tab);
    Observe(headless::HeadlessWebContentsImpl::From(tab)->web_contents());
    std::fprintf(stderr, "Content browser created local tab using ipcz\n");
  }

 private:
  void DidFinishNavigation(content::NavigationHandle* handle) override {
    if (!handle->IsInPrimaryMainFrame() || !handle->HasCommitted())
      return;
    committed_ = !handle->IsErrorPage() && handle->GetURL() == GURL(kDocument);
    std::fprintf(stderr, "Content browser committed expected document=%d\n",
                 committed_);
    if (!committed_)
      return;
    auto* view = web_contents()->GetRenderWidgetHostView();
    CHECK(view);
    frames_ = std::make_unique<content::DevToolsVideoConsumer>(
        base::BindRepeating(&Probe::Frame, weak_.GetWeakPtr()));
    frames_->SetFormat(media::PIXEL_FORMAT_ARGB);
    frames_->SetMinCapturePeriod(viz::BeginFrameArgs::DefaultInterval());
    frames_->SetMinAndMaxFrameSize(kViewport, kViewport);
    frames_->SetFrameSinkId(view->GetRenderWidgetHost()->GetFrameSinkId());
    frames_->StartCapture();
  }

  void TitleWasSet(content::NavigationEntry* entry) override {
    if (!committed_ || !entry || entry->GetURL() != GURL(kDocument) ||
        entry->GetTitle() != u"Genode split 137")
      return;
    auto* renderer = web_contents()->GetPrimaryMainFrame()->GetProcess();
    const auto pid = renderer->GetProcess().Pid();
    CHECK(pid == kRendererPid && pid != getpid());
    std::fprintf(stderr, "Content browser pid=%d renderer pid=%d title=Genode split 137\n",
                 getpid(), pid);
    have_title_ = true;
    ClickWhenReady();
  }

  void Frame(scoped_refptr<media::VideoFrame> frame) {
    CHECK(frame && frame->IsMappable() && frame->format() == media::PIXEL_FORMAT_ARGB);
    CHECK(frame->visible_rect().size() == kViewport);
    CHECK(frame->stride(0) >= kViewport.width() * 4);
    // The x86_64 ARGB plane is laid out in BGRA byte order. Compare
    // opaque primary colors in a flat area unaffected by font rasterization.
    const auto* row = frame->visible_data(0) + frame->stride(0) * (kSide / 2);
    const auto* square = row + 4 * (kSide / 2);
    const auto* control = square + 4 * kSide;
    if (!first_frame_seen_) {
      first_frame_seen_ = true;
      std::fprintf(stderr, "Content Viz ARGB frame=%dx%d stride=%d pixel=%u,%u,%u,%u\n",
                   kViewport.width(), kViewport.height(), frame->stride(0),
                   square[0], square[1], square[2], square[3]);
    }
    if (control[0] != 255 || control[1] != 255 || control[2] != 255 ||
        control[3] != 255 || square[1] || square[3] != 255)
      return;
    if (!clicked_ && !square[0] && square[2] == 255) {
      have_red_ = true;
      ClickWhenReady();
    } else if (clicked_ && square[0] == 255 && !square[2]) {
      std::fprintf(stderr, "Content Viz repaint blue control white after click\n");
    }
  }

  void ClickWhenReady() {
    if (!have_title_ || !have_red_ || clicked_)
      return;
    clicked_ = true;
    web_contents()->Focus();
    auto* view = web_contents()->GetRenderWidgetHostView();
    CHECK(view);
    const gfx::PointF center(kSide / 2, kSide / 2);
    using Event = blink::WebInputEvent;
    std::fprintf(stderr, "Content Viz initial red control white sending click\n");
    for (bool down : {true, false}) {
      blink::WebMouseEvent event(
          down ? Event::Type::kMouseDown : Event::Type::kMouseUp,
          center, center, blink::WebMouseEvent::Button::kLeft, 1,
          down ? Event::kLeftButtonDown : 0, base::TimeTicks::Now());
      view->GetRenderWidgetHost()->ForwardMouseEvent(event);
    }
  }

  bool committed_ = false;
  bool have_title_ = false;
  bool first_frame_seen_ = false;
  bool have_red_ = false;
  bool clicked_ = false;
  std::unique_ptr<content::DevToolsVideoConsumer> frames_;
  base::WeakPtrFactory<Probe> weak_{this};
};

}  // namespace

int Run(bool browser, std::vector<std::string> args) {
  if (browser) {
    content::ForceInProcessNetworkService();
    args = {"mojo_renderer", "--no-sandbox", "--no-zygote", "--use-gl=disabled",
            "--disable-gpu", "--disable-gpu-compositing", "--in-process-gpu",
            "--no-system-proxy-config-service", "--lang=en-US",
            "--renderer-process-limit=1", "--disable-site-isolation-trials",
            "--window-size=" + std::to_string(kViewport.width()) + "," +
                std::to_string(kViewport.height())};
  }
  std::vector<const char*> argv;
  for (const auto& arg : args)
    argv.push_back(arg.c_str());
  argv.push_back(nullptr);
  base::CommandLine::Init(args.size(), argv.data());
  const auto& command = *base::CommandLine::ForCurrentProcess();
  CHECK(!command.HasSwitch("single-process"));
  CHECK(command.GetSwitchValueASCII("type") == (browser ? "" : "renderer"));
  const base::FilePath assets("/assets");
  // The read-only VFS already contains the asset directory.
  for (int key : std::initializer_list<int>{
           base::DIR_QT_LIBRARY_DATA, base::DIR_ASSETS, base::DIR_EXE}) {
    CHECK(base::PathService::OverrideAndCreateIfNeeded(
        key, assets, /*is_absolute=*/true, /*create=*/false));
  }
  Probe host;
  auto headless = std::make_unique<headless::HeadlessBrowserImpl>(
      base::BindOnce(&Probe::Start, base::Unretained(&host)));
  headless::HeadlessContentMainDelegate delegate(std::move(headless));
  content::ContentMainParams params(&delegate);
  params.argc = args.size();
  params.argv = argv.data();
  std::fprintf(stderr, "ContentMain role=%s pid=%d argc=%d\n",
               browser ? "browser" : "renderer", getpid(), params.argc);
  return content::ContentMain(std::move(params));
}

}  // namespace genode_renderer
