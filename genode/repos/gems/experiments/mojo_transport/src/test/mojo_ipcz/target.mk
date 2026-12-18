TARGET = mojo_ipcz
REQUIRES = x86_64
LIBS = base libc libm stdcxx

# main.cc must see the same Chromium configuration as the ipcz driver.
PRIVATE := $(abspath $(BUILD_BASE_DIR)/../mojo/out)
SRC_O := mojo_entry.o
mojo_entry.o: $(PRIVATE)/obj/genode/main.o
	$(VERBOSE)ln -sf $< $@

EXT_OBJECTS += -Wl,--no-whole-archive $(PRIVATE)/libmojo.a -Wl,-Map,$(PRIVATE)/mojo_ipcz.map
$(TARGET): $(PRIVATE)/libmojo.a $(PRG_DIR)/target.mk
