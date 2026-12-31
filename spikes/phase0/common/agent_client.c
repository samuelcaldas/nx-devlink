#include "agent_client.h"

#include "ring.h"
#include "spike.h"

static Service session;
static SharedMemory shared;

/* smGetService waits for ever when nobody registers the name, so look for the process first. */
bool agent_running(void)
{
    u64 process = 0;
    if (R_FAILED(pmdmntInitialize()))
        return false;
    Result rc = pmdmntGetProcessId(&process, AGENT_PROGRAM_ID);
    pmdmntExit();
    return R_SUCCEEDED(rc);
}

Result agent_start(void)
{
    const NcmProgramLocation location = {.program_id = AGENT_PROGRAM_ID, .storageID = NcmStorageId_None};
    u64 process = 0;
    Result rc = pmshellInitialize();
    if (R_FAILED(rc))
        return rc;
    rc = pmshellLaunchProgram(PmLaunchFlag_None, &location, &process);
    pmshellExit();
    return rc;
}

/* An agent before phase0-4 answers with an error, and an agent that is absent needs nothing. */
static void prepare_stop(void)
{
    Result rc = agent_connect();
    if (R_SUCCEEDED(rc))
        rc = serviceDispatch(&session, AGENT_COMMAND_PREPARE_STOP);
    spike_log("AGENT prepare stop rc=%08x", rc);
    agent_disconnect();
}

Result agent_stop(void)
{
    prepare_stop();
    Result rc = pmshellInitialize();
    if (R_FAILED(rc))
        return rc;
    rc = pmshellTerminateProgram(AGENT_PROGRAM_ID);
    pmshellExit();
    return rc;
}

Result agent_connect(void)
{
    if (serviceIsActive(&session))
        return 0;
    if (!agent_running())
        return MAKERESULT(Module_Libnx, LibnxError_NotFound);
    return smGetService(&session, AGENT_SERVICE);
}

void agent_disconnect(void)
{
    if (shared.map_addr != NULL)
        shmemClose(&shared);
    serviceClose(&session);
}

struct ring *agent_map_ring(void)
{
    Handle handle = INVALID_HANDLE;
    if (!serviceIsActive(&session))
        return NULL;
    Result rc = serviceDispatch(&session, AGENT_COMMAND_GET_RING,
                                .out_handle_attrs = {SfOutHandleAttr_HipcCopy}, .out_handles = &handle);
    spike_log("RING handle rc=%08x", rc);
    if (R_FAILED(rc))
        return NULL;
    shmemLoadRemote(&shared, handle, RING_SHARED_BYTES, Perm_Rw);
    rc = shmemMap(&shared);
    spike_log("RING map rc=%08x", rc);
    return R_SUCCEEDED(rc) ? shmemGetAddr(&shared) : NULL;
}

u32 agent_take_request(void)
{
    u32 mode = VICTIM_NONE;
    if (!serviceIsActive(&session))
        return VICTIM_NONE;
    if (R_FAILED(serviceDispatchOut(&session, AGENT_COMMAND_TAKE_REQUEST, mode))) {
        serviceClose(&session);
        return VICTIM_NONE;
    }
    return mode;
}
