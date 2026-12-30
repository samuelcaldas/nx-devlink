/* A PC that stops reading on one transport must not stop the other one. The alarm turns a deadlock into a failure. */
#include <semaphore.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#include "agent.h"

Mutex commands_lock = PTHREAD_MUTEX_INITIALIZER;
static sem_t stalled, released;
static u8 stalled_input[256], healthy_input[256];
static size_t stalled_size, healthy_size, stalled_offset, healthy_offset;
static int stalled_writes, healthy_writes;

void spike_log(const char *format, ...) { (void)format; }
void virtual_pad_detach(void) {}

struct reply commands_run(u16 type, const u8 *payload, u32 length, u8 *output)
{
    (void)payload, (void)length;
    memcpy(output, "data", 4);
    return (struct reply){.type = type, .data = output, .length = 4};
}

static size_t add_request(u8 *input, size_t offset, u16 type)
{
    struct frame_header header = {.type = type};
    frame_encode_header(input + offset, &header, NULL);
    return offset + FRAME_HEADER_BYTES;
}

static bool take(const u8 *input, size_t total, size_t *offset, void *buffer, size_t size)
{
    if (*offset + size > total)
        return false;
    memcpy(buffer, input + *offset, size);
    *offset += size;
    return true;
}

static bool stalled_read(void *buffer, size_t size)
{
    return take(stalled_input, stalled_size, &stalled_offset, buffer, size);
}

static bool healthy_read(void *buffer, size_t size)
{
    return take(healthy_input, healthy_size, &healthy_offset, buffer, size);
}

/* Writes 1 and 2 are the greeting; the third is the reply to the command. */
static bool stalled_write(const void *buffer, size_t size)
{
    (void)buffer, (void)size;
    if (++stalled_writes != 3)
        return true;
    sem_post(&stalled);
    sem_wait(&released);
    return false;
}

static bool healthy_write(const void *buffer, size_t size)
{
    (void)buffer, (void)size;
    healthy_writes++;
    return true;
}

static void *serve_stalled(void *argument)
{
    static u8 request[REQUEST_CAPACITY], output[REPLY_CAPACITY];
    static const struct transport STALLED = {"stalled", false, stalled_read, stalled_write};
    session_serve(&STALLED, request, output);
    return argument;
}

int main(void)
{
    static u8 request[REQUEST_CAPACITY], output[REPLY_CAPACITY];
    static const struct transport HEALTHY = {"healthy", false, healthy_read, healthy_write};
    pthread_t thread;
    alarm(5);
    sem_init(&stalled, 0, 0);
    sem_init(&released, 0, 0);
    stalled_size = add_request(stalled_input, add_request(stalled_input, 0, MESSAGE_HELLO), MESSAGE_STATUS);
    healthy_size = add_request(healthy_input, add_request(healthy_input, 0, MESSAGE_HELLO), MESSAGE_STATUS);
    pthread_create(&thread, NULL, serve_stalled, NULL);
    sem_wait(&stalled);
    session_serve(&HEALTHY, request, output);
    sem_post(&released);
    pthread_join(thread, NULL);
    printf("session_test: %s\n", healthy_writes == 4 ? "ok" : "FAIL");
    return healthy_writes != 4;
}
