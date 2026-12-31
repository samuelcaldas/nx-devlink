/* Minimal CMIF server for the "nxdl" service, written on libnx alone. */
#include <string.h>

#include "agent.h"
#include "ring.h"
#include "spike.h"

#define SESSION_LIMIT 4
#define HANDLE_LIMIT (SESSION_LIMIT + 1)
#define THREAD_STACK_BYTES 0x4000
#define THREAD_PRIORITY 0x2C
#define THREAD_CORE 3
#define REQUEST_LIFETIME_MS 3000u
#define RESULT_BUSY MAKERESULT(Module_Libnx, LibnxError_Timeout)
#define RESULT_UNKNOWN_COMMAND MAKERESULT(Module_Libnx, LibnxError_BadInput)

static SharedMemory shared;
static Thread thread;
static Handle handles[HANDLE_LIMIT]; /* [0] is the port */
static s32 handle_count;
static Mutex request_lock;
static u32 queued_mode;
static u64 queued_at;

const struct ring *ipc_server_ring(void)
{
    return shmemGetAddr(&shared);
}

void ipc_server_queue_request(u32 mode)
{
    mutexLock(&request_lock);
    queued_mode = mode;
    queued_at = spike_milliseconds();
    mutexUnlock(&request_lock);
}

/* An old request is dropped: sent while no launcher was open, it would surprise the next one. */
static u32 take_request(void)
{
    mutexLock(&request_lock);
    u32 mode = spike_milliseconds() - queued_at <= REQUEST_LIFETIME_MS ? queued_mode : (u32)VICTIM_NONE;
    queued_mode = VICTIM_NONE;
    mutexUnlock(&request_lock);
    return mode;
}

static void write_reply(Result result, const u32 *value, Handle copy_handle)
{
    void *base = armGetTls();
    u32 value_bytes = value != NULL ? (u32)sizeof *value : 0;
    HipcRequest hipc = hipcMakeRequestInline(base,
        .num_data_words = (16 + (u32)sizeof(CmifOutHeader) + value_bytes) / 4,
        .num_copy_handles = copy_handle != INVALID_HANDLE ? 1 : 0);
    CmifOutHeader *header = cmifGetAlignedDataStart(hipc.data_words, base);
    *header = (CmifOutHeader){.magic = CMIF_OUT_HEADER_MAGIC, .result = result};
    if (value != NULL)
        memcpy(header + 1, value, sizeof *value);
    if (copy_handle != INVALID_HANDLE)
        hipc.copy_handles[0] = copy_handle;
}

static void answer_request(u32 command)
{
    if (command == AGENT_COMMAND_GET_RING) {
        ring_reset(shmemGetAddr(&shared), RING_CAPACITY);
        write_reply(0, NULL, shared.handle);
        return;
    }
    if (command == AGENT_COMMAND_TAKE_REQUEST) {
        u32 mode = take_request();
        write_reply(0, &mode, INVALID_HANDLE);
        return;
    }
    if (command == AGENT_COMMAND_PREPARE_STOP) {
        bool ready = virtual_pad_retire();
        spike_log("STOP prepared=%d", ready);
        memset(armGetTls(), 0, 0x100); /* the calls above used the message buffer */
        write_reply(ready ? 0 : RESULT_BUSY, NULL, INVALID_HANDLE);
        return;
    }
    write_reply(RESULT_UNKNOWN_COMMAND, NULL, INVALID_HANDLE);
}

/* Returns false when the client asked to close the session. */
static bool answer_message(void)
{
    void *base = armGetTls();
    HipcParsedRequest request = hipcParseRequest(base);
    if (request.meta.type == CmifCommandType_Close)
        return false;
    bool is_request = request.meta.type == CmifCommandType_Request ||
                      request.meta.type == CmifCommandType_RequestWithContext;
    if (!is_request || request.meta.num_data_words * 4 < 16 + sizeof(CmifInHeader)) {
        write_reply(RESULT_UNKNOWN_COMMAND, NULL, INVALID_HANDLE);
        return true;
    }
    const CmifInHeader *header = cmifGetAlignedDataStart(request.data.data_words, base);
    answer_request(header->magic == CMIF_IN_HEADER_MAGIC ? header->command_id : UINT32_MAX);
    return true;
}

static void drop_session(s32 index)
{
    svcCloseHandle(handles[index]);
    handles[index] = handles[--handle_count];
}

static void accept_session(void)
{
    Handle session;
    if (R_FAILED(svcAcceptSession(&session, handles[0])))
        return;
    if (handle_count == HANDLE_LIMIT) {
        svcCloseHandle(session);
        return;
    }
    handles[handle_count++] = session;
}

static void serve_session(s32 index)
{
    s32 unused;
    if (!answer_message()) {
        drop_session(index);
        return;
    }
    /* Reply only; a timeout is the normal result because no handle is waited on. */
    Result rc = svcReplyAndReceive(&unused, handles, 0, handles[index], 0);
    if (R_FAILED(rc) && R_VALUE(rc) != KERNELRESULT(TimedOut))
        drop_session(index);
}

static void serve(void *argument)
{
    (void)argument;
    for (;;) {
        s32 index = -1;
        memset(armGetTls(), 0, 0x100);
        Result rc = svcReplyAndReceive(&index, handles, handle_count, INVALID_HANDLE, UINT64_MAX);
        if (R_VALUE(rc) == KERNELRESULT(ConnectionClosed) && index > 0) {
            drop_session(index);
            continue;
        }
        if (R_FAILED(rc)) {
            spike_log("IPC receive rc=%08x index=%d", rc, index);
            svcSleepThread(100000000ULL);
            continue;
        }
        if (index == 0) {
            accept_session();
            continue;
        }
        serve_session(index);
    }
}

Result ipc_server_start(void)
{
    Result rc = shmemCreate(&shared, RING_SHARED_BYTES, Perm_Rw, Perm_Rw);
    if (R_SUCCEEDED(rc))
        rc = shmemMap(&shared);
    if (R_FAILED(rc))
        return rc;
    ring_reset(shmemGetAddr(&shared), RING_CAPACITY);
    rc = smRegisterService(&handles[0], smEncodeName(AGENT_SERVICE), false, SESSION_LIMIT);
    if (R_FAILED(rc))
        return rc;
    handle_count = 1;
    rc = threadCreate(&thread, serve, NULL, NULL, THREAD_STACK_BYTES, THREAD_PRIORITY, THREAD_CORE);
    return R_FAILED(rc) ? rc : threadStart(&thread);
}
