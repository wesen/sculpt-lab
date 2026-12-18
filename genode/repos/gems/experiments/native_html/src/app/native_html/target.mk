TARGET = native_html
REQUIRES = x86_64
LIBS = base libc libm stdcxx
ROOT := $(NATIVE_ROOT)
LH := $(ROOT)/build/litehtml
GUMBO := $(LH)/src/gumbo
OBJ := $(ROOT)/build/native-objects
V8 := $(ROOT)/build/native-v8
MONOLITH := $(V8)/out/obj/v8/libv8_monolith.a
SRC_CC = main.cc $(notdir $(wildcard $(OBJ)/lh_*.cc))
SRC_C = $(notdir $(wildcard $(GUMBO)/*.c))
vpath %.cc $(OBJ)
vpath %.c $(GUMBO)
INC_DIR += $(LH)/include $(LH)/include/litehtml $(LH)/src $(GUMBO)/include $(GUMBO)/include/gumbo
INC_DIR += $(V8)/chromium/v8/include $(ROOT)/depot/genodelabs/src/vfs_ttf/2026-10-22/include
CC_CXX_WARN_STRICT =
CC_OPT += -DNDEBUG -DV8_INTL_SUPPORT -DV8_LITE_MODE -DV8_JITLESS
EXT_OBJECTS += -Wl,--no-whole-archive $(MONOLITH) -Wl,-Map,$(OBJ)/native.map

$(TARGET): $(MONOLITH)
