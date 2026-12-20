TARGET = blink_window
REQUIRES = x86_64
LIBS = base libc libm stdcxx expat nss3
SRC_CC = main.cc atlas.cc pool.cc
CC_OPT_pool += -DBLINK_WINDOW_POOL
CC_OPT_pool += $(filter -DFLEET_DATA -DFLEET_FINE_PA -DFLEET_RECLAIM -DFLEET_RECLAIM_TEST,$(CC_OPT_main))
POOL_DIR := $(BLINK_ROOT)/repos/gems/experiments/blink/pool
INC_DIR += $(POOL_DIR) $(BLINK_ROOT)/repos/gems/experiments/services/include
vpath pool.cc $(POOL_DIR)
BLINK := $(BLINK_ROOT)/build/blink
DOCUMENT := $(BLINK)/out/obj/third_party/blink/genode/libdocument.a
INC_DIR += $(PRG_DIR)/../../../renderer
CC_CXX_WARN_STRICT =
ifneq (,$(findstring -DFLEET_NATIVE,$(CC_OPT_main)))
EXT_OBJECTS += -Wl,--wrap=mmap,--wrap=munmap
CC_OPT_pool += -DFLEET_NATIVE
endif
EXT_OBJECTS += -Wl,--no-whole-archive $(DOCUMENT) -Wl,-Map,$(BLINK)/window.map

$(TARGET): $(DOCUMENT)

ifneq (,$(findstring -DFLEET_TRIM,$(CC_OPT_main)))
EXT_OBJECTS += -Wl,--export-dynamic-symbol=malloc_conf
endif
