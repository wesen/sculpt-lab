#pragma once
#include <os/dynamic_rom_session.h>
#include <os/static_root.h>

namespace Services {
// The only consumer of this single-session ROM is the nested init.
struct Graph : Genode::Dynamic_rom_session::Content_producer {
    std::string text {"config\n-\n"};
    Genode::Dynamic_rom_session session;
    Genode::Static_root<Genode::Rom_session> root;
    Graph(Genode::Env &env)
    : session(env.ep(),env.ram(),env.rm(),*this),root(session.cap()) {
        env.parent().announce(env.ep().manage(root));
    }
    Result produce_content(Genode::Byte_range_ptr const &dst) override {
        if (text.size()+1>dst.num_bytes) return Genode::Buffer_error::EXCEEDED;
        ::memset(dst.start,0,dst.num_bytes);
        Genode::memcpy(dst.start,text.data(),text.size());
        return Genode::Ok();
    }
    void publish(std::string const &value) {
        text=value;
        session.trigger_update();
    }
};
}
