// One independent public browser. No V8 object or JS binding from a local app
// is installed in this Content embedder. The diagnostic renderer shares its
// process with the browser and therefore cannot be used for personal data.
#include "genode_browser/browser_api.h"

#include <algorithm>
#include <cstdio>
#include <memory>
#include <string>

#include "base/command_line.h"
#include "base/containers/flat_set.h"
#include "base/functional/bind.h"
#include "base/json/json_writer.h"
#include "base/path_service.h"
#include "base/strings/utf_string_conversions.h"
#include "base/values.h"
#include "base/strings/utf_string_conversion_utils.h"
#include "base/timer/timer.h"
#include "components/viz/common/frame_sinks/begin_frame_args.h"
#include "content/browser/devtools/devtools_video_consumer.h"
#include "content/public/app/content_main.h"
#include "content/public/browser/navigation_controller.h"
#include "content/public/browser/navigation_handle.h"
#include "content/public/browser/render_widget_host.h"
#include "content/public/browser/render_widget_host_view.h"
#include "content/public/browser/web_contents.h"
#include "content/public/browser/web_contents_observer.h"
#include "genode_browser/toolbar.h"
#include "headless/lib/browser/headless_browser_impl.h"
#include "headless/lib/browser/headless_web_contents_impl.h"
#include "headless/lib/headless_content_main_delegate.h"
#include "media/base/video_frame.h"
#include "net/base/net_errors.h"
#include "skia/ext/font_utils.h"
#include "third_party/blink/public/common/input/web_mouse_wheel_event.h"
#include "third_party/skia/include/core/SkCanvas.h"
#include "third_party/skia/include/core/SkFont.h"
#include "third_party/skia/include/core/SkPaint.h"
#include "third_party/skia/include/core/SkTypeface.h"
#include "ui/events/blink/blink_event_util.h"
#include "ui/events/event.h"
#include "ui/events/keycodes/dom/dom_code.h"
#include "ui/events/keycodes/dom/keycode_converter.h"
#include "ui/events/keycodes/keyboard_code_conversion.h"
#include "url/origin.h"

namespace genode_browser {
namespace {

using Action = Toolbar::Action;
using Type = blink::WebInputEvent::Type;
static_assert(kN32_SkColorType == kBGRA_8888_SkColorType,
              "Genode's x86_64 framebuffer expects BGRA byte order");

class Browser final : public content::WebContentsObserver {
 public:
  explicit Browser(const Browser_view& view)
      : view_(view), size_(view.width, view.height - Toolbar::kHeight),
        toolbar_(view) {}

  void Start(headless::HeadlessBrowser* browser) {
    browser_ = static_cast<headless::HeadlessBrowserImpl*>(browser)->GetWeakPtr();
    auto* context = browser->CreateBrowserContextBuilder()
                        .SetIncognitoMode(true)
                        .SetBlockNewWebContents(true)
                        .SetUserDataDir(base::FilePath("/tmp/browser"))
                        .Build();
    browser->SetDefaultBrowserContext(context);
    auto* tab = context->CreateWebContentsBuilder()
                    .SetWindowSize(size_)
                    .SetInitialURL(GURL(kStart))
                    .Build();
    if (!tab) {
      // WillRunMainMessageLoop installs the quit closure after Start returns.
      browser->BrowserMainThread()->PostTask(
          FROM_HERE, base::BindOnce(&headless::HeadlessBrowserImpl::ShutdownWithExitCode,
                                    browser_, 1));
      return;
    }
    auto* page = headless::HeadlessWebContentsImpl::From(tab);
    Observe(page->web_contents());
    Status();
    Message("Opening the start page", "");
    // Poll the Genode input buffer on the Chromium UI thread, once per
    // nominal Viz interval. Viz delivers actual page damage separately.
    timer_.Start(FROM_HERE, viz::BeginFrameArgs::DefaultInterval(),
                 this, &Browser::Pump);
    std::fprintf(stderr, "web_browser started %dx%d single process, temporary profile\n",
                 size_.width(), size_.height());
  }

 private:
  bool CanOffer() const {
    if (!view_.offer || first_frame_ || !error_.empty())
      return false;
    const auto& url = web_contents()->GetLastCommittedURL();
    return url.is_valid() && url.SchemeIsHTTPOrHTTPS() &&
           !url.has_username() && !url.has_password() &&
           !web_contents()->GetController().GetPendingEntry();
  }

  void Offer() {
    if (!CanOffer())
      return;
    // Read only the committed main frame at the user action. No JS callback
    // or service port is ever exposed to the document in this process.
    GURL::Replacements strip;
    strip.ClearQuery();
    strip.ClearRef();
    auto link = web_contents()->GetLastCommittedURL().ReplaceComponents(strip);
    base::Value::Dict metadata;
    metadata.Set("url", link.spec());
    metadata.Set("title", base::UTF16ToUTF8(web_contents()->GetTitle()));
    const auto bytes = base::WriteJson(metadata);
    toolbar_.OfferResult(bytes && view_.offer(view_.context, bytes->c_str(),
                                               bytes->size() + 1));
  }

  void Status() {
    auto& history = web_contents()->GetController();
    toolbar_.State(web_contents()->GetLastCommittedURL(), history.CanGoBack(),
                   history.CanGoForward(), progress_, error_, CanOffer());
  }

  void Message(const char* title, const char* detail) {
    SkBitmap image;
    image.allocN32Pixels(size_.width(), size_.height());
    SkCanvas canvas(image);
    canvas.clear(0xfffafbfa);
    SkPaint ink;
    ink.setColor(0xff142b39);
    const auto face = skia::DefaultTypeface();
    const int y = size_.height() / 2;
    canvas.drawString(title, 54, y, SkFont(face, 24), ink);
    ink.setColor(0xff536675);
    canvas.drawString(detail, 54, y + 30, SkFont(face, 15), ink);
    view_.present(view_.context, image.getPixels(), image.width(), image.height(),
                  image.rowBytes(), Toolbar::kHeight);
  }

  void DidStartLoading() override {
    progress_ = 0;
    Status();
  }

  void LoadProgressChanged(double progress) override {
    progress_ = progress;
    Status();
  }

  void DidFinishNavigation(content::NavigationHandle* handle) override {
    if (!handle->IsInPrimaryMainFrame())
      return;
    const auto error = handle->GetNetErrorCode();
    if (!handle->HasCommitted() && (error == net::OK || error == net::ERR_ABORTED))
      return;
    frames_.reset();
    ++generation_;
    first_frame_ = true;
    page_keys_.clear();
    pressed_ = false;
    error_.clear();
    if (handle->IsErrorPage() || error != net::OK) {
      error_ = net::IsCertificateError(error) ? "Certificate error" : "Load failed";
      Message(error_.c_str(), net::ErrorToString(error).c_str());
    } else {
      if (!handle->IsSameDocument())
        Message("Loading", "");
      StartFrames();
    }
    std::fprintf(stderr, "web_browser navigation origin=%s committed=%d net=%d\n",
                 url::Origin::Create(handle->GetURL()).Serialize().c_str(),
                 handle->HasCommitted(), error);
    Status();
  }

  void DidStopLoading() override {
    progress_ = 1.0;
    Status();
  }

  void PrimaryMainFrameRenderProcessGone(base::TerminationStatus) override {
    frames_.reset();
    error_ = "Renderer stopped";
    Message(error_.c_str(), "Press Ctrl+R to reload.");
    Status();
  }

  void WebContentsDestroyed() override {
    timer_.Stop();
    frames_.reset();
    weak_.InvalidateWeakPtrs();
    // A page can close this single tab. Never destroy its browser context
    // from inside a WebContents destruction notification.
    if (browser_)
      browser_->BrowserMainThread()->PostTask(
          FROM_HERE, base::BindOnce(&headless::HeadlessBrowserImpl::Shutdown, browser_));
  }

  void Pump() {
    view_.drain_input(view_.context, this, [](void* receiver, Browser_event event) {
      static_cast<Browser*>(receiver)->Input(event);
    });
    if (quit_) {
      timer_.Stop();
      frames_.reset();
      if (browser_)
        browser_->Shutdown();
    }
  }

  void StartFrames() {
    auto* widget = web_contents()->GetRenderWidgetHostView();
    if (!widget) {
      error_ = "No page surface";
      Message(error_.c_str(), "Press Ctrl+R to reload.");
      return;
    }
    // Subscribe directly to the page's Viz surface. A child-frame repaint
    // (e.g. a fetch callback) need not produce another host compositor ack.
    frames_ = std::make_unique<content::DevToolsVideoConsumer>(
        base::BindRepeating(&Browser::Frame, weak_.GetWeakPtr(), generation_));
    frames_->SetFormat(media::PIXEL_FORMAT_ARGB);
    frames_->SetMinCapturePeriod(viz::BeginFrameArgs::DefaultInterval());
    frames_->SetMinAndMaxFrameSize(size_, size_);
    frames_->SetFrameSinkId(widget->GetRenderWidgetHost()->GetFrameSinkId());
    frames_->StartCapture();
  }

  void Frame(uint64_t generation, scoped_refptr<media::VideoFrame> frame) {
    if (generation != generation_ || !error_.empty() || quit_)
      return;
    // ARGB is byte-ordered BGRA on x86_64. Borrow the read-only mapping
    // only for the synchronous blit so Viz can recycle it on return.
    if (!frame || !frame->IsMappable() || frame->format() != media::PIXEL_FORMAT_ARGB ||
        frame->visible_rect().size() != size_ || frame->stride(0) < size_.width() * 4) {
      error_ = "Surface error";
      Message(error_.c_str(), "Chromium returned an incompatible frame.");
      Status();
      return;
    }
    view_.present(view_.context, frame->visible_data(0), size_.width(),
                  size_.height(), frame->stride(0), Toolbar::kHeight);
    if (first_frame_) {
      first_frame_ = false;
      Status();
      std::fprintf(stderr, "web_browser content frame %dx%d generation=%llu\n",
                   size_.width(), size_.height(),
                   static_cast<unsigned long long>(generation_));
    }
  }

  void Navigate(Action action) {
    auto& history = web_contents()->GetController();
    switch (action) {
      case Action::Back:
        if (history.CanGoBack())
          history.GoBack();
        break;
      case Action::Forward:
        if (history.CanGoForward())
          history.GoForward();
        break;
      case Action::Reload:
        history.Reload(content::ReloadType::NORMAL, true);
        break;
      case Action::Home:
      case Action::Navigate: {
        GURL destination = action == Action::Home ? GURL(kStart) : toolbar_.Destination();
        if (destination.is_valid()) {
          toolbar_.Blur();
          headless::HeadlessWebContentsImpl::From(browser_.get(), web_contents())
              ->OpenURL(destination);
        }
        break;
      }
      case Action::Offer:
        Offer();
        break;
      case Action::Quit:
        quit_ = true;
        break;
      case Action::None:
        break;
    }
  }

  void FocusPage(bool focus) {
    if (focus)
      web_contents()->Focus();
    else if (auto* view = web_contents()->GetRenderWidgetHostView())
      view->GetRenderWidgetHost()->Blur();
  }

  void Key(const Browser_event& e) {
    // This BSD port disables EvdevCodeToDomCode, but its native table uses
    // XKB codes. XKB reserves 0..7 before the Linux/Genode keycode range.
    const int native = e.key + 8;
    const auto code = ui::KeycodeConverter::NativeKeycodeToDomCode(native);
    const bool down = e.type == Browser_event::Key_down;
    ui::DomKey key;
    ui::KeyboardCode vkey = ui::VKEY_UNKNOWN;
    const bool known = ui::DomCodeToUsLayoutDomKey(code, flags_, &key, &vkey);
    if (e.character >= 0x20 && e.character != 0x7f &&
        base::IsValidCodepoint(e.character))
      key = ui::DomKey::FromCharacter(e.character);
    else if (!known)
      return;
    const int modifier = ui::ModifierDomKeyToEventFlag(key);
    flags_ = down ? flags_ | modifier : flags_ & ~modifier;
    // An address-bar Enter or browser shortcut can move focus before key-up.
    // Send releases only for keys actually delivered to this page.
    if (!down && !page_keys_.erase(e.key))
      return;
    const auto character = key.IsCharacter() ? key.ToCharacter() : 0;
    const bool was_editing = toolbar_.editing();
    Action action = down ? toolbar_.Key(vkey, character, flags_) : Action::None;
    if (action != Action::None)
      Navigate(action);
    if (toolbar_.editing() != was_editing)
      FocusPage(!toolbar_.editing());
    if (action != Action::None || was_editing || toolbar_.editing() || !error_.empty())
      return;
    auto* widget = web_contents()->GetRenderWidgetHostView();
    if (!widget)
      return;
    content::NativeWebKeyboardEvent event(
        down ? Type::kRawKeyDown : Type::kKeyUp,
        ui::EventFlagsToWebEventModifiers(flags_), base::TimeTicks::Now());
    event.windows_key_code = vkey;
    event.native_key_code = native;
    event.dom_key = key;
    event.dom_code = static_cast<int>(code);
    const bool text = down && (character >= 0x20 || key == ui::DomKey::ENTER) &&
                      key != ui::DomKey::DEL &&
                      !(flags_ & (ui::EF_CONTROL_DOWN | ui::EF_ALT_DOWN | ui::EF_COMMAND_DOWN));
    if (text) {
      std::u16string utf16;
      base::WriteUnicodeCharacter(character, &utf16);
      static_assert(blink::WebKeyboardEvent::kTextLengthCap >= 2);
      std::copy(utf16.begin(), utf16.end(), event.text);
      std::copy(utf16.begin(), utf16.end(), event.unmodified_text);
    }
    auto* host = widget->GetRenderWidgetHost();
    if (down)
      page_keys_.insert(e.key);
    host->ForwardKeyboardEvent(event);
    if (text) {
      event.SetType(Type::kChar);
      host->ForwardKeyboardEvent(event);
    }
  }

  void Input(const Browser_event& e) {
    if (quit_ || !web_contents())
      return;
    if (e.type == Browser_event::Quit) {
      quit_ = true;
      return;
    }
    if (e.type == Browser_event::Blur || e.type == Browser_event::Focus) {
      flags_ = 0;
      page_keys_.clear();
      pressed_ = false;
      toolbar_.Blur();
      FocusPage(e.type == Browser_event::Focus);
      return;
    }
    if (e.type == Browser_event::Key_down || e.type == Browser_event::Key_up) {
      Key(e);
      return;
    }
    if (e.y < Toolbar::kHeight && !pressed_) {
      if (e.type == Browser_event::Down) {
        Navigate(toolbar_.Click(e.x));
        FocusPage(!toolbar_.editing());
      }
      return;
    }
    if (e.type == Browser_event::Down) {
      toolbar_.Blur();
      FocusPage(true);
    }
    auto* widget = web_contents()->GetRenderWidgetHostView();
    if (!widget || !error_.empty())
      return;
    auto* host = widget->GetRenderWidgetHost();
    const gfx::PointF position(e.x, e.y - Toolbar::kHeight);
    const auto now = base::TimeTicks::Now();
    const int modifiers = ui::EventFlagsToWebEventModifiers(flags_);
    if (e.type == Browser_event::Wheel) {
      blink::WebMouseWheelEvent event(Type::kMouseWheel, modifiers, now);
      event.SetPositionInWidget(position);
      event.SetPositionInScreen(position);
      event.wheel_ticks_x = e.dx;
      event.wheel_ticks_y = e.dy;
      event.delta_x = event.wheel_ticks_x * ui::MouseWheelEvent::kWheelDelta;
      event.delta_y = event.wheel_ticks_y * ui::MouseWheelEvent::kWheelDelta;
      event.event_action = blink::WebMouseWheelEvent::GetPlatformSpecificDefaultEventAction(event);
      // Direct delivery skips Aura's phase handler. Pair each discrete
      // Genode wheel event as Chromium's InputHandler::InjectWheelEvent does.
      event.phase = blink::WebMouseWheelEvent::kPhaseBegan;
      host->ForwardWheelEvent(event);
      event.delta_x = event.delta_y = 0;
      event.wheel_ticks_x = event.wheel_ticks_y = 0;
      event.phase = blink::WebMouseWheelEvent::kPhaseEnded;
      event.dispatch_type = blink::WebInputEvent::DispatchType::kEventNonBlocking;
      host->ForwardWheelEvent(event);
      return;
    }
    using Button = blink::WebMouseEvent::Button;
    bool move = e.type == Browser_event::Move;
    if (e.type == Browser_event::Up && !pressed_)
      return;
    if (!move)
      pressed_ = e.type == Browser_event::Down;
    blink::WebMouseEvent event(
        move ? Type::kMouseMove : pressed_ ? Type::kMouseDown : Type::kMouseUp,
        position, position, move && !pressed_ ? Button::kNoButton : Button::kLeft,
        move ? 0 : 1, modifiers | (pressed_ ? blink::WebInputEvent::kLeftButtonDown : 0), now);
    host->ForwardMouseEvent(event);
  }

  const Browser_view& view_;
  const gfx::Size size_;
  Toolbar toolbar_;
  base::WeakPtr<headless::HeadlessBrowserImpl> browser_;
  std::unique_ptr<content::DevToolsVideoConsumer> frames_;
  base::RepeatingTimer timer_;
  bool quit_ = false, pressed_ = false;
  bool first_frame_ = true;
  base::flat_set<unsigned> page_keys_;
  uint64_t generation_ = 0;
  int flags_ = 0;
  double progress_ = 0;
  std::string error_;
  base::WeakPtrFactory<Browser> weak_{this};
};

}  // namespace
}  // namespace genode_browser

extern "C" int browser_main(const Browser_view* view) {
  const std::string size = "--window-size=" + std::to_string(view->width) + "," +
                           std::to_string(view->height - genode_browser::Toolbar::kHeight);
  const char* argv[] = {"web_browser", "--single-process", "--no-sandbox",
                        "--use-gl=disabled", "--disable-gpu", "--disable-gpu-compositing",
                        "--no-system-proxy-config-service", "--lang=en-US", size.c_str()};
  constexpr int argc = std::size(argv);
  base::CommandLine::Init(argc, argv);
  const base::FilePath assets("/assets");
  // This absolute directory is supplied by the read-only ROM mount.
  // Chromium's default override also tries to create an absent directory.
  for (const int key : {base::DIR_ASSETS, base::DIR_EXE})
    if (!base::PathService::OverrideAndCreateIfNeeded(
            key, assets, /*is_absolute=*/true, /*create=*/false))
      return 1;
  genode_browser::Browser host(*view);
  auto browser = std::make_unique<headless::HeadlessBrowserImpl>(
      base::BindOnce(&genode_browser::Browser::Start, base::Unretained(&host)));
  headless::HeadlessContentMainDelegate delegate(std::move(browser));
  content::ContentMainParams params(&delegate);
  params.argc = argc;
  params.argv = argv;
  return content::ContentMain(std::move(params));
}
