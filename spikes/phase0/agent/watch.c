/* Polls the application process. It does not take pm's process event, which belongs to the system, and does not
 * attach as a debugger, which would disturb the crash report. */
#include <string.h>

#include "agent.h"
#include "ring.h"
#include "spike.h"

#define POLL_NS 250000000ULL
#define TAIL_BYTES 160

static u64 application_process(void)
{
    u64 process = 0;
    return R_SUCCEEDED(pmdmntGetApplicationProcessId(&process)) ? process : 0;
}

/* The proof of S3: the ring is read after the game's process is gone. */
static void log_ring_tail(void)
{
    char tail[TAIL_BYTES + 1];
    size_t size = ring_tail(ipc_server_ring(), RING_CAPACITY, tail, TAIL_BYTES);
    tail[size] = '\0';
    for (char *cursor = strchr(tail, '\n'); cursor != NULL; cursor = strchr(cursor, '\n'))
        *cursor = '|';
    spike_log("RING_AFTER_END position=%llu tail=%s", (unsigned long long)ipc_server_ring()->position, tail);
}

static void log_change(u64 previous, u64 current)
{
    u64 program = 0;
    if (previous != 0) {
        spike_log("APPLICATION end pid=%llu", (unsigned long long)previous);
        log_ring_tail();
    }
    if (current != 0) {
        pmdmntGetProgramId(&program, current);
        spike_log("APPLICATION start pid=%llu program=%016llx", (unsigned long long)current,
                  (unsigned long long)program);
    }
}

void watch_applications(void)
{
    u64 previous = 0;
    for (;;) {
        u64 current = application_process();
        if (current != previous)
            log_change(previous, current);
        previous = current;
        svcSleepThread(POLL_NS);
    }
}
