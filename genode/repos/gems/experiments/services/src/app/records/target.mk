TARGET = records
REQUIRES = x86_64
LIBS = base libc libm stdcxx
ifeq ($(STORE_SQL),yes)
SQLITE := $(SERVICE_ROOT)/build/native-v8/chromium/third_party/sqlite/src/amalgamation
INC_DIR += $(SQLITE)
SRC_C = sqlite3.c
vpath sqlite3.c $(SQLITE)
CC_OPT_sqlite3 += -DSQLITE_OMIT_WINDOWFUNC -DSQLITE_ENABLE_FTS5 -DSQLITE_THREADSAFE=0 -DSQLITE_OMIT_LOAD_EXTENSION -DSQLITE_TEMP_STORE=3 -w
SRC_CC = store.cc
else
SRC_CC = main.cc
endif
INC_DIR += $(SERVICE_ROOT)/repos/gems/experiments/services/include
