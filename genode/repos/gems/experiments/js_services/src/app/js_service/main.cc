/* One entrypoint and one isolate per service. Storage roles have separate /data mounts. */
#include <libc/component.h>
#include <fleet_memory.h>
#include <base/attached_rom_dataspace.h>
#include <os/reporter.h>
#include <v8.h>
#include <unicode/udata.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdexcept>
#ifdef FLEET_CAPACITY
#include "capacity.h"
#endif
#include <libplatform/libplatform.h>
#include <cerrno>
#include <cstdio>
#include <cstring>
#include <memory>
#include <string>

namespace Services {

struct Failure { char const *reason; };

/* Match the default Report session buffer, including the string terminator. */
constexpr size_t report_bytes = 4096;
struct Storage {
    char const *current;
    char const *tmp;

    void replace(std::string const &, bool stop_before = false) const;
};

static std::string read_file(char const *path, bool optional = false)
{
    std::unique_ptr<FILE, decltype(&fclose)> file(fopen(path, "rb"), fclose);
    if (!file) {
        if (optional && errno == ENOENT) return {};
        throw Failure {path};
    }
    std::string data;
    char bytes[report_bytes];
    while (size_t n = fread(bytes, 1, sizeof(bytes), file.get())) {
        data.append(bytes, n);
        if (optional && data.size() >= report_bytes)
            throw Failure {"snapshot exceeds the Report buffer"};
    }
    if (data.empty() || ferror(file.get())) throw Failure {path};
    return data;
}

void Storage::replace(std::string const &record, bool stop_before) const
{
    FILE *file = fopen(tmp, "wb");
    if (!file) throw Failure {"open temporary snapshot"};
    size_t const n = fwrite(record.data(), 1, record.size(), file);
    if (fclose(file) || n != record.size()) throw Failure {"write temporary snapshot"};
    if (stop_before) return;
    if (rename(tmp, current)) throw Failure {"replace snapshot"};
    if (read_file(current, true) != record) throw Failure {"read back snapshot"};
    Genode::log("committed bytes=", record.size());
}

static std::string generation()
{
    std::unique_ptr<FILE, decltype(&fclose)> file(fopen("/dev/urandom", "rb"), fclose);
    unsigned char bytes[16]; /* Same 128-bit generation as Folio. */
    if (!file || fread(bytes, 1, sizeof(bytes), file.get()) != sizeof(bytes))
        throw Failure {"service generation"};
    std::string id;
    char const *hex = "0123456789abcdef";
    for (auto b : bytes) { id += hex[b >> 4]; id += hex[b & 15]; }
    return id;
}

#ifdef FLEET_MEMORY_TRACE
static Genode::Env *probe_env;
static void measure(char const *stage, v8::Isolate *vm = nullptr)
{
    auto const pd = probe_env->pd().stats();
    v8::HeapStatistics h;
    if (vm) vm->GetHeapStatistics(&h);
    Genode::log("WORKMEM phase=", stage, " pd=", pd.ram.used.value,
                " caps=", pd.caps.used.value, " used=", vm ? h.used_heap_size() : 0,
                " total=", vm ? h.total_heap_size() : 0, " physical=", vm ? h.total_physical_size() : 0,
                " external=", vm ? h.external_memory() : 0);
}
#else
static inline void measure(char const *, v8::Isolate * = nullptr) { }
#endif

/* The VFS ROM backend supplies an immutable, page-aligned dataspace.
 * ICU retains its pointer after initialization, through process shutdown. */
static void init_icu()
{
    int const fd = open("/icudtl.dat", O_RDONLY);
    if (fd < 0) throw Failure {"ICU open"};
    struct stat st { };
    bool const valid = !fstat(fd, &st) && st.st_size > 0;
    void *data = valid ? mmap(nullptr, st.st_size, PROT_READ, MAP_SHARED, fd, 0)
                       : MAP_FAILED;
    close(fd);
    if (data == MAP_FAILED) throw Failure {"ICU mapping"};
    UErrorCode status = U_ZERO_ERROR;
    udata_setCommonData(data, &status);
    udata_setFileAccess(UDATA_ONLY_PACKAGES, &status);
    if (U_FAILURE(status)) throw Failure {"ICU initialization"};
}

struct Engine {
    std::unique_ptr<v8::Platform> platform;
    std::unique_ptr<v8::ArrayBuffer::Allocator> allocator;
    v8::Isolate *isolate = nullptr;
    v8::Global<v8::Context> context;
    v8::Global<v8::Function> receive;

    v8::Local<v8::String> string(std::string const &s) {
        return v8::String::NewFromUtf8(isolate, s.data(), v8::NewStringType::kNormal,
                                       int(s.size())).ToLocalChecked();
    }
    template <typename Fn>
    void run(Fn fn) {
        v8::Isolate::Scope entered(isolate);
        v8::HandleScope handles(isolate);
        if (context.IsEmpty()) context.Reset(isolate, v8::Context::New(isolate));
        auto ctx = context.Get(isolate);
        v8::Context::Scope scope(ctx);
        v8::TryCatch caught(isolate);
        if (fn(ctx)) return;
        if (caught.HasCaught() && !caught.Message().IsEmpty())
            Genode::error("service.js line ", caught.Message()->GetLineNumber(ctx).FromMaybe(0));
        throw Failure {"service script"};
    }
    Engine() {
        measure("engine");
        v8::V8::SetFlagsFromString("--single-threaded");
        platform = v8::platform::NewSingleThreadedDefaultPlatform();
        measure("platform");
        init_icu();
        measure("icu");
        v8::V8::InitializePlatform(platform.get());
        v8::V8::Initialize();
        allocator.reset(v8::ArrayBuffer::Allocator::NewDefaultAllocator());
        v8::Isolate::CreateParams params;
        params.array_buffer_allocator = allocator.get();
        measure("runtime");
        isolate = v8::Isolate::New(params);
        measure("isolate", isolate);
        auto program = read_file("/service.js");
        run([&](auto ctx) {
            measure("context", isolate);
            v8::Local<v8::Script> script;
            v8::Local<v8::Value> value;
            if (!v8::Script::Compile(ctx, string(program)).ToLocal(&script) ||
                !script->Run(ctx).ToLocal(&value) || !value->IsFunction()) return false;
            receive.Reset(isolate, value.As<v8::Function>());
            return true;
        });
        measure("program", isolate);
#ifdef FLEET_MEMORY_TRACE
        run([&](auto ctx) {
            v8::Local<v8::Script> script;
            v8::Local<v8::Value> value;
            bool ok = v8::Script::Compile(ctx, string(
                "new Intl.NumberFormat('de-DE').format(1234.5) === '1.234,5'")).ToLocal(&script)
                && script->Run(ctx).ToLocal(&value) && value->IsTrue();
            Genode::log("WORKTEST intl=", unsigned(ok));
            return ok;
        });
#endif
    }
    /* The trusted service script returns null or [channel, JSON, diagnostic].
       The console has no native callbacks, including no native print function. */
    void invoke(char const *name, std::string const &data, auto const &publish) {
        run([&](v8::Local<v8::Context> ctx) {
            v8::Local<v8::Value> args[] = { string(name), string(data) };
            v8::Local<v8::Value> reply;
            if (!receive.Get(isolate)->Call(ctx, ctx->Global(), 2, args).ToLocal(&reply))
                return false;
            if (reply->IsNullOrUndefined()) return true;
            if (!reply->IsArray()) return false;
            std::string fields[3];
            for (unsigned i = 0; i < 3; ++i) {
                v8::Local<v8::Value> value;
                if (!reply.As<v8::Array>()->Get(ctx, i).ToLocal(&value) || !value->IsString())
                    return false;
                if (value.As<v8::String>()->Utf8Length(isolate) >= int(report_bytes))
                    throw Failure {"service reply exceeds Report buffer"};
                v8::String::Utf8Value text(isolate, value);
                if (!*text) return false;
                fields[i].assign(*text, text.length());
            }
            publish(fields[0], fields[1], fields[2]);
            return true;
        });
    }
};

}

#include <agent.h>

namespace Services {
/* Translate the parent's HID resource report into rows. Only names from this
   deployment are exported. Numbers come from the PD's stats and allocation. */
static std::string resources(Genode::Node const &report)
{
    using namespace Genode;
    std::string rows = "[";
    report.for_each_sub_node("child", [&](Node const &child) {
        std::string name = child.attribute_value("name", String<64>()).string();
        if (name != "panel" && name != "browser" && name != "chromium" &&
            name != "js_store" && name != "js_console" && name != "js_notices" &&
            name != "js_monitor" && name != "js_bus") return;
        if (rows.size() > 1) rows += ',';
        auto status = child.has_attribute("exited") ? "exited" :
                      child.has_attribute("state") ? "incomplete" :
                      child.has_attribute("skipped_heartbeats") ? "unresponsive" : "running";
        rows += "[\"" + name + "\"," + std::to_string(child.attribute_value("version", 0UL));
        for (char const *type : {"ram", "caps"}) {
            child.with_sub_node(type, [&](Node const &budget) {
                for (char const *attr : {"used", "assigned"}) {
                    auto n = budget.attribute_value(attr, Number_of_bytes());
                    rows += "," + (budget.has_attribute(attr) ? std::to_string(size_t(n)) : "null");
                }
            }, [&] { rows += ",null,null"; });
        }
        rows += std::string(",\"") + status + "\"]";
    });
    return rows + "]";
}

struct Main {
    Libc::Env &env;
    std::string const role = read_file("/role");
    bool const notes = role == "notes" || role == "notes_fault";
    Storage const storage = notes ? Storage {"/data/note.json", "/data/note.tmp"}
                                  : Storage {"/data/collection.json", "/data/collection.tmp"};
    Engine engine;
    Genode::Constructible<Agent> agent;
    bool stopped = false;
    std::string committed;

    struct Input {
        Main &main;
        char const *name;
        Genode::Attached_rom_dataspace rom;
        Genode::Signal_handler<Input> handler {main.env.ep(), *this, &Input::update};

        void update() {
            Libc::with_libc([&] {
                try {
                    rom.update();
                    if (!rom.valid()) return;
                    if (!strcmp(name, "runtime_state")) {
                        auto node = rom.node();
                        if (node.has_type("state")) main.receive(name, resources(node));
                        return;
                    }
                    auto p = rom.local_addr<char const>();
                    auto end = static_cast<char const *>(memchr(p, 0, rom.size()));
                    if (!end || size_t(end-p) >= report_bytes)
                        throw Failure {"invalid Report extent"};
                    if (end != p) main.receive(name, std::string(p, size_t(end-p)));
                } catch (Failure const &f) { main.fail(f); }
            });
        }
        Input(Main &owner, char const *label)
        : main(owner), name(label), rom(main.env, label) {
            rom.sigh(handler);
            handler.local_submit();
        }
    };
    Genode::Constructible<Input> input, state, notice, metrics;
    Genode::Constructible<Genode::Reporter> output, evaluate;

    void fail(Failure const &f) {
        Genode::error(f.reason);
        stopped = true;
        env.parent().exit(1);
    }

    void receive(char const *name, std::string const &bytes) {
        if (stopped) return;
        engine.invoke(name, bytes, [&](std::string const &channel, std::string const &value,
                                       std::string const &diagnostic) {
            if (!channel.empty()) {
                bool const fault = role == "notes_fault" && (channel == "before" || channel == "after");
                bool const commit = notes && !strcmp(name, "request") && (channel == "commit" || fault);
                auto &publisher = channel == "evaluate" ? evaluate : output;
                if (!publisher.constructed() || (commit ? "state" : channel) != publisher->name().string())
                    throw Failure {"unexpected output channel"};
                if (commit || (role == "store" && !strcmp(name, "request") && value != committed)) {
                    storage.replace(value, channel == "before");
                    if (fault) {
                        stopped = true;
                        Genode::log("notes test exit ", channel.c_str(), " replacement");
                        env.parent().exit(channel == "before" ? 41 : 42);
                        return;
                    }
                    committed = value;
                }
                Genode::Const_byte_range_ptr record(value.c_str(), value.size()+1);
                if (publisher->generate(record) == Genode::Buffer_error::EXCEEDED)
                    throw Failure {"Report buffer exceeded"};
            }
            if (!diagnostic.empty()) Genode::log(diagnostic.c_str());
        });
    }

    Main(Libc::Env &e) : env(e) {
        Genode::log("standalone V8 ", v8::V8::GetVersion(), " role=", role.c_str());
        auto enable = [&](auto &pub, char const *name) {
            pub.construct(env, name, name, report_bytes);
            pub->enabled(true);
        };
        if (role.starts_with("svc_")) {
            agent.construct(env,engine,role);
        } else if (role == "store" || notes) {
            enable(output, "state");
            committed = read_file(storage.current, true);
            if (notes) receive("boot", generation());
            receive("restore", !notes && committed.empty() ? "null" : committed);
            input.construct(*this, "request");
        } else if (role == "notices") {
            enable(output, "notice");
            state.construct(*this, "state");
        } else if (role == "console") {
            enable(output, "result");
            state.construct(*this, "state");
            input.construct(*this, "evaluate");
        } else if (role == "monitor") {
            enable(output, "metrics");
            input.construct(*this, "runtime_state");
        } else if (role == "notes_probe") {
            enable(output, "request");
            state.construct(*this, "state");
        } else if (role == "probe") {
            enable(output, "request");
            enable(evaluate, "evaluate");
            state.construct(*this, "state");
            notice.construct(*this, "notice");
            metrics.construct(*this, "metrics");
            input.construct(*this, "result");
        } else throw Failure {"unknown role"};
    }
};
}

void Libc::Component::construct(Libc::Env &env)
{
#ifdef FLEET_MEMORY_TRACE
    Services::probe_env = &env;
    Services::measure("entry");
#endif
    Libc::with_libc([&] {
        Services::measure("libc");
#ifdef FLEET_MEMORY_TRACE
        bool released = false;
        try {
            struct Guard { bool &done; ~Guard() { done = true; } } guard {released};
            (void)std::string().at(0);
        } catch (std::out_of_range const &) {
            Genode::log("WORKTEST unwind=", unsigned(released));
        }
#endif
        try {
            static Services::Main app(env);
            Services::measure("ready", app.engine.isolate);
#ifdef FLEET_CAPACITY
            capacity_test(env);
#endif
        }
        catch (Services::Failure const &f) { Genode::error(f.reason); env.parent().exit(1); }
    });
}
