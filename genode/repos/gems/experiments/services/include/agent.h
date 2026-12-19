#pragma once
#include <channel.h>
#include <http.h>

namespace Services {
struct Agent : Channel::Handler, Http::Handler {
    Genode::Constructible<Http> http;
    Genode::Constructible<Channel::Watch<Agent>> watch;
    void changed_generation(std::string const &value) { http->generation=value; }
    Genode::Constructible<Timer::Connection> clock;
    void dispatch(char const *route,std::string const &body) override { event(route,body); }
    Libc::Env &env;
    Engine &engine;
    Genode::Sliced_heap heap;
    Channel::Client client;
    Genode::Constructible<Channel::Root> root;

    static void send(v8::FunctionCallbackInfo<v8::Value> const &args) {
        auto &self = *static_cast<Agent *>(args.Data().As<v8::External>()->Value());
        auto iso=args.GetIsolate();
        args.GetReturnValue().Set(false);
        if (args.Length()!=3 || !args[0]->IsString() || !args[1]->IsUint32() || !args[2]->IsString()) return;
        if (args[2].As<v8::String>()->Utf8Length(iso)>int(Channel::capacity)) return;
        v8::String::Utf8Value op(iso,args[0]), s(iso,args[2]);
        if (!*op || !*s) return;
        auto token=args[1].As<v8::Uint32>()->Value();
        std::string text(*s,s.length());
        bool ok=true;
        if (!strcmp(*op,"time") && (self.clock.constructed() || self.http.constructed())) {
            auto &timer=self.clock.constructed() ? *self.clock : self.http->timer;
            args.GetReturnValue().Set(double(timer.elapsed_us()));
            return;
        }
        if (!strcmp(*op,"changed") && self.root.constructed()) self.root->changed(std::to_string(token));
        else if (!strcmp(*op,"call")) ok=self.client.send(text);
        else if (!strcmp(*op,"reply") && self.root.constructed()) self.root->finish(token,text);
        else if ((!strcmp(*op,"http") || !strcmp(*op,"page")) && self.http.constructed())
            self.http->finish(token,text,!strcmp(*op,"page"));
        else if (!strcmp(*op,"log")) Genode::log(text.c_str());
        else ok=false;
        args.GetReturnValue().Set(ok);
    }
    void event(char const *topic,std::string const &text) {
        try {
            engine.invoke(topic,text,[](auto const &,auto const &,auto const &) {});
            engine.isolate->PerformMicrotaskCheckpoint();
        } catch (Failure const &f) {
            Genode::error(f.reason);
            env.parent().exit(1);
        }
    }
    void request(unsigned id,std::string const &value) override {
        if (value.starts_with("@watch:")) { root->watch(id,value.substr(7)); return; }
        auto key=std::to_string(id);
        event(key.c_str(),value);
    }
    void response(std::string const &value) override { event("response",value); }
    Agent(Libc::Env &e, Engine &v, std::string const &role)
    : env(e),engine(v),heap(env.ram(),env.rm()),client(e,*this) {
        v.run([&](v8::Local<v8::Context> ctx) {
            auto function=v8::Function::New(ctx,send,v8::External::New(v.isolate,this)).ToLocalChecked();
            return ctx->Global()->Set(ctx,v.string("host"),function).FromMaybe(false);
        });
        event("start",role);
        if (role=="svc_app" || role=="svc_studio") {
            clock.construct(env);
            root.construct(env,heap,*this);
        }
        if (role=="svc_http" || role=="svc_gateway") http.construct(env,*this,role=="svc_gateway");
        if (role=="svc_gateway") watch.construct(env,*this);
    }
};
}
