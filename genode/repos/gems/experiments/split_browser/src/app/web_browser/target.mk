TARGET = web_browser
REQUIRES = x86_64
LIBS = base libc libm stdcxx expat nss3

# Link one stripped program for the two Sculpt roles.
override DEBUG_DIR :=
PRIVATE := $(abspath $(BUILD_BASE_DIR)/..)
SRC_O := entry.o
entry.o: $(PRIVATE)/entry.o
	$(VERBOSE)ln -sf $< $@

EXT_OBJECTS += -Wl,--no-whole-archive -Wl,-s -Wl,--no-keep-memory \
               -Wl,--gc-sections -Wl,@$(PRIVATE)/browser.rsp
$(TARGET): $(PRIVATE)/browser.rsp $(PRG_DIR)/target.mk
