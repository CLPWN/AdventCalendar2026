CC       := /usr/bin/musl-gcc
CFLAGS   := -Os -s \
            -ffunction-sections -fdata-sections \
            -Wl,--gc-sections \
            -idirafter /usr/include \
            -fPIE -static-pie

STRIPFLAGS := --strip-all --remove-section=.comment

TARGET1  := executor
TARGET2  := loader
SRC1     := executor.c
SRC2     := loader.c
GEN1     := /tmp/frag
GEN2     := /tmp/loader

.PHONY: all src1 src2 clean

all: $(TARGET1) $(TARGET2)

$(TARGET1): $(SRC1)
	$(CC) $(CFLAGS) $< -o $@
	strip $(STRIPFLAGS) $@

$(TARGET2): $(SRC2)
	$(CC) $(CFLAGS) $< -o $@
	strip $(STRIPFLAGS) $@

src1: $(TARGET1)

src2: $(TARGET2)

clean:
	rm -f $(TARGET1) $(TARGET2) $(GEN1) $(GEN2)
