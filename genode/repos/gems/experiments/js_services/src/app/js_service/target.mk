TARGET = js_service
REQUIRES = x86_64
LIBS = base libc libm stdcxx
SRC_CC = main.cc
V8 := $(SERVICE_ROOT)/build/native-v8
MONOLITH := $(V8)/out/obj/v8/libv8_monolith.a
INC_DIR += $(V8)/chromium/third_party/icu/source/common
INC_DIR += $(V8)/chromium/v8/include $(SERVICE_ROOT)/repos/gems/experiments/services/include
CC_CXX_WARN_STRICT =
CC_OPT += -DNDEBUG -DV8_INTL_SUPPORT -DV8_LITE_MODE -DV8_JITLESS
EXT_OBJECTS += -Wl,--no-whole-archive $(MONOLITH)

$(TARGET): $(MONOLITH)

ifneq (,$(findstring -DFLEET_TRIM,$(CC_OPT_main)))
EXT_OBJECTS += -Wl,--export-dynamic-symbol=malloc_conf
endif
