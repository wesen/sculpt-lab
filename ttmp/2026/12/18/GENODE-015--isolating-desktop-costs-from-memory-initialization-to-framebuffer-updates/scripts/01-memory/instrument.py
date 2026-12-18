"""Instrument a private seL4 copy only. Bound counters by GENODE-013 core markers."""
from pathlib import Path
import sys
src = Path(sys.argv[1]) / 'src'
path = src/'object/untyped.c'
text = path.read_text()
def replace(before, after):
    global text
    if text.count(before) != 1:
        raise ValueError(before)
    text = text.replace(before,after)

anchor = 'exception_t decodeUntypedInvocation('
replace(anchor, r'''
typedef struct {
    word_t calls, pages, devices, resets, empty, cleared;
    word_t total, create, reset_ticks, read_ticks;
} retype_lab_t;
static retype_lab_t retype_lab[CONFIG_MAX_NUM_NODES];
static bool_t measuring_retype;
static inline word_t lab_ticks(void)
{
    unsigned lo, hi;
    asm volatile("lfence; rdtsc; lfence" : "=a"(lo), "=d"(hi) : : "memory");
    return ((word_t)hi << 32) | lo;
}

/* The early core writes both span boundaries through DebugPutChar.
   This path and the instrumented syscalls hold the seL4 kernel lock. */
void retype_lab_char(word_t c);
void retype_lab_char(word_t c)
{
    static const char begin[] = "PERF span=retype phase=begin bits=12";
    static const char end[]   = "PERF span=retype phase=end bits=12";
    static word_t pos;
    static bool_t done, pending;
    if (done) return;
    const char *key = measuring_retype ? end : begin;
    if (!pending) {
        pos = (c == (word_t)key[pos]) ? pos + 1 : (c == 'P');
        if (key[pos] != 0) return;
        pending = true;
        pos = 0;
    }
    if (c != '\n') return;
    pending = false;
    if (!measuring_retype) {
        measuring_retype = true;
        return;
    }
    measuring_retype = false;
    done = true;
    for (word_t i=0; i<CONFIG_MAX_NUM_NODES; i++) {
        retype_lab_t *s = &retype_lab[i];
        if (s->calls) {
            printf("\nPERF kernel=retype cpu=%lu attempts=%lu pages=%lu devices=%lu resets=%lu empty=%lu cleared=%lu total=%lu create=%lu reset_ticks=%lu read_ticks=%lu\n",
                   i,s->calls,s->pages,s->devices,s->resets,s->empty,s->cleared,
                   s->total,s->create,s->reset_ticks,s->read_ticks);
        }
    }
}
''' + anchor)
replace('    word_t freeIndex;', '''    word_t freeIndex;
    word_t lab_start = measuring_retype ? lab_ticks() : 0;''')
replace('    return invokeUntyped_Retype(slot, reset,','    exception_t lab_result = invokeUntyped_Retype(slot, reset,')
replace('destCNode, nodeOffset, nodeWindow, deviceMemory);','''destCNode, nodeOffset, nodeWindow, deviceMemory);
    if (lab_start) {
        retype_lab_t *s = &retype_lab[getCurrentCPUIndex()];
        s->total += lab_ticks() - lab_start;
        s->calls++;
        if (lab_result == EXCEPTION_NONE) {
            s->pages += nodeWindow;
            if (deviceMemory) s->devices += nodeWindow;
        }
    }
    return lab_result;''')
replace('    if (offset == 0) {','''    if (measuring_retype) {
        retype_lab_t *s = &retype_lab[getCurrentCPUIndex()];
        s->resets++;
        if (!offset) s->empty++;
    }
    if (offset == 0) {''')
for argument in ['block_size','chunk']:
    call = next(line.strip() for line in text.splitlines()
                if 'clearMemory(' in line and line.endswith(', '+argument+');'))
    replace(call, 'if (measuring_retype) retype_lab[getCurrentCPUIndex()].cleared += BIT('+argument+');\n            '+call)
replace('        status = resetUntypedCap(srcSlot);','''        word_t t0 = measuring_retype ? lab_ticks() : 0;
        status = resetUntypedCap(srcSlot);
        if (t0) retype_lab[getCurrentCPUIndex()].reset_ticks += lab_ticks() - t0;''')
replace('    createNewObjects(newType,', '''    word_t t1 = measuring_retype ? lab_ticks() : 0;
    createNewObjects(newType,''')
replace('                     retypeBase, userSize, deviceMemory);','''                     retypeBase, userSize, deviceMemory);
    if (t1) {
        word_t t2 = lab_ticks();
        word_t t3 = lab_ticks();
        retype_lab_t *s = &retype_lab[getCurrentCPUIndex()];
        s->create += t2 - t1;
        s->read_ticks += t3 - t2;
    }''')
path.write_text(text)
path = src/'api/syscall.c'
text = path.read_text()
replace('exception_t handleUnknownSyscall(word_t w)', 'void retype_lab_char(word_t);\nexception_t handleUnknownSyscall(word_t w)')
anchor = '        kernel_putchar(getRegister(NODE_STATE(ksCurThread), capRegister));'
replace(anchor,anchor+'''
        retype_lab_char(getRegister(NODE_STATE(ksCurThread), capRegister));''')
path.write_text(text)
