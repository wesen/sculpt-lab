/* Linked only into the private PA owner experiment. */
#pragma once
#include <sys/mman.h>
extern "C" void *genode_data_pages(unsigned long hint, unsigned long length,
                                   int prot, int flags, int fd, int tag)
{
    Genode::log("REQUEST59 len=",length," hint=",hint," prot=",prot,
                " flags=",flags," fd=",fd," tag=",tag);
    return nullptr;
}
