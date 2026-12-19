#pragma once
#include <channel.h>
#include <http.h>
#include <graph.h>
#include <terminal_session/connection.h>

namespace Services {
struct Agent : Channel::Handler, Http::Handler {
    // The development operator owns a private QEMU Unix socket. No HTTP
    // route enters this dispatcher. A newline resynchronizes an interrupted frame.
    struct Operator {
        Agent &owner;
        Terminal::Connection terminal;
        std::string frame;
        bool overflow=false;
        void drain() {
            Libc::with_libc([&] {
                char chunk[report_bytes];
                while (auto n=terminal.read(chunk,sizeof(chunk))) {
                    for (size_t i=0;i<n;i++) {
                        if (chunk[i]=='\n') {
                            if (overflow) acknowledge("error: frame too large");
                            else if (!frame.empty()) owner.event("operator",frame);
                            frame.clear();
                            overflow=false;
                        } else if (frame.size()<Channel::capacity) frame+=chunk[i];
                        else overflow=true;
                    }
                }
            });
        }
        void acknowledge(std::string reply) {
            reply+='\n';
            terminal.write(reply.data(),reply.size());
        }
        Genode::Signal_handler<Operator> signal;
        Operator(Libc::Env &env,Agent &agent)
        : owner(agent),terminal(env),signal(env.ep(),*this,&Operator::drain) {
            terminal.read_avail_sigh(signal);
            Genode::log("Studio operator connected");
        }
    };
    Genode::Constructible<Operator> admin;
    Genode::Constructible<Http> http;
    Genode::Constructible<Channel::Watch<Agent>> watch;
    void changed_generation(std::string const &value) { http->generation=value; }
    Genode::Constructible<Timer::Connection> clock;
    void wake() {
        Libc::with_libc([&] { event("alarm",""); });
    }
    void dispatch(char const *route,std::string const &body) override { event(route,body); }
    Libc::Env &env;
    Engine &engine;
#ifdef FLEET_HEAP
    // Keep the JS service's one-shot alarm independent of profiling.
    Genode::Constructible<Timer::Connection> sampler;
    void sample_heap() {
        Libc::with_libc([&] {
            v8::Isolate::Scope scope(engine.isolate);
            Fleet_heap_sample stats {};
            stats.read<v8::HeapStatistics>(engine.isolate);
            report_heap(env,stats,"worker");
        });
    }
    Genode::Signal_handler<Agent> sample_signal {env.ep(),*this,&Agent::sample_heap};
#endif
    Genode::Sliced_heap heap;
    Genode::Signal_handler<Agent> alarm;
    Genode::Constructible<Graph> graph;
    Genode::Constructible<Channel::Client> client;
    struct Port : Channel::Handler {
        Agent &owner;
        char const *topic;
        Channel::Client channel;
        Port(Agent &a,char const *name) : owner(a),topic(name),channel(a.env,*this,"control") { }
        void request(unsigned,std::string const &) override { }
        void response(std::string const &s) override { owner.event(topic,s); }
    };
    Genode::Constructible<Port> control,inbox;
    std::string state;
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
        if (!strcmp(*op,"exit") && self.control.constructed()) {
            self.env.parent().exit(1);
            return;
        }
        if (!strcmp(*op,"alarm") && (self.graph.constructed() || self.control.constructed()) && self.clock.constructed())
            self.clock->trigger_once(token);
        else if (!strcmp(*op,"ack") && self.admin.constructed()) self.admin->acknowledge(text);
        else if (!strcmp(*op,"changed") && self.root.constructed()) self.root->changed(std::to_string(token));
        else if (!strcmp(*op,"call")) {
            if (!self.client.constructed()) self.client.construct(self.env,self);
            ok=self.client->send(text);
        }
        else if (!strcmp(*op,"control") && self.control.constructed()) ok=self.control->channel.send(text);
        else if (!strcmp(*op,"inbox") && self.inbox.constructed()) ok=self.inbox->channel.send(text);
        else if (!strcmp(*op,"graph") && self.graph.constructed()) self.graph->publish(text);
        else if (!strcmp(*op,"source") && self.root.constructed()) {
            args.GetReturnValue().Set(self.engine.string(self.root->request_label(token).string()));
            return;
        }
        else if (!strcmp(*op,"state") && self.graph.constructed()) {
            args.GetReturnValue().Set(self.engine.string(self.state));
            return;
        }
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
        if (graph.constructed() && !strcmp(root->request_label(id).string(),"fleet -> state")) {
            state=value;
            root->consumed(id);
            if (value.find("exited")!=std::string::npos) event("child_exit",value);
            return;
        }
        if (value.starts_with("@watch:")) { root->watch(id,value.substr(7)); return; }
        auto key=std::to_string(id);
        event(key.c_str(),value);
    }
    void response(std::string const &value) override { event("response",value); }
    Agent(Libc::Env &e, Engine &v, std::string const &role)
    : env(e),engine(v),heap(env.ram(),env.rm()),alarm(env.ep(),*this,&Agent::wake) {
        v.run([&](v8::Local<v8::Context> ctx) {
            auto function=v8::Function::New(ctx,send,v8::External::New(v.isolate,this)).ToLocalChecked();
            return ctx->Global()->Set(ctx,v.string("host"),function).FromMaybe(false);
        });
        if (role=="svc_manager") graph.construct(env);
        if (role=="svc_worker" || role=="svc_web") {
            control.construct(*this,"control");
            inbox.construct(*this,"inbox");
        }
        event("start",role);
#ifdef FLEET_HEAP
        if (control.constructed()) {
            sampler.construct(env);
            sampler->sigh(sample_signal);
            sampler->trigger_periodic(1000000);
        }
#endif
        if (role=="svc_app" || role=="svc_studio" || graph.constructed() || control.constructed()) {
            clock.construct(env);
            if (control.constructed() || graph.constructed()) clock->sigh(alarm);
            root.construct(env,heap,*this);
        }
        if (role=="svc_http" || role=="svc_gateway" || role=="svc_web") http.construct(env,*this,role);
        if (role=="svc_studio" || graph.constructed()) admin.construct(env,*this);
        if (role=="svc_gateway") watch.construct(env,*this);
    }
};
}
