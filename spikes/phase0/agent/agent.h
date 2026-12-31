/* Internal interfaces of the spike agent (sysmodule). */
#ifndef NXDL_AGENT_H
#define NXDL_AGENT_H

#include <stdbool.h>
#include <switch.h>

#include "frame.h"
#include "input_step.h"

#define REQUEST_CAPACITY 0x10000u
#define REPLY_CAPACITY 0x80000u /* a screenshot */
#define TOKEN_CAPACITY 65u

/* A byte stream to the PC. Both functions return true only when all `size` bytes were moved. */
struct transport {
    const char *name;
    bool needs_token;
    bool (*read_all)(void *buffer, size_t size);
    bool (*write_all)(const void *buffer, size_t size);
};

enum message_type {
    MESSAGE_HELLO = 1,      /* in: token */
    MESSAGE_ECHO = 2,
    MESSAGE_STATUS = 3,     /* out: text */
    MESSAGE_RING = 4,       /* out: newest ring bytes */
    MESSAGE_RUN = 5,        /* in: u32 victim mode for the launcher to take */
    MESSAGE_TERMINATE = 6,  /* ends the running application */
    MESSAGE_LAUNCH_PM = 7,  /* in: u64 program id, u8 storage id */
    MESSAGE_INPUT = 8,      /* in: input_step.h */
    MESSAGE_INPUT_OFF = 9,
    MESSAGE_SCREENSHOT = 10, /* out: jpeg */
    MESSAGE_FILE_OPEN = 11,   /* in: path to write */
    MESSAGE_FILE_BLOCK = 12,  /* in: u64 offset, bytes */
    MESSAGE_FILE_COMMIT = 13, /* in: u64 size, SHA-256 */
    MESSAGE_FILE_READ = 14,   /* in: u64 offset, path; out: bytes, empty at the end */
    MESSAGE_FILE_LIST = 15,   /* in: folder; out: text */
    MESSAGE_FILE_ERROR = 0xFFFE, /* out: u32 file_status */
    MESSAGE_ERROR = 0xFFFF, /* out: u32 result */
};

struct reply {
    u16 type;
    const void *data;
    u32 length;
};

/* session.c: serves one connected PC until the stream ends. */
void session_serve(const struct transport *transport, u8 *request, u8 *output);
/* commands.c: runs one command; callers hold commands_lock. The reply points into `payload` or `output`
 * (REPLY_CAPACITY bytes), which belong to the caller, so it can be sent after the lock is released. */
extern Mutex commands_lock;
struct reply commands_run(u16 type, const u8 *payload, u32 length, u8 *output);
/* file_commands.c: same contract as commands_run */
struct reply file_command_open(const u8 *payload, u32 length, u8 *output);
struct reply file_command_block(const u8 *payload, u32 length, u8 *output);
struct reply file_command_commit(const u8 *payload, u32 length, u8 *output);
struct reply file_command_read(const u8 *payload, u32 length, u8 *output);
struct reply file_command_list(const u8 *payload, u32 length, u8 *output);
/* ipc_server.c */
Result ipc_server_start(void);
const struct ring *ipc_server_ring(void);
void ipc_server_queue_request(u32 mode);
/* virtual_pad.c */
Result virtual_pad_press(const struct input_step *step);
void virtual_pad_detach(void);
/* Takes the controller off for good before the process is ended. False when a running input step did not end in time. */
bool virtual_pad_retire(void);
/* transports */
Result tcp_transport_start(void);
Result usb_transport_start(void);
/* watch.c: logs each application start and end; never returns. */
void watch_applications(void) __attribute__((noreturn));

#endif
