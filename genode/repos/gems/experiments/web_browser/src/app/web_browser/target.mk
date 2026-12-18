TARGET = web_browser
REQUIRES = x86_64
LIBS = base libc libm stdcxx nss3 expat
SRC_CC = main.cc pool.cc
POOL_DIR := $(realpath $(REP_DIR))/../blink/pool
INC_DIR += $(POOL_DIR)
vpath pool.cc $(POOL_DIR)
INC_DIR += $(REP_DIR)/gn

# Chromium and Headless share the GN target toolchain, including V8's ABI.
# libbrowser.a is thin and must be linked in its original output directory.
BROWSER_ARCHIVE := $(BROWSER_OUT)/obj/genode_browser/libbrowser.a
# Release the linker's input buffers as it scans Chromium's object files.
# The application archive is large enough to warrant section collection.
EXT_OBJECTS += -Wl,--no-whole-archive -Wl,-S -Wl,--no-keep-memory \
               -Wl,--gc-sections $(BROWSER_ARCHIVE)
$(TARGET): $(BROWSER_ARCHIVE)
