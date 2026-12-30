/* A virtual Pro Controller through hiddbg HDLS (firmware 9.0.0 or newer). */
#include "agent.h"
#include "spike.h"

static alignas(0x1000) u8 work_buffer[0x1000];
static HiddbgHdlsSessionId session;
static HiddbgHdlsHandle handle;
static bool attached;

static Result attach(void)
{
    const HiddbgHdlsDeviceInfo info = {.deviceType = HidDeviceType_FullKey3,
                                       .npadInterfaceType = HidNpadInterfaceType_Bluetooth,
                                       .singleColorBody = 0xFF404040, .singleColorButtons = 0xFFFFFFFF,
                                       .colorLeftGrip = 0xFF404040, .colorRightGrip = 0xFF404040};
    Result rc = hiddbgInitialize();
    if (R_FAILED(rc))
        return rc;
    rc = hiddbgAttachHdlsWorkBuffer(&session, work_buffer, sizeof work_buffer);
    if (R_FAILED(rc)) {
        hiddbgExit();
        return rc;
    }
    rc = hiddbgAttachHdlsVirtualDevice(&handle, &info);
    if (R_FAILED(rc)) {
        hiddbgReleaseHdlsWorkBuffer(session);
        hiddbgExit();
        return rc;
    }
    attached = true;
    svcSleepThread(1000000000ULL); /* let the system see the new controller */
    return 0;
}

static Result set_buttons(u64 buttons)
{
    const HiddbgHdlsState state = {.battery_level = 4, .flags = BIT(0), .buttons = buttons};
    return hiddbgSetHdlsState(handle, &state);
}

Result virtual_pad_press(u64 buttons, u32 hold_ms, u32 wait_ms)
{
    Result rc = attached ? 0 : attach();
    if (R_SUCCEEDED(rc))
        rc = set_buttons(buttons);
    spike_log("INPUT buttons=%llx hold=%u wait=%u rc=%08x", (unsigned long long)buttons, hold_ms, wait_ms, rc);
    if (R_FAILED(rc))
        return rc;
    svcSleepThread(hold_ms * 1000000ULL);
    rc = set_buttons(0);
    svcSleepThread(wait_ms * 1000000ULL);
    return rc;
}

void virtual_pad_detach(void)
{
    if (!attached)
        return;
    set_buttons(0);
    hiddbgDetachHdlsVirtualDevice(handle);
    hiddbgReleaseHdlsWorkBuffer(session);
    hiddbgExit();
    attached = false;
}
