#pragma once
#include <base/attached_dataspace.h>
#include <base/attached_ram_dataspace.h>
#include <base/heap.h>
#include <base/session_label.h>
#include <libc/component.h>
#include <report_session/connection.h>
#include <root/component.h>
#include <util/list.h>
#include <util/arg_string.h>
#include <string>

namespace Channel {
using namespace Genode;
constexpr size_t capacity = 16 * 4096; // sixteen legacy Report records
struct Handler {
    virtual ~Handler() = default;
    virtual void request(unsigned, std::string const &) = 0;
    virtual void response(std::string const &) = 0;
};
struct Session;
struct Link : List<Link>::Element { Session &session; explicit Link(Session &s) : session(s) { } };
struct Session : Rpc_object<Report::Session> {
    Link link { *this };
    List<Link> &sessions;
    Handler &handler;
    Session_label const label;
    Attached_ram_dataspace data;
    Signal_context_capability ready {};
    unsigned &sequence, token = 0;
    bool watching = false;
    std::string payload {};
    enum { IDLE, PENDING, RUNNING, READY } phase = IDLE;

    void dispatch() {
        if (phase != PENDING) return;
        phase = RUNNING;
        Libc::with_libc([&] {
            auto const copy = std::move(payload);
            handler.request(token, copy);
        });
    }
    Signal_handler<Session> work;
    Session(Env &env, List<Link> &list, Handler &h, unsigned &seq, Session_label const &name)
    : sessions(list), handler(h), label(name), data(env.ram(),env.rm(),capacity),
      sequence(seq), work(env.ep(), *this, &Session::dispatch) { sessions.insert(&link); }
    ~Session() { sessions.remove(&link); }

    Dataspace_capability dataspace() override { return data.cap(); }
    void submit(size_t len) override {
        if (phase != IDLE || !len || len > capacity) return;
        payload.assign(data.local_addr<char>(),len);
        token = ++sequence;
        phase = PENDING;
        work.local_submit();
    }
    void notify() {
        if (ready.valid() && phase == READY) Signal_transmitter(ready).submit();
    }
    void response_sigh(Signal_context_capability cap) override { ready=cap; notify(); }
    void finish(std::string const &reply) {
        watching=false;
        payload = reply.empty() || reply.size()>capacity ? R"({"error":"reply size"})" : reply;
        phase = READY;
        notify();
    }
    size_t obtain_response() override {
        if (phase != READY) return 0;
        Genode::memcpy(data.local_addr<char>(),payload.data(),payload.size());
        phase = IDLE;
        return payload.size();
    }
};

struct Root : Root_component<Session> {
    Env &env;
    Handler &handler;
    unsigned sequence = 0;
    List<Link> sessions {};
    Root(Env &e, Allocator &heap, Handler &h)
    : Root_component<Session>(&e.ep().rpc_ep(), &heap),env(e),handler(h) {
        env.parent().announce(env.ep().manage(*this));
    }
    Create_result _create_session(char const *args) override {
        if (Arg_string::find_arg(args,"buffer_size").aligned_size()!=capacity)
            throw Service_denied();
        if (Arg_string::find_arg(args,"ram_quota").aligned_size()<capacity)
            throw Insufficient_ram_quota();
        auto const label = label_from_args(args);
        Genode::log("Report session label=",label);
        return *new (md_alloc()) Session(env,sessions,handler,sequence,label);
    }
    Session_label request_label(unsigned token) const {
        for (auto *l=sessions.first(); l; l=l->next()) {
            auto const &s=l->session;
            if (s.phase==Session::RUNNING && s.token==token) return s.label;
        }
        return Session_label();
    }
    void consumed(unsigned token) {
        for (auto *l=sessions.first(); l; l=l->next()) {
            auto &s=l->session;
            if (s.phase==Session::RUNNING && s.token==token) s.phase=Session::IDLE;
        }
    }
    std::string generation {"0"};
    void watch(unsigned token,std::string const &seen) {
        for (Link *l=sessions.first(); l; l=l->next()) {
            Session &s=l->session;
            if (s.phase!=Session::RUNNING || s.token!=token) continue;
            if (generation!=seen) s.finish(generation);
            else s.watching=true;
            return;
        }
    }
    void changed(std::string const &value) {
        generation=value;
        for (Link *l=sessions.first(); l; l=l->next())
            if (l->session.watching) l->session.finish(generation);
    }
    // Look up a live request at completion. A disconnected client leaves no pointer.
    void finish(unsigned token, std::string const &reply) {
        for (Link *l=sessions.first(); l; l=l->next()) {
            auto *s=&l->session;
            if (s->phase==Session::RUNNING && s->token==token) { s->finish(reply); return; }
        }
    }
};

struct Client {
    Handler &handler;
    Report::Connection connection;
    Attached_dataspace data;
    bool pending = false;
    void receive() {
        Libc::with_libc([&] {
            size_t len = connection.obtain_response();
            if (!pending || !len || len > data.size()) return;
            std::string const copy(data.local_addr<char>(),len);
            pending = false;
            handler.response(copy);
        });
    }
    Signal_handler<Client> signal;
    Client(Env &e, Handler &h, char const *label="call")
    : handler(h),connection(e,label,capacity),data(e.rm(),connection.dataspace()),
      signal(e.ep(),*this,&Client::receive) { connection.response_sigh(signal); }
    bool send(std::string const &text) {
        if (pending || text.empty() || text.size()>capacity || text.size()>data.size()) return false;
        Genode::memcpy(data.local_addr<char>(),text.data(),text.size());
        pending=true;
        connection.submit(text.size());
        return true;
    }
};

// One extra Report session. Re-arm before notifying the UI so a change
// during a repaint cannot be lost. The provider owns the waiting state.
template<typename Owner> struct Watch : Handler {
    Owner &owner;
    Client client;
    void arm(std::string const &seen) { client.send("@watch:"+seen); }
    Watch(Env &env,Owner &o,char const *label="call"):owner(o),client(env,*this,label) { arm("-"); }
    void request(unsigned,std::string const &) override { }
    void response(std::string const &generation) override {
        arm(generation);
        owner.changed_generation(generation);
    }
};
}
