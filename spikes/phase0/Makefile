# Builds the spike inside the devkitA64 image: `make -C spikes/phase0 BUILD=<dir>`.
# Normally run through scripts/spikes/build_phase0.py. BUILD must exist and hold agent.json (build_npdm.py).
BUILD ?= $(CURDIR)/build
OUTPUT := $(BUILD)/nxdl-spike
APP_TITLE := nx-devlink spike
APP_AUTHOR := nx-devlink
APP_VERSION := 0.0.1
include $(DEVKITPRO)/libnx/switch_rules
APP_ICON := $(CURDIR)/launcher/icon.jpg

ARCH := -march=armv8-a+crc+crypto -mtune=cortex-a57 -mtp=soft -fPIE
CFLAGS := -std=gnu11 -g -O2 -Wall -Wextra -Werror -ffunction-sections $(ARCH) -D__SWITCH__ -Icommon -Iagent \
          -I$(LIBNX)/include -ffile-prefix-map=$(CURDIR)=.
LDFLAGS := -specs=$(LIBNX)/switch.specs -g $(ARCH) -Wl,--gc-sections -L$(LIBNX)/lib

COMMON := common/ring.c common/spike_log.c
agent_SOURCES := $(wildcard agent/*.c) common/frame.c common/file_policy.c common/input_step.c $(COMMON)
launcher_SOURCES := launcher/main.c common/agent_client.c $(COMMON)
victim_SOURCES := victim/main.c common/agent_client.c $(COMMON)
HEADERS := $(wildcard common/*.h agent/*.h)

.PHONY: all
all: $(BUILD)/exefs.nsp $(BUILD)/launcher.nro $(BUILD)/victim.nro

$(BUILD)/agent.elf: $(agent_SOURCES) $(HEADERS)
	$(CC) $(CFLAGS) $(agent_SOURCES) $(LDFLAGS) -lnx -o $@

$(BUILD)/launcher.elf: $(launcher_SOURCES) $(HEADERS)
	$(CC) $(CFLAGS) $(launcher_SOURCES) $(LDFLAGS) -lnx -o $@

$(BUILD)/victim.elf: $(victim_SOURCES) $(HEADERS)
	$(CC) $(CFLAGS) $(victim_SOURCES) $(LDFLAGS) -lnx -o $@

$(BUILD)/launcher.nro $(BUILD)/victim.nro: $(BUILD)/%.nro: $(BUILD)/%.elf $(APP_ICON)
	nacptool --create "$(APP_TITLE) $*" "$(APP_AUTHOR)" "$(APP_VERSION)" $(BUILD)/$*.nacp
	elf2nro $< $@ --icon=$(APP_ICON) --nacp=$(BUILD)/$*.nacp

$(BUILD)/exefs.nsp: $(BUILD)/agent.elf $(BUILD)/agent.json
	mkdir -p $(BUILD)/exefs
	elf2nso $< $(BUILD)/exefs/main
	npdmtool $(BUILD)/agent.json $(BUILD)/exefs/main.npdm
	build_pfs0 $(BUILD)/exefs $@
