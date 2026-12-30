/* USB through libnx usbComms. Page-aligned buffers are posted whole; others go through a 4 KiB bounce buffer. */
#include "agent.h"
#include "spike.h"

#define THREAD_STACK_BYTES 0x4000
#define THREAD_PRIORITY 0x2D
#define THREAD_CORE 3
#define RETRY_NS 500000000ULL

static Thread thread;
static alignas(0x1000) u8 request[REQUEST_CAPACITY];
static alignas(0x1000) u8 output[REPLY_CAPACITY];

static bool usb_read_all(void *buffer, size_t size)
{
    return usbCommsRead(buffer, size) == size;
}

static bool usb_write_all(const void *buffer, size_t size)
{
    return usbCommsWrite(buffer, size) == size;
}

static const struct transport USB = {"usb", false, usb_read_all, usb_write_all};

static void serve(void *argument)
{
    (void)argument;
    for (;;) {
        session_serve(&USB, request, output);
        svcSleepThread(RETRY_NS);
    }
}

Result usb_transport_start(void)
{
    Result rc = usbCommsInitialize();
    spike_log("USB usbCommsInitialize rc=%08x", rc);
    if (R_SUCCEEDED(rc))
        rc = threadCreate(&thread, serve, NULL, NULL, THREAD_STACK_BYTES, THREAD_PRIORITY, THREAD_CORE);
    return R_FAILED(rc) ? rc : threadStart(&thread);
}
