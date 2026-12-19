#include <channel.h>
#include <database.h>
#include <timer_session/connection.h>

struct Records : Channel::Handler {
    Genode::Sliced_heap heap;
    Database database {};
    Timer::Connection timer;
    Genode::Constructible<Channel::Root> root {};
    void request(unsigned id,std::string const &value) override {
        try {
            auto start=timer.elapsed_us();
            auto const caller=root->request_label(id);
            auto result=database.run(value,caller.string());
            auto elapsed=timer.elapsed_us()-start;
            // Every database result is a nonempty JSON object.
            result.insert(1,"\"storageUs\":"+std::to_string(elapsed)+",");
            root->finish(id,result);
        }
        catch (int rc) {
            Genode::error("database rc=",rc);
            root->finish(id,R"({"error":"database"})");
        }
    }
    void response(std::string const &) override { }
    Records(Libc::Env &env) : heap(env.ram(),env.rm()),timer(env) {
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
