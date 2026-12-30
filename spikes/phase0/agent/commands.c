/* The commands of the spike. One table maps message types to handlers. */
#include <stdio.h>
#include <string.h>

#include "agent.h"
#include "ring.h"
#include "spike.h"

#define SCREENSHOT_CAPACITY 0x80000u
#define SCREENSHOT_TIMEOUT_NS 1000000000LL
#define MAX_PRESS_MS 10000u
#define RESULT_BAD_INPUT MAKERESULT(Module_Libnx, LibnxError_BadInput)

Mutex commands_lock;

static alignas(0x1000) u8 output[SCREENSHOT_CAPACITY];
static u32 last_result;

typedef struct reply (*command_handler)(const u8 *payload, u32 length);

static struct reply reply_result(u16 type, Result rc)
{
    last_result = rc;
    return (struct reply){.type = R_SUCCEEDED(rc) ? type : MESSAGE_ERROR, .data = &last_result, .length = 4};
}

static struct reply run_echo(const u8 *payload, u32 length)
{
    return (struct reply){.type = MESSAGE_ECHO, .data = payload, .length = length};
}

static u64 system_memory(u64 info)
{
    u64 value = 0;
    svcGetSystemInfo(&value, info, INVALID_HANDLE, PhysicalMemorySystemInfo_System);
    return value;
}

static struct reply run_status(const u8 *payload, u32 length)
{
    (void)payload, (void)length;
    u64 used = 0, process = 0, program = 0;
    u32 version = hosversionGet();
    svcGetInfo(&used, InfoType_UsedMemorySize, CUR_PROCESS_HANDLE, 0);
    Result rc = pmdmntGetApplicationProcessId(&process);
    if (R_SUCCEEDED(rc))
        pmdmntGetProgramId(&program, process);
    int size = snprintf((char *)output, sizeof output,
                        "spike=%s\nhos=%u.%u.%u\nagent_used=%llu\nsystem_pool_total=%llu\nsystem_pool_used=%llu\n"
                        "application_pid=%llu\napplication_program=%016llx\nring_position=%llu\n",
                        SPIKE_VERSION, HOSVER_MAJOR(version), HOSVER_MINOR(version), HOSVER_MICRO(version),
                        (unsigned long long)used, (unsigned long long)system_memory(0),
                        (unsigned long long)system_memory(1), (unsigned long long)process,
                        (unsigned long long)program, (unsigned long long)ipc_server_ring()->position);
    return (struct reply){.type = MESSAGE_STATUS, .data = output, .length = (u32)size};
}

static struct reply run_ring(const u8 *payload, u32 length)
{
    (void)payload, (void)length;
    size_t size = ring_tail(ipc_server_ring(), RING_CAPACITY, output, sizeof output);
    return (struct reply){.type = MESSAGE_RING, .data = output, .length = (u32)size};
}

static struct reply run_victim(const u8 *payload, u32 length)
{
    u32 mode;
    if (length != sizeof mode)
        return reply_result(MESSAGE_RUN, RESULT_BAD_INPUT);
    memcpy(&mode, payload, sizeof mode);
    ipc_server_queue_request(mode);
    return reply_result(MESSAGE_RUN, 0);
}

static struct reply run_terminate(const u8 *payload, u32 length)
{
    (void)payload, (void)length;
    u64 process = 0;
    Result rc = pmdmntGetApplicationProcessId(&process);
    if (R_SUCCEEDED(rc))
        rc = pmshellTerminateProcess(process);
    spike_log("TERMINATE pid=%llu rc=%08x", (unsigned long long)process, rc);
    return reply_result(MESSAGE_TERMINATE, rc);
}

static struct reply run_launch_pm(const u8 *payload, u32 length)
{
    NcmProgramLocation location = {0};
    u64 process = 0;
    if (length != 9)
        return reply_result(MESSAGE_LAUNCH_PM, RESULT_BAD_INPUT);
    memcpy(&location.program_id, payload, 8);
    location.storageID = payload[8];
    Result rc = pmshellLaunchProgram(PmLaunchFlag_None, &location, &process);
    spike_log("LAUNCH_PM program=%016llx rc=%08x pid=%llu", (unsigned long long)location.program_id, rc,
              (unsigned long long)process);
    return reply_result(MESSAGE_LAUNCH_PM, rc);
}

static struct reply run_input(const u8 *payload, u32 length)
{
    u64 buttons;
    u32 times[2];
    if (length != sizeof buttons + sizeof times)
        return reply_result(MESSAGE_INPUT, RESULT_BAD_INPUT);
    memcpy(&buttons, payload, sizeof buttons);
    memcpy(times, payload + sizeof buttons, sizeof times);
    if (times[0] > MAX_PRESS_MS || times[1] > MAX_PRESS_MS)
        return reply_result(MESSAGE_INPUT, RESULT_BAD_INPUT);
    return reply_result(MESSAGE_INPUT, virtual_pad_press(buttons, times[0], times[1]));
}

static struct reply run_input_off(const u8 *payload, u32 length)
{
    (void)payload, (void)length;
    virtual_pad_detach();
    return reply_result(MESSAGE_INPUT_OFF, 0);
}

static struct reply run_screenshot(const u8 *payload, u32 length)
{
    (void)payload, (void)length;
    u64 size = 0;
    Result rc = capsscInitialize();
    if (R_SUCCEEDED(rc)) {
        rc = capsscCaptureJpegScreenShot(&size, output, sizeof output, ViLayerStack_Screenshot, SCREENSHOT_TIMEOUT_NS);
        capsscExit();
    }
    if (R_FAILED(rc))
        return reply_result(MESSAGE_SCREENSHOT, rc);
    return (struct reply){.type = MESSAGE_SCREENSHOT, .data = output, .length = (u32)size};
}

static const command_handler HANDLERS[] = {
    [MESSAGE_ECHO] = run_echo,           [MESSAGE_STATUS] = run_status,       [MESSAGE_RING] = run_ring,
    [MESSAGE_RUN] = run_victim,          [MESSAGE_TERMINATE] = run_terminate, [MESSAGE_LAUNCH_PM] = run_launch_pm,
    [MESSAGE_INPUT] = run_input,         [MESSAGE_INPUT_OFF] = run_input_off, [MESSAGE_SCREENSHOT] = run_screenshot,
};

struct reply commands_run(u16 type, const u8 *payload, u32 length)
{
    if (type >= sizeof HANDLERS / sizeof HANDLERS[0] || HANDLERS[type] == NULL)
        return reply_result(MESSAGE_ERROR, RESULT_BAD_INPUT);
    return HANDLERS[type](payload, length);
}
