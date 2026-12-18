// The normal qt6_component entry calls libc exit(), which runs process-wide
// destructors. On the lab WebEngine build that path faults after a close.
// Keep the port's QPA and argument helpers and hand teardown to runtime init.
#include <libc/args.h>
#include <qt6_component/qpa_init.h>
#include <base/sleep.h>
#include <parent/parent.h>

extern char **environ;
int run_window(int, char **, Genode::Parent &);

void Libc::Component::construct(Libc::Env &env)
{
    Libc::with_libc([&] {
        qpa_init(env);
        int argc = 0;
        char **argv = nullptr;
        populate_args_and_env(env, argc, argv, environ);
        exit(run_window(argc, argv, env.parent()));
    });
}

[[noreturn]] void finish_counter(Genode::Parent &parent, int status)
{
    parent.exit(status);
    Genode::sleep_forever();
}
