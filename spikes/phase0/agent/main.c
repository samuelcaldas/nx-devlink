/* nx-devlink phase 0 spike agent. Not installed with boot2.flag: the launcher starts and stops it. */
#include <stdio.h>
#include <string.h>

#include "agent.h"
#include "file_policy.h"
#include "spike.h"

#define INNER_HEAP_BYTES 0x80000

u32 __nx_applet_type = AppletType_None;
u32 __nx_fs_num_sessions = 1;

void __libnx_initheap(void)
{
    static u8 inner_heap[INNER_HEAP_BYTES];
    extern void *fake_heap_start;
    extern void *fake_heap_end;
    fake_heap_start = inner_heap;
    fake_heap_end = inner_heap + sizeof inner_heap;
}

static void require(Result rc)
{
    if (R_FAILED(rc))
        diagAbortWithResult(rc);
}

static void read_firmware_version(void)
{
    SetSysFirmwareVersion version;
    require(setsysInitialize());
    require(setsysGetFirmwareVersion(&version));
    hosversionSet(MAKEHOSVERSION(version.major, version.minor, version.micro));
    setsysExit();
}

/* sm stays open: it owns the registered service name. */
void __appInit(void)
{
    require(smInitialize());
    read_firmware_version();
    require(fsInitialize());
    require(fsdevMountSdmc());
    require(pmdmntInitialize());
    require(pmshellInitialize());
}

void __appExit(void)
{
    pmshellExit();
    pmdmntExit();
    fsdevUnmountAll();
    fsExit();
    smExit();
}

static void read_transport(char *transport, size_t capacity)
{
    FILE *file = fopen(TRANSPORT_PATH, "r");
    size_t size = file != NULL ? fread(transport, 1, capacity - 1, file) : 0;
    transport[size] = '\0';
    if (file != NULL)
        fclose(file);
}

static void load_projects(void)
{
    static char text[POLICY_PROJECT_LIMIT * (POLICY_NAME_CAPACITY + 2) + 1];
    FILE *file = fopen(PROJECTS_PATH, "r");
    if (file == NULL) {
        spike_log("PROJECTS none: projects.txt is absent");
        return;
    }
    text[fread(text, 1, sizeof text - 1, file)] = '\0';
    fclose(file);
    file_policy_set_projects(text);
}

int main(void)
{
    char transport[8];
    spike_log_open("agent");
    load_projects();
    spike_log_process();
    read_transport(transport, sizeof transport);
    Result rc = ipc_server_start();
    spike_log("IPC start rc=%08x", rc);
    if (strcmp(transport, "tcp") == 0 || strcmp(transport, "both") == 0)
        spike_log("TCP start rc=%08x", tcp_transport_start());
    if (strcmp(transport, "usb") == 0 || strcmp(transport, "both") == 0)
        spike_log("USB start rc=%08x", usb_transport_start());
    spike_log_process();
    watch_applications();
}
