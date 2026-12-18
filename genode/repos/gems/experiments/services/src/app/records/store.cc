#include <channel.h>
#include <database.h>

struct Records : Channel::Handler {
    Genode::Sliced_heap heap;
    Database database {};
    Genode::Constructible<Channel::Root> root {};
    void request(unsigned id,std::string const &value) override {
        try { root->finish(id,database.run(value)); }
        catch (int rc) {
            Genode::error("database rc=",rc);
            root->finish(id,R"({"error":"database"})");
        }
    }
    void response(std::string const &) override { }
    Records(Libc::Env &env) : heap(env.ram(),env.rm()) {
        try {
            database.open("/data/notes.db");
            Genode::log("SQLite ",database.run(R"({"op":"check"})").c_str());
            root.construct(env,heap,*this);
        } catch (int rc) {
            Genode::error("SQLite startup rc=",rc," ",database.error());
            env.parent().exit(1);
        }
    }
};
void Libc::Component::construct(Libc::Env &env) {
    Libc::with_libc([&] { static Records service(env); });
}
