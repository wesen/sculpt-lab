#include <channel.h>

struct Records : Channel::Handler {
    Genode::Sliced_heap heap;
    Channel::Root root;
    void request(unsigned id,std::string const &value) override {
        Genode::log("records echo token=",id," bytes=",value.size());
        root.finish(id,value);
    }
    void response(std::string const &) override { }
    Records(Libc::Env &env) : heap(env.ram(),env.rm()),root(env,heap,*this) { }
};

void Libc::Component::construct(Libc::Env &env) {
    Libc::with_libc([&] { static Records service(env); });
}
