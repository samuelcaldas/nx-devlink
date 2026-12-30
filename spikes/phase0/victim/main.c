/* The test game. It writes numbered lines to the shared ring for a few seconds and then ends in the way named by
 * its first argument (enum victim_mode). */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <switch.h>

#include "agent_client.h"
#include "ring.h"
#include "spike.h"

#define LINE_COUNT 50
#define LINE_INTERVAL_NS 100000000ULL

static void write_lines(struct ring *ring, u32 mode)
{
    char line[64];
    for (int index = 0; index < LINE_COUNT && appletMainLoop(); index++) {
        int length = snprintf(line, sizeof line, "victim mode=%u line=%d of %d\n", mode, index + 1, LINE_COUNT);
        if (ring != NULL)
            ring_write(ring, line, (size_t)length);
        printf("%s", line);
        consoleUpdate(NULL);
        svcSleepThread(LINE_INTERVAL_NS);
    }
}

/* Never returns: falling back to envSetNextLoad would look like a relaunch that worked. */
static void __attribute__((noreturn)) relaunch_title(void)
{
    Result rc = appletRequestLaunchApplication(0, NULL);
    spike_log("RELAUNCH appletRequestLaunchApplication rc=%08x", rc);
    if (R_SUCCEEDED(rc))
        while (appletMainLoop())
            svcSleepThread(LINE_INTERVAL_NS);
    svcExitProcess();
    __builtin_unreachable();
}

static void finish(u32 mode)
{
    spike_log("END mode=%u", mode);
    if (mode == VICTIM_EXIT_PROCESS)
        svcExitProcess();
    if (mode == VICTIM_CRASH)
        *(volatile u32 *)0 = 0xDEAD;
    while (mode == VICTIM_HANG)
        svcSleepThread(1000000000ULL);
    if (mode == VICTIM_RELAUNCH)
        relaunch_title();
}

int main(int argc, char **argv)
{
    u32 mode = argc > 1 ? (u32)strtoul(argv[1], NULL, 10) : VICTIM_RETURN;
    consoleInit(NULL);
    spike_log_open("victim");
    spike_log("START mode=%u applet=%d next_load=%d", mode, appletGetAppletType(), envHasNextLoad());
    spike_log_process();
    Result rc = agent_connect();
    spike_log("AGENT connect rc=%08x", rc);
    write_lines(agent_map_ring(), mode);
    finish(mode);
    rc = envSetNextLoad(LAUNCHER_PATH, LAUNCHER_PATH);
    spike_log("NEXT launcher rc=%08x", rc);
    agent_disconnect();
    consoleExit(NULL);
    return 0;
}
