# Makefile for BPI POC
# Supports multiple Intel processor architectures

CC = gcc
CFLAGS_BASE = -g -O2 -Wall -Wextra
MARCH ?= tigerlake

# Architecture-specific flags
ifeq ($(MARCH),tigerlake)
    CFLAGS = $(CFLAGS_BASE) -march=tigerlake
else ifeq ($(MARCH),skylake)
    CFLAGS = $(CFLAGS_BASE) -march=skylake
else ifeq ($(MARCH),icelake)
    CFLAGS = $(CFLAGS_BASE) -march=icelake
else
    CFLAGS = $(CFLAGS_BASE) -march=generic
endif

TARGET = main
SOURCE = main.c
OBJ = main.o

.PHONY: all clean help

all: $(TARGET)

$(TARGET): $(OBJ)
	$(CC) $(CFLAGS) -o $@ $^

$(OBJ): $(SOURCE)
	$(CC) $(CFLAGS) -c -o $@ $^

clean:
	rm -f $(OBJ) $(TARGET) *.o

help:
	@echo "BPI POC Makefile"
	@echo "Usage: make [MARCH=arch]"
	@echo ""
	@echo "Supported architectures:"
	@echo "  - tigerlake (default)"
	@echo "  - skylake"
	@echo "  - icelake"
	@echo ""
	@echo "Examples:"
	@echo "  make MARCH=tigerlake"
	@echo "  make MARCH=skylake"
	@echo "  make clean"
