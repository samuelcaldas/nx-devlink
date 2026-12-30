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

static Result set_state(const struct input_step *step)
{
    const HiddbgHdlsState state = {.battery_level = 4, .flags = BIT(0), .buttons = step->buttons,
                                   .analog_stick_l = {.x = step->left_x, .y = step->left_y},
                                   .analog_stick_r = {.x = step->right_x, .y = step->right_y}};
    return hiddbgSetHdlsState(handle, &state);
}

static Result release_all(void)
{
    const struct input_step nothing = {0};
    return set_state(&nothing);
}

Result virtual_pad_press(const struct input_step *step)
{
    Result rc = attached ? 0 : attach();
    if (R_SUCCEEDED(rc))
        rc = set_state(step);
    spike_log("INPUT buttons=%llx left=%d,%d right=%d,%d hold=%u wait=%u rc=%08x", (unsigned long long)step->buttons,
              step->left_x, step->left_y, step->right_x, step->right_y, step->hold_ms, step->wait_ms, rc);
    if (R_FAILED(rc))
        return rc;
    svcSleepThread(step->hold_ms * 1000000ULL);
    rc = release_all();
    svcSleepThread(step->wait_ms * 1000000ULL);
    return rc;
}

void virtual_pad_detach(void)
{
    if (!attached)
        return;
    release_all();
    hiddbgDetachHdlsVirtualDevice(handle);
    hiddbgReleaseHdlsWorkBuffer(session);
    hiddbgExit();
    attached = false;
}
