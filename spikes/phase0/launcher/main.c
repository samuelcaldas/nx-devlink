/* Resident launcher: starts and stops the agent, waits for a request from it (or a button) and chains the victim. */
#include <stdio.h>
#include <switch.h>

#include "agent_client.h"
#include "spike.h"

#define POLL_FRAMES 30

static const char *const MODE_NAMES[VICTIM_MODE_COUNT] = {"-", "return", "exit-process", "relaunch", "crash", "hang"};
static u32 selected_mode = VICTIM_RETURN;

static void write_transport(const char *transport)
{
    FILE *file = fopen(TRANSPORT_PATH, "w");
    if (file == NULL)
        return;
    fputs(transport, file);
    fclose(file);
}

static void start_agent(const char *transport)
{
    if (agent_running()) {
        printf("Agent already runs. Stop it first (-).\n");
        return;
    }
    write_transport(transport);
    Result rc = agent_start();
    spike_log("AGENT start transport=%s rc=%08x", transport, rc);
    printf("Agent start (%s): %08x\n", transport, rc);
}

static void stop_agent(void)
{
    agent_disconnect();
    Result rc = agent_stop();
    spike_log("AGENT stop rc=%08x", rc);
    printf("Agent stop: %08x\n", rc);
}

static bool chain_victim(u32 mode)
{
    char arguments[128];
    if (mode == VICTIM_NONE || mode >= VICTIM_MODE_COUNT)
        return false;
    snprintf(arguments, sizeof arguments, "%s %u", VICTIM_PATH, mode);
    Result rc = envSetNextLoad(VICTIM_PATH, arguments);
    spike_log("CHAIN mode=%s rc=%08x", MODE_NAMES[mode], rc);
    return R_SUCCEEDED(rc);
}

static void select_mode(int step)
{
    int count = VICTIM_MODE_COUNT - 1;
    selected_mode = (u32)(((int)selected_mode - 1 + step + count) % count) + 1;
    printf("Victim mode: %s\n", MODE_NAMES[selected_mode]);
}

/* Returns true when the launcher must end. */
static bool handle_buttons(u64 down)
{
    if (down & HidNpadButton_A)
        start_agent("tcp");
    if (down & HidNpadButton_X)
        start_agent("usb");
    if (down & HidNpadButton_Y)
        start_agent("both");
    if (down & HidNpadButton_Minus)
        stop_agent();
    if (down & HidNpadButton_Up)
        select_mode(-1);
    if (down & HidNpadButton_Down)
        select_mode(1);
    if (down & HidNpadButton_ZR)
        return chain_victim(selected_mode);
    return (down & HidNpadButton_Plus) != 0;
}

static void print_help(void)
{
    printf("nx-devlink spike %s\n\n", SPIKE_VERSION);
    printf("A = agent by network   X = agent by USB   Y = both\n");
    printf("- = stop agent\nUp/Down = victim mode   ZR = run victim   + = leave\n\n");
}

int main(void)
{
    PadState pad;
    consoleInit(NULL);
    padConfigureInput(8, HidNpadStyleSet_NpadStandard);
    padInitializeAny(&pad);
    spike_log_open("launcher");
    spike_log("START applet=%d next_load=%d", appletGetAppletType(), envHasNextLoad());
    spike_log_process();
    print_help();
    for (u32 frame = 0; appletMainLoop(); frame++) {
        padUpdate(&pad);
        if (handle_buttons(padGetButtonsDown(&pad)))
            break;
        if (frame % POLL_FRAMES == 0 && R_SUCCEEDED(agent_connect()) && chain_victim(agent_take_request()))
            break;
        consoleUpdate(NULL);
    }
    agent_disconnect();
    consoleExit(NULL);
    return 0;
}
