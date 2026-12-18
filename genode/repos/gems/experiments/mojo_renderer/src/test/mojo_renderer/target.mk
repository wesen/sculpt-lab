TARGET = mojo_renderer
REQUIRES = x86_64
LIBS = base libc libm stdcxx expat nss3

# The private boot script links the stripped image directly into the ROM set.
# Avoid materializing a second copy of Chromium in the debug directory.
override DEBUG_DIR :=
PRIVATE := $(abspath $(BUILD_BASE_DIR)/..)
SRC_O := entry.o
entry.o: $(PRIVATE)/obj/genode/main.o
	$(VERBOSE)ln -sf $< $@

EXT_OBJECTS += -Wl,--no-whole-archive -Wl,-s -Wl,--no-keep-memory \
               -Wl,--gc-sections -Wl,@$(PRIVATE)/renderer.rsp
$(TARGET): $(PRIVATE)/renderer.rsp $(PRG_DIR)/target.mk
