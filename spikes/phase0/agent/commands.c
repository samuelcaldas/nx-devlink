/* The commands of the spike. One table maps message types to handlers. */
#include <stdio.h>
#include <string.h>

#include "agent.h"
#include "ring.h"
#include "spike.h"

#define SCREENSHOT_TIMEOUT_NS 1000000000LL
#define MAX_PRESS_MS 10000u
#define RESULT_BAD_INPUT MAKERESULT(Module_Libnx, LibnxError_BadInput)

Mutex commands_lock;

typedef struct reply (*command_handler)(const u8 *payload, u32 length, u8 *output);

static struct reply reply_result(u16 type, Result rc, u8 *output)
{
    memcpy(output, &rc, sizeof rc);
    return (struct reply){.type = R_SUCCEEDED(rc) ? type : MESSAGE_ERROR, .data = output, .length = sizeof rc};
}

static struct reply run_echo(const u8 *payload, u32 length, u8 *output)
{
    (void)output;
    return (struct reply){.type = MESSAGE_ECHO, .data = payload, .length = length};
}

static u64 system_memory(u64 info)
{
    u64 value = 0;
    svcGetSystemInfo(&value, info, INVALID_HANDLE, PhysicalMemorySystemInfo_System);
    return value;
}

static struct reply run_status(const u8 *payload, u32 length, u8 *output)
{
    (void)payload, (void)length;
    u64 used = 0, process = 0, program = 0;
    u32 version = hosversionGet();
    svcGetInfo(&used, InfoType_UsedMemorySize, CUR_PROCESS_HANDLE, 0);
    Result rc = pmdmntGetApplicationProcessId(&process);
    if (R_SUCCEEDED(rc))
        pmdmntGetProgramId(&program, process);
    int size = snprintf((char *)output, REPLY_CAPACITY,
                        "spike=%s\nhos=%u.%u.%u\nagent_used=%llu\nsystem_pool_total=%llu\nsystem_pool_used=%llu\n"
                        "application_pid=%llu\napplication_program=%016llx\nring_position=%llu\n",
                        SPIKE_VERSION, HOSVER_MAJOR(version), HOSVER_MINOR(version), HOSVER_MICRO(version),
                        (unsigned long long)used, (unsigned long long)system_memory(0),
                        (unsigned long long)system_memory(1), (unsigned long long)process,
                        (unsigned long long)program, (unsigned long long)ipc_server_ring()->position);
    return (struct reply){.type = MESSAGE_STATUS, .data = output, .length = (u32)size};
}

static struct reply run_ring(const u8 *payload, u32 length, u8 *output)
{
    (void)payload, (void)length;
    size_t size = ring_tail(ipc_server_ring(), RING_CAPACITY, output, REPLY_CAPACITY);
    return (struct reply){.type = MESSAGE_RING, .data = output, .length = (u32)size};
}

static struct reply run_victim(const u8 *payload, u32 length, u8 *output)
{
    u32 mode;
    if (length != sizeof mode)
        return reply_result(MESSAGE_RUN, RESULT_BAD_INPUT, output);
    memcpy(&mode, payload, sizeof mode);
    ipc_server_queue_request(mode);
    return reply_result(MESSAGE_RUN, 0, output);
}

static struct reply run_terminate(const u8 *payload, u32 length, u8 *output)
{
    (void)payload, (void)length;
    u64 process = 0;
    Result rc = pmdmntGetApplicationProcessId(&process);
    if (R_SUCCEEDED(rc))
        rc = pmshellTerminateProcess(process);
    spike_log("TERMINATE pid=%llu rc=%08x", (unsigned long long)process, rc);
    return reply_result(MESSAGE_TERMINATE, rc, output);
}

static struct reply run_launch_pm(const u8 *payload, u32 length, u8 *output)
{
    NcmProgramLocation location = {0};
    u64 process = 0;
    if (length != 9)
        return reply_result(MESSAGE_LAUNCH_PM, RESULT_BAD_INPUT, output);
    memcpy(&location.program_id, payload, 8);
    location.storageID = payload[8];
    Result rc = pmshellLaunchProgram(PmLaunchFlag_None, &location, &process);
    spike_log("LAUNCH_PM program=%016llx rc=%08x pid=%llu", (unsigned long long)location.program_id, rc,
              (unsigned long long)process);
    return reply_result(MESSAGE_LAUNCH_PM, rc, output);
}

static struct reply run_input(const u8 *payload, u32 length, u8 *output)
{
    u64 buttons;
    u32 times[2];
    if (length != sizeof buttons + sizeof times)
        return reply_result(MESSAGE_INPUT, RESULT_BAD_INPUT, output);
    memcpy(&buttons, payload, sizeof buttons);
    memcpy(times, payload + sizeof buttons, sizeof times);
    if (times[0] > MAX_PRESS_MS || times[1] > MAX_PRESS_MS)
        return reply_result(MESSAGE_INPUT, RESULT_BAD_INPUT, output);
    return reply_result(MESSAGE_INPUT, virtual_pad_press(buttons, times[0], times[1]), output);
}

static struct reply run_input_off(const u8 *payload, u32 length, u8 *output)
{
    (void)payload, (void)length;
    virtual_pad_detach();
    return reply_result(MESSAGE_INPUT_OFF, 0, output);
}

static struct reply run_screenshot(const u8 *payload, u32 length, u8 *output)
{
    (void)payload, (void)length;
    u64 size = 0;
    Result rc = capsscInitialize();
    if (R_SUCCEEDED(rc)) {
        rc = capsscCaptureJpegScreenShot(&size, output, REPLY_CAPACITY, ViLayerStack_Screenshot, SCREENSHOT_TIMEOUT_NS);
        capsscExit();
    }
    if (R_FAILED(rc))
        return reply_result(MESSAGE_SCREENSHOT, rc, output);
    return (struct reply){.type = MESSAGE_SCREENSHOT, .data = output, .length = (u32)size};
}

static const command_handler HANDLERS[] = {
    [MESSAGE_ECHO] = run_echo,           [MESSAGE_STATUS] = run_status,       [MESSAGE_RING] = run_ring,
    [MESSAGE_RUN] = run_victim,          [MESSAGE_TERMINATE] = run_terminate, [MESSAGE_LAUNCH_PM] = run_launch_pm,
    [MESSAGE_INPUT] = run_input,         [MESSAGE_INPUT_OFF] = run_input_off, [MESSAGE_SCREENSHOT] = run_screenshot,
    [MESSAGE_FILE_OPEN] = file_command_open,     [MESSAGE_FILE_BLOCK] = file_command_block,
    [MESSAGE_FILE_COMMIT] = file_command_commit, [MESSAGE_FILE_READ] = file_command_read,
    [MESSAGE_FILE_LIST] = file_command_list,
};

struct reply commands_run(u16 type, const u8 *payload, u32 length, u8 *output)
{
    if (type >= sizeof HANDLERS / sizeof HANDLERS[0] || HANDLERS[type] == NULL)
        return reply_result(MESSAGE_ERROR, RESULT_BAD_INPUT, output);
    return HANDLERS[type](payload, length, output);
}
