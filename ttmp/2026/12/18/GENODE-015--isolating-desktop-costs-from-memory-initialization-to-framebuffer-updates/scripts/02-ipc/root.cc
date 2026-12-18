/* Freestanding seL4 root task for the GENODE-015 PC guest. */
#include <stdint.h>
#include <sel4/sel4.h>
#include "ipc64.h"

using Word = seL4_Word;
static constexpr Word root = seL4_CapInitThreadCNode, self = seL4_CapInitThreadTCB;
static constexpr Word page_size = 1UL << seL4_PageBits;
static constexpr Word pairs = 1024, samples = 101;
static Word next_slot, slot_end, untyped;
extern "C" char program[], shared_start[], shared_end[], server_stack_end[];

static void text(char const *s) { while (*s) seL4_DebugPutChar(*s++); }
static void number(Word n) {
    if (n >= 10) number(n / 10);
    seL4_DebugPutChar('0' + n % 10);
}
[[noreturn]] static void stop() {
    seL4_TCB_Suspend(self);
    for (;;) seL4_Yield();
}
static void check(Word error, unsigned line) {
    if (!error) return;
    text("IPC15 ERROR line="); number(line); text(" error="); number(error); text("\n"); stop();
}
#define CHECK(expr) check((expr), __LINE__)

static Word slot() {
    CHECK(next_slot >= slot_end);
    return next_slot++;
}
static Word create(Word kind) {
    Word id = slot();
    CHECK(seL4_Untyped_Retype(untyped,kind,0,root,0,0,id,1));
    return id;
}

static inline __attribute__((always_inline)) Word ticks() {
    unsigned lo, hi;
    asm volatile("lfence; rdtsc; lfence" : "=a"(lo),"=d"(hi) :: "memory");
    return (Word(hi) << 32) | lo;
}

/* The server maps only this code page, a shared time record, and a private stack.
 * Both threads have the root CSpace for endpoint lookup. All messages are empty.
 * Account for message register clobbers around upstream's short inline stubs. */
#define IPC_BARRIER() asm volatile("" ::: "memory", "r8","r9","r10","r15","rdx","cc")
struct Record { volatile Word received, reply, completed, timed; };
static Record stamp __attribute__((section(".stamp")));
[[noreturn]] __attribute__((section(".server"))) static void server(Word ep) {
    Word tag = 0, n = 0;
    DO_REAL_RECV(ep, 0);
    IPC_BARRIER();
    for (;;) {
        if (stamp.timed) {
            stamp.received = ticks();
            stamp.completed = ++n;
            stamp.reply = ticks();
        } else {
            stamp.completed = ++n;
        }
        DO_REAL_REPLY_RECV(ep, tag, 0);
        IPC_BARRIER();
    }
}

static void start_server(seL4_BootInfo *bi, Word ep) {
    auto const attr = seL4_X86_Default_VMAttributes;
    auto const rights = seL4_CapRights_new(1,1,1,1);
    Word const space = create(seL4_X64_PML4Object);
    CHECK(seL4_X86_ASIDPool_Assign(seL4_CapInitThreadASIDPool,space));
    Word const va = Word(shared_start);
    CHECK(seL4_X86_PDPT_Map(create(seL4_X86_PDPTObject),space,va,attr));
    CHECK(seL4_X86_PageDirectory_Map(create(seL4_X86_PageDirectoryObject),space,va,attr));
    CHECK(seL4_X86_PageTable_Map(create(seL4_X86_PageTableObject),space,va,attr));
    for (Word addr = va; addr < Word(shared_end); addr += page_size) {
        Word const frame = bi->userImageFrames.start + (addr-Word(program))/page_size;
        CHECK(frame >= bi->userImageFrames.end);
        Word const copy = slot();
        CHECK(seL4_CNode_Copy(root,copy,64,root,frame,64,rights));
        CHECK(seL4_X86_Page_Map(copy,space,addr,rights,attr));
    }
    CHECK(seL4_X86_Page_Map(create(seL4_X86_4K),space,Word(server_stack_end)-page_size,rights,attr));
    Word const tcb = create(seL4_TCBObject);
    CHECK(seL4_TCB_Configure(tcb,0,root,0,space,0,0,0));
    CHECK(seL4_TCB_SetPriority(tcb,self,CONFIG_NUM_PRIORITIES-1));
    CHECK(seL4_TCB_SetAffinity(tcb,0));
    seL4_UserContext regs {};
    regs.rip = Word(server);
    regs.rsp = Word(server_stack_end) - sizeof(Word);
    regs.rdi = ep;
    CHECK(seL4_TCB_WriteRegisters(tcb,1,0,sizeof(regs)/sizeof(Word),&regs));
}
static inline __attribute__((always_inline)) void call(Word ep) {
    Word tag = 0;
    DO_REAL_CALL(ep,tag);
    IPC_BARRIER();
}
struct Sample { Word nop, enter, leave, complete, batch; };
static Sample observations[samples];
extern "C" [[noreturn]] void run(seL4_BootInfo *bi) {
    seL4_SetTLSBase(Word(&bi->ipcBuffer));
    text("IPC15 online cpus="); number(bi->numNodes); text(" cpu="); number(bi->nodeID); text("\n");
    CHECK(bi->numNodes!=2 || bi->nodeID!=0);
    next_slot = bi->empty.start; slot_end = bi->empty.end;
    for (Word i = 0; i < bi->untyped.end-bi->untyped.start; i++) {
        auto &desc = bi->untypedList[i];
        if (desc.isDevice || desc.sizeBits < seL4_LargePageBits) continue;
        untyped = bi->untyped.start+i;
        break;
    }
    CHECK(!untyped);
    Word const ep = create(seL4_EndpointObject);
    text("IPC15 endpoint="); number(ep); text("\n");
    // Genode core enables full utilization accounting after initializing its allocators.
#ifdef ACTIVATE_LOG
    CHECK(seL4_BenchmarkResetLog());
    text("IPC15 BenchmarkResetLog active\n");
#endif
    start_server(bi,ep);
    text("IPC15 server started\n");
    for (Word k=0; k<pairs; ++k) call(ep);
    CHECK(stamp.completed!=pairs);
    text("IPC15 MEASURE\n");
    for (Word i=0; i<samples; ++i) {
        Word tag = 0;
        auto &v = observations[i];
        Word a = ticks();
        DO_NOP_CALL(ep, tag);
        IPC_BARRIER();
        Word z = ticks();
        v.nop = z - a;
        stamp.timed = 1;
        a = ticks(); call(ep); z = ticks();
        stamp.timed = 0;
        v.enter = stamp.received - a;
        v.leave = z - stamp.reply;
        v.complete = z - a;
        CHECK(stamp.received < a || stamp.reply < stamp.received || z < stamp.reply);
        a = ticks();
        for (Word k=0; k<pairs; ++k) call(ep);
        v.batch = ticks() - a;
        CHECK(stamp.completed != pairs+(i+1)*(pairs+1));
    }
    text("IPC15 completed="); number(stamp.completed); text(" batch="); number(pairs); text("\n");
    for (auto &v : observations) {
        text("T15 "); number(v.nop); text(" "); number(v.enter); text(" "); number(v.leave);
        text(" "); number(v.complete); text(" "); number(v.batch); text("\n");
    }
    text("IPC15 DONE\n");
    stop();
}
asm(".section .entry,\"ax\"\n.global _start\n_start:\n"
    "mov $client_stack_end, %rsp\ncall run\nud2\n.previous");
