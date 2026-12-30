#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

#include "agent.h"
#include "spike.h"

#define TCP_PORT 28280
#define THREAD_STACK_BYTES 0x4000
#define THREAD_PRIORITY 0x2D
#define THREAD_CORE 3
#define STALL_SECONDS 30 /* a silent PC must not hold the only connection */
#define RETRY_NS 2000000000ULL

static Thread thread;
static u8 request[REQUEST_CAPACITY];
static alignas(0x1000) u8 output[REPLY_CAPACITY];
static int client = -1;

static bool tcp_read_all(void *buffer, size_t size)
{
    u8 *bytes = buffer;
    while (size > 0) {
        ssize_t count = recv(client, bytes, size, 0);
        if (count <= 0)
            return false;
        bytes += count;
        size -= (size_t)count;
    }
    return true;
}

static bool tcp_write_all(const void *buffer, size_t size)
{
    const u8 *bytes = buffer;
    while (size > 0) {
        ssize_t count = send(client, bytes, size, 0);
        if (count <= 0)
            return false;
        bytes += count;
        size -= (size_t)count;
    }
    return true;
}

static const struct transport TCP = {"tcp", true, tcp_read_all, tcp_write_all};

static int open_listener(void)
{
    const struct sockaddr_in address = {.sin_family = AF_INET, .sin_port = htons(TCP_PORT),
                                        .sin_addr.s_addr = htonl(INADDR_ANY)};
    int listener = socket(AF_INET, SOCK_STREAM, 0);
    int reuse = 1;
    if (listener < 0)
        return -1;
    setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &reuse, sizeof reuse);
    if (bind(listener, (const struct sockaddr *)&address, sizeof address) == 0 && listen(listener, 1) == 0)
        return listener;
    close(listener);
    return -1;
}

static bool limit_silence(int option, const char *name)
{
    const struct timeval limit = {.tv_sec = STALL_SECONDS};
    if (setsockopt(client, SOL_SOCKET, option, &limit, sizeof limit) == 0)
        return true;
    spike_log("TCP %s failed errno=%d, connection refused", name, errno);
    return false;
}

/* Without both limits a stalled PC could hold the only connection for ever, so such a connection is not served. */
static void serve_client(void)
{
    if (limit_silence(SO_RCVTIMEO, "SO_RCVTIMEO") && limit_silence(SO_SNDTIMEO, "SO_SNDTIMEO"))
        session_serve(&TCP, request, output);
    close(client);
}

/* Accepts until the listener breaks, which happens when the network changes or the console sleeps. */
static void accept_clients(int listener)
{
    while ((client = accept(listener, NULL, NULL)) >= 0)
        serve_client();
}

static void serve(void *argument)
{
    (void)argument;
    for (;;) {
        int listener = open_listener();
        spike_log("TCP listen port=%d fd=%d errno=%d", TCP_PORT, listener, listener < 0 ? errno : 0);
        if (listener >= 0) {
            accept_clients(listener);
            close(listener);
        }
        svcSleepThread(RETRY_NS);
    }
}

Result tcp_transport_start(void)
{
    const SocketInitConfig config = {.tcp_tx_buf_size = 0x4000, .tcp_rx_buf_size = 0x4000,
                                     .udp_tx_buf_size = 0x2400, .udp_rx_buf_size = 0xA500, .sb_efficiency = 2,
                                     .num_bsd_sessions = 2, .bsd_service_type = BsdServiceType_Auto};
    Result rc = socketInitialize(&config);
    spike_log("TCP socketInitialize rc=%08x", rc);
    if (R_SUCCEEDED(rc))
        rc = threadCreate(&thread, serve, NULL, NULL, THREAD_STACK_BYTES, THREAD_PRIORITY, THREAD_CORE);
    return R_FAILED(rc) ? rc : threadStart(&thread);
}
