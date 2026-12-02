CC      ?= gcc
CFLAGS  ?= -O2 -Wall -Wextra -std=c11 -D_GNU_SOURCE
BUILD   := build

all: $(BUILD)/libgm69client.a $(BUILD)/cli_example

$(BUILD)/gm69_client.o: src/gm69_client.c include/gm69_client.h | $(BUILD)
	$(CC) $(CFLAGS) -Iinclude -c $< -o $@

$(BUILD)/libgm69client.a: $(BUILD)/gm69_client.o
	$(AR) rcs $@ $^

$(BUILD)/cli_example: examples/cli_example.c $(BUILD)/libgm69client.a
	$(CC) $(CFLAGS) -Iinclude $< -L$(BUILD) -lgm69client -o $@

$(BUILD):
	mkdir -p $@

clean:
	rm -rf $(BUILD)

.PHONY: all clean
