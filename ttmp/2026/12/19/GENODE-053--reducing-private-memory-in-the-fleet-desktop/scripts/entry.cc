/* Isolate the library load and entry costs. This control never serves requests. */
#include <base/component.h>
#include <base/log.h>
#ifdef WITH_LIBC
#include <libc/component.h>
void Libc::Component::construct(Libc::Env &env)
#else
void Component::construct(Genode::Env &env)
#endif
{
    auto const pd = env.pd().stats();
    Genode::log("ENTRYCTRL bytes=", pd.ram.used.value, " caps=", pd.caps.used.value);
}
