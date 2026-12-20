// A trusted, self-contained HTML application. No WebContents, network
// service, or second V8 context participates in this document.
#include "document.h"
#ifdef FLEET_HEAP
#include "fleet_heap_sample.h"
#ifdef FLEET_PRESSURE
#include "partition_alloc/memory_reclaimer.h"
#endif
#endif

#include <algorithm>
#include <memory>
#include <string>

#include "base/at_exit.h"
#include "base/command_line.h"
#include "base/feature_list.h"
#include "base/files/file.h"
#include "base/files/memory_mapped_file.h"
#include "base/i18n/icu_util.h"
#include "base/memory/madv_free_discardable_memory_allocator_posix.h"
#include "base/message_loop/message_pump.h"
#include "base/message_loop/message_pump_type.h"
#include "base/no_destructor.h"
#include "base/run_loop.h"
#include "base/strings/utf_string_conversion_utils.h"
#include "base/task/thread_pool/thread_pool_instance.h"
#include "cc/paint/paint_record.h"
#include "mojo/core/embedder/embedder.h"
#include "mojo/public/cpp/bindings/binder_map.h"
#include "services/metrics/public/cpp/ukm_source_id.h"
#include "third_party/blink/public/common/input/web_keyboard_event.h"
#include "third_party/blink/public/common/input/web_mouse_event.h"
#include "third_party/blink/public/common/storage_key/storage_key.h"
#include "third_party/blink/public/common/tokens/tokens.h"
#include "third_party/blink/public/common/web_preferences/web_preferences.h"
#include "third_party/blink/public/platform/platform.h"
#include "third_party/blink/public/platform/scheduler/web_thread_scheduler.h"
#include "third_party/blink/public/resources/grit/blink_resources.h"
#include "third_party/blink/public/web/blink.h"
#include "third_party/blink/renderer/bindings/core/v8/script_controller.h"
#include "third_party/blink/renderer/bindings/core/v8/v8_binding_for_core.h"
#include "third_party/blink/renderer/bindings/core/v8/v8_element.h"
#include "third_party/blink/renderer/core/core_initializer.h"
#include "third_party/blink/renderer/core/frame/local_dom_window.h"
#include "third_party/blink/renderer/core/frame/local_frame.h"
#include "third_party/blink/renderer/core/frame/local_frame_view.h"
#include "third_party/blink/renderer/core/frame/settings.h"
#include "third_party/blink/renderer/core/frame/visual_viewport.h"
#include "third_party/blink/renderer/core/input/event_handler.h"
#include "third_party/blink/renderer/core/loader/empty_clients.h"
#include "third_party/blink/renderer/core/page/focus_controller.h"
#include "third_party/blink/renderer/core/page/page.h"
#include "third_party/blink/renderer/platform/bindings/dom_wrapper_world.h"
#include "third_party/blink/renderer/platform/bindings/script_state.h"
#include "third_party/blink/renderer/platform/heap/persistent.h"
#include "third_party/blink/renderer/platform/scheduler/public/agent_group_scheduler.h"
#include "third_party/blink/renderer/platform/scheduler/public/main_thread.h"
#include "third_party/blink/renderer/platform/scheduler/public/main_thread_scheduler.h"
#include "third_party/blink/renderer/platform/wtf/shared_buffer.h"
#include "third_party/skia/include/core/SkCanvas.h"
#include "third_party/skia/include/core/SkSurface.h"
#include "ui/base/l10n/l10n_util.h"
#include "ui/base/resource/resource_bundle.h"
#include "ui/events/keycodes/keyboard_code_conversion.h"
#include "v8/include/v8.h"

namespace blink {
namespace {

class AppPlatform final : public Platform {
 public:
  WebString DefaultLocale() override { return WebString::FromASCII("en-US"); }

  WebString QueryLocalizedString(int id) override {
    return WebString::FromUTF16(l10n_util::GetStringUTF16(id));
  }

  WebString QueryLocalizedString(int id, const WebString& a) override {
    return WebString::FromUTF16(l10n_util::GetStringFUTF16(id, a.Utf16()));
  }

  WebString QueryLocalizedString(int id,
                                 const WebString& a,
                                 const WebString& b) override {
    return WebString::FromUTF16(
        l10n_util::GetStringFUTF16(id, a.Utf16(), b.Utf16()));
  }

  std::string GetDataResourceString(int id) override {
    // Includes the Brotli-compressed UA stylesheets in blink_resources.pak.
    return ui::ResourceBundle::GetSharedInstance().LoadDataResourceString(id);
  }
};

// Blink and gin initialize once per process. These objects outlive the page
// and the entrypoint's final call to blink_stop().
struct Application {
  base::AtExitManager at_exit;
  Blink_callbacks callbacks;
  AppPlatform platform;
  mojo::BinderMap binders;
  std::unique_ptr<scheduler::WebThreadScheduler> scheduler;
  Persistent<AgentGroupScheduler> group;
  Persistent<Page> page;
  Persistent<LocalFrame> frame;
  gfx::Size size;
  bool pressed = false;
  bool first_paint = true;
  bool first_state = true;

  v8::Global<v8::Context> main_world;
  v8::Global<v8::Object> api;
  v8::Global<v8::Object> model;
  v8::Global<v8::Object> element;

  void Log(const char* message) const {
    callbacks.log(callbacks.user, message);
  }

  void ReleaseBindings() {
    api.Reset();
    model.Reset();
    element.Reset();
    main_world.Reset();
  }
};

Application* app = nullptr;

// Only the top-level trusted application uses this client. A web browser
// loading arbitrary origins must never attach this binding.
class AppFrameClient final : public EmptyLocalFrameClient {
 public:
  using Arguments = const v8::FunctionCallbackInfo<v8::Value>&;

  static void Log(Arguments args) {
    if (!args[0]->IsString())
      return;
    v8::String::Utf8Value text(args.GetIsolate(), args[0]);
    if (*text)
      app->Log(*text);
  }

  static void Send(Arguments args, void (*send)(void*, const char*, size_t)) {
    if (!send || !args[0]->IsString())
      return;
    v8::String::Utf8Value text(args.GetIsolate(), args[0]);
    if (*text)
      send(app->callbacks.user, *text, text.length());
  }

  static void Publish(Arguments args) { Send(args, app->callbacks.publish); }

  static void Request(Arguments args) { Send(args, app->callbacks.request); }

  static void Identity(Arguments args) {
    v8::Isolate* isolate = args.GetIsolate();
    bool match = isolate->GetCurrentContext() == app->main_world.Get(isolate) &&
                 args[0]->IsObject() &&
                 V8Element::HasInstance(isolate, args[1]);
    if (match && app->model.IsEmpty()) {
      app->model.Reset(isolate, args[0].As<v8::Object>());
      app->element.Reset(isolate, args[1].As<v8::Object>());
      app->Log("Blink retained the application model and DOM element");
    } else {
      match = match && app->model.Get(isolate)->StrictEquals(args[0]) &&
              app->element.Get(isolate)->StrictEquals(args[1]);
      app->Log(match ? "Blink model and DOM identity verified"
                     : "Blink model or DOM identity mismatch");
    }
    args.GetReturnValue().Set(match);
  }

  void DidCreateScriptContext(v8::Local<v8::Context> context,
                              int32_t world_id) override {
    if (world_id != DOMWrapperWorld::kMainWorldId)
      return;

    v8::Isolate* isolate = context->GetIsolate();
    v8::Context::Scope entered(context);
    auto api = v8::Object::New(isolate);
    auto bind = [&](const char* name, v8::FunctionCallback function) {
      api->CreateDataProperty(
             context, v8::String::NewFromUtf8(isolate, name).ToLocalChecked(),
             v8::Function::New(context, function).ToLocalChecked())
          .Check();
    };
    bind("log", Log);
    bind("publish", Publish);
    bind("request", Request);
    bind("identity", Identity);
    context->Global()
        ->CreateDataProperty(
            context, v8::String::NewFromUtf8Literal(isolate, "genode"), api)
        .Check();
    app->main_world.Reset(isolate, context);
    app->api.Reset(isolate, api);
    app->Log("Blink main world bound");
  }

  void WillReleaseScriptContext(v8::Local<v8::Context>,
                                int32_t world_id) override {
    if (world_id == DOMWrapperWorld::kMainWorldId)
      app->ReleaseBindings();
  }
};

class AppChromeClient final : public EmptyChromeClient {
 public:
  void AddMessageToConsole(LocalFrame*,
                           mojom::ConsoleMessageSource,
                           mojom::ConsoleMessageLevel,
                           const String& message,
                           unsigned,
                           const String&,
                           const String&) override {
    app->Log(message.Utf8().c_str());
  }
};

bool StartPlatform(const char* icu_path, const char* resources_path) {
  const char* argv[] = {"blink"};
  base::CommandLine::Init(1, argv);
  base::FeatureList::InitInstance("", "");

  base::File icu(base::FilePath(icu_path),
                 base::File::FLAG_OPEN | base::File::FLAG_READ);
  if (!icu.IsValid() ||
      !base::i18n::InitializeICUWithFileDescriptor(
          icu.TakePlatformFile(), base::MemoryMappedFile::Region::kWholeFile)) {
    app->Log("Blink could not initialize ICU");
    return false;
  }

  app->Log("Blink ICU ready");
  base::ThreadPoolInstance::CreateAndStartWithDefaultParams("Blink");
  mojo::core::Init();
  Platform::InitializeBlink();
  app->scheduler = scheduler::WebThreadScheduler::CreateMainThreadScheduler(
      base::MessagePump::Create(base::MessagePumpType::DEFAULT));
  // Skia's scaled-image cache calls the process-local allocator. Pages
  // remain backed if the libc implementation declines the MADV_FREE hint.
  static base::NoDestructor<base::MadvFreeDiscardableMemoryAllocatorPosix>
      cache;
  base::DiscardableMemoryAllocator::SetInstance(cache.get());

  base::FilePath resources(resources_path);
  auto locale_path = resources.DirName().AppendASCII("blink_strings_en-US.pak");
  base::File locale(locale_path, base::File::FLAG_OPEN | base::File::FLAG_READ);
  if (!locale.IsValid()) {
    app->Log("Blink could not open blink_strings_en-US.pak");
    return false;
  }
  ui::ResourceBundle::InitSharedInstanceWithPakFileRegion(
      std::move(locale), base::MemoryMappedFile::Region::kWholeFile);
  ui::ResourceBundle::GetSharedInstance().AddDataPackFromPath(
      resources, ui::kScaleFactorNone);
  if (app->platform.GetDataResourceString(IDR_UASTYLE_HTML_CSS).empty()) {
    app->Log("Blink resource pack has no HTML stylesheet");
    return false;
  }
  app->Log("Blink resources ready");
  blink::Initialize(&app->platform, &app->binders, app->scheduler.get());
  app->Log("Blink controller and V8 initialized");
  return true;
}

bool InstallPage(const char* html, size_t length) {
  // Follow InspectorOverlayAgent::LoadOverlayPageResource. Install only
  // into the initial empty document and never start a URL navigation.
  app->group = Thread::MainThread()
                   ->Scheduler()
                   ->ToMainThreadScheduler()
                   ->CreateAgentGroupScheduler();
  app->page = Page::CreateNonOrdinary(*MakeGarbageCollected<AppChromeClient>(),
                                      *app->group);
  app->page->UpdateColorProvidersForTest();
  Settings& settings = app->page->GetSettings();
  const web_pref::WebPreferences defaults;
  settings.SetDefaultFontSize(defaults.default_font_size);
  settings.SetDefaultFixedFontSize(defaults.default_fixed_font_size);
  auto& fonts = settings.GetGenericFontFamilySettings();
  fonts.UpdateStandard(AtomicString("sans-serif"));
  fonts.UpdateSansSerif(AtomicString("sans-serif"));
  fonts.UpdateSerif(AtomicString("serif"));
  fonts.UpdateFixed(AtomicString("monospace"));
  settings.SetScriptEnabled(true);
  settings.SetPluginsEnabled(false);
  settings.SetAcceleratedCompositingEnabled(false);

  app->frame = MakeGarbageCollected<LocalFrame>(
      MakeGarbageCollected<AppFrameClient>(), *app->page, nullptr, nullptr,
      nullptr, FrameInsertType::kInsertInConstructor, LocalFrameToken(),
      nullptr, nullptr);
  LocalFrame& frame = *app->frame;
  frame.SetView(MakeGarbageCollected<LocalFrameView>(frame, app->size));
  app->page->GetVisualViewport().SetSize(app->size);
  frame.Init(nullptr, DocumentToken(), nullptr, StorageKey(),
             ukm::kInvalidSourceId, KURL());
  CoreInitializer::GetInstance().ProvideModulesToPage(*app->page, "");
  app->Log("Blink installing HTML");
  auto data = SharedBuffer::Create();
  data->Append(html, length);
  frame.ForceSynchronousDocumentInstall(AtomicString("text/html"), data);
  if (app->api.IsEmpty()) {
    app->Log("Blink document did not create a script context");
    return false;
  }
  app->Log("Blink inline HTML parsed");
  return true;
}

ui::DomKey KeyForCodepoint(unsigned codepoint) {
  switch (codepoint) {
    case BLINK_KEY_LEFT:
      return ui::DomKey::ARROW_LEFT;
    case BLINK_KEY_RIGHT:
      return ui::DomKey::ARROW_RIGHT;
    case BLINK_KEY_UP:
      return ui::DomKey::ARROW_UP;
    case BLINK_KEY_DOWN:
      return ui::DomKey::ARROW_DOWN;
    case BLINK_KEY_HOME:
      return ui::DomKey::HOME;
    case BLINK_KEY_END:
      return ui::DomKey::END;
    case BLINK_KEY_DELETE:
      return ui::DomKey::DEL;
    default:
      if (base::IsValidCodepoint(codepoint))
        return ui::DomKey::FromCharacter(codepoint);
      return ui::DomKey::NONE;
  }
}

}  // namespace

extern "C" int blink_start(const Blink_callbacks* callbacks,
                           const char* html,
                           size_t length,
                           const char* icu_path,
                           const char* resources_path,
                           int width,
                           int height) {
  if (app || !callbacks || !callbacks->log || !html || !length || !icu_path ||
      !resources_path || width <= 0 || height <= 0)
    return 0;
  static base::NoDestructor<Application> application;
  app = application.get();
  app->callbacks = *callbacks;
  app->size = gfx::Size(width, height);
  if (!StartPlatform(icu_path, resources_path) || !InstallPage(html, length))
    return 0;
  blink_focus(1);
  blink_pump();
  return 1;
}

extern "C" void blink_pump() {
  base::RunLoop().RunUntilIdle();
}

#ifdef FLEET_HEAP
#ifdef FLEET_PRESSURE
extern "C" int blink_low_memory() {
  if (!app || app->main_world.IsEmpty())
    return 0;
  auto* state = ToScriptStateForMainWorld(app->frame.Get());
  if (!state || !state->ContextIsValid())
    return 0;
  ScriptState::Scope scope(state);
  state->GetIsolate()->LowMemoryNotification();
  return 1;
}

extern "C" void blink_reclaim() {
  partition_alloc::MemoryReclaimer::Instance()->ReclaimAll();
}
#endif

extern "C" int blink_heap_sample(Fleet_heap_sample* out) {
  if (!app || app->main_world.IsEmpty())
    return 0;
  auto* state = ToScriptStateForMainWorld(app->frame.Get());
  if (!state || !state->ContextIsValid())
    return 0;
  ScriptState::Scope scope(state);
  out->read<v8::HeapStatistics>(state->GetIsolate());
  return 1;
}
#endif

extern "C" int blink_paint(void* pixels, size_t stride_bytes) {
  auto info = SkImageInfo::Make(app->size.width(), app->size.height(),
                                kBGRA_8888_SkColorType, kOpaque_SkAlphaType);
  if (!pixels || !info.validRowBytes(stride_bytes))
    return 0;
  auto surface = SkSurfaces::WrapPixels(info, pixels, stride_bytes);
  if (!surface)
    return 0;
  // Genode supplies the frame clock. Blink lifecycle updates alone do not
  // service requestAnimationFrame callbacks in a Page without a compositor.
  app->page->Animate(base::TimeTicks::Now());
  auto& view = *app->frame->View();
  if (!view.UpdateAllLifecyclePhases(DocumentUpdateReason::kInspector)) {
    app->Log("Blink lifecycle did not reach paint");
    return 0;
  }
  cc::PaintRecord record = view.GetPaintRecord();
  SkCanvas* canvas = surface->getCanvas();
  canvas->clear(SK_ColorWHITE);
  record.Playback(canvas);
  if (app->first_paint) {
    app->Log(("Blink first frame, paint ops " +
              std::to_string(record.total_op_count()))
                 .c_str());
    app->first_paint = false;
  }
  return 1;
}

extern "C" void blink_focus(int focused) {
  auto& focus = app->page->GetFocusController();
  if (focused) {
    focus.SetActive(true);
    focus.SetFocusedFrame(app->frame.Get());
    focus.SetFocused(true);
  } else {
    focus.SetFocused(false);
    focus.SetActive(false);
    app->pressed = false;
  }
}

extern "C" void blink_pointer(int x, int y, int pressed) {
  using Type = WebInputEvent::Type;
  using Button = WebPointerProperties::Button;
  bool down = pressed != 0;
  bool move = app->pressed == down;
  Type type =
      move ? Type::kMouseMove : (down ? Type::kMouseDown : Type::kMouseUp);
  gfx::PointF point(x, y);
  WebMouseEvent event(type, point, point,
                      move && !down ? Button::kNoButton : Button::kLeft,
                      move ? 0 : 1, down ? WebInputEvent::kLeftButtonDown : 0,
                      base::TimeTicks::Now());
  app->pressed = down;
  auto& handler = app->frame->GetEventHandler();
  if (move)
    handler.HandleMouseMoveEvent(event, {}, {});
  else if (down)
    handler.HandleMousePressEvent(event);
  else
    handler.HandleMouseReleaseEvent(event);
}

extern "C" void blink_key(unsigned codepoint, int pressed) {
  ui::DomKey key = KeyForCodepoint(codepoint);
  if (key == ui::DomKey::NONE)
    return;
  auto code = ui::UsLayoutDomKeyToDomCode(key);
  // kKeyDown with text asks Blink to dispatch the character only if the
  // keydown was not consumed. Do not also send a kChar event.
  using Type = WebInputEvent::Type;
  WebKeyboardEvent event(pressed ? Type::kKeyDown : Type::kKeyUp,
                         WebInputEvent::kNoModifiers, base::TimeTicks::Now());
  event.dom_key = key;
  event.dom_code = static_cast<int>(code);
  event.windows_key_code = ui::DomCodeToUsLayoutNonLocatedKeyboardCode(code);
  if (pressed && base::IsValidCodepoint(codepoint)) {
    std::u16string text;
    base::WriteUnicodeCharacter(codepoint, &text);
    static_assert(WebKeyboardEvent::kTextLengthCap >= 2,
                  "A Unicode scalar can occupy two UTF-16 code units");
    std::copy(text.begin(), text.end(), event.text);
    std::copy(text.begin(), text.end(), event.unmodified_text);
  }
  app->frame->GetEventHandler().KeyEvent(event);
}

extern "C" void blink_state(const char* topic, const char* text, size_t length) {
  if (!topic || !text || length > v8::String::kMaxLength || app->api.IsEmpty())
    return;
  auto* script = ToScriptStateForMainWorld(app->frame.Get());
  if (!script || !script->ContextIsValid())
    return;
  ScriptState::Scope scope(script);
  auto* isolate = script->GetIsolate();
  v8::TryCatch errors(isolate);
  errors.SetVerbose(true);
  auto api = app->api.Get(isolate);
  v8::Local<v8::Value> handler;
  if (!api->Get(script->GetContext(),
                v8::String::NewFromUtf8Literal(isolate, "onstate"))
           .ToLocal(&handler) ||
      !handler->IsFunction())
    return;
  // Comparing isolates would allow multiple contexts. Both the current
  // document and the actual callback must belong to the original realm.
  v8::Local<v8::Context> origin;
  if (!handler.As<v8::Function>()->GetCreationContext().ToLocal(&origin) ||
      origin != script->GetContext() ||
      origin != app->main_world.Get(isolate)) {
    app->Log("Blink state callback has a different context");
    return;
  }
  v8::Local<v8::String> channel, value;
  if (!v8::String::NewFromUtf8(isolate, topic).ToLocal(&channel) ||
      !v8::String::NewFromUtf8(isolate, text, v8::NewStringType::kNormal,
                               static_cast<int>(length))
           .ToLocal(&value))
    return;
  v8::Local<v8::Value> args[] = {channel, value};
  auto result =
      app->frame->DomWindow()->GetScriptController().EvaluateMethodInMainWorld(
          handler.As<v8::Function>(), api, 2, args);
  if (result.IsEmpty()) {
    app->Log("Blink state callback failed");
  } else if (app->first_state) {
    app->Log("Blink state callback ran in the original main world");
    app->first_state = false;
  }
}

extern "C" void blink_stop() {
  if (app && app->page) {
    app->page->WillBeDestroyed();
    app->ReleaseBindings();
    app->frame.Clear();
    app->page.Clear();
    app->group.Clear();
    app->scheduler->Shutdown();
  }
}

}  // namespace blink
