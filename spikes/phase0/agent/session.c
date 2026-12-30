/* Serves one PC over any transport: frame in, command, frame out. */
#include <stdio.h>
#include <string.h>

#include "agent.h"
#include "spike.h"

static bool read_token(char token[TOKEN_CAPACITY])
{
    FILE *file = fopen(TOKEN_PATH, "r");
    if (file == NULL)
        return false;
    size_t size = fread(token, 1, TOKEN_CAPACITY - 1, file);
    fclose(file);
    token[size] = '\0';
    token[strcspn(token, "\r\n")] = '\0';
    return strlen(token) >= 32;
}

static bool token_matches(const u8 *payload, u32 length)
{
    char token[TOKEN_CAPACITY];
    if (!read_token(token) || length != strlen(token))
        return false;
    u8 difference = 0;
    for (u32 index = 0; index < length; index++)
        difference |= (u8)(payload[index] ^ (u8)token[index]);
    return difference == 0;
}

static bool send_reply(const struct transport *transport, u32 sequence, struct reply reply)
{
    alignas(32) u8 raw[FRAME_HEADER_BYTES];
    struct frame_header header = {.type = reply.type, .sequence = sequence, .length = reply.length};
    frame_encode_header(raw, &header, reply.data);
    return transport->write_all(raw, sizeof raw) &&
           (reply.length == 0 || transport->write_all(reply.data, reply.length));
}

static bool read_request(const struct transport *transport, struct frame_header *header, u8 *request)
{
    alignas(32) u8 raw[FRAME_HEADER_BYTES];
    if (!transport->read_all(raw, sizeof raw) || !frame_decode_header(raw, header))
        return false;
    if (header->length > REQUEST_CAPACITY)
        return false;
    if (header->length > 0 && !transport->read_all(request, header->length))
        return false;
    return frame_check(raw, header, request);
}

static bool serve_request(const struct transport *transport, const struct frame_header *header, const u8 *request,
                          u8 *output)
{
    mutexLock(&commands_lock);
    struct reply reply = commands_run(header->type, request, header->length, output);
    mutexUnlock(&commands_lock);
    /* Sent without the lock: a PC that stops reading may block only its own transport. */
    return send_reply(transport, header->sequence, reply);
}

static bool open_session(const struct transport *transport, struct frame_header *header, u8 *request)
{
    static const char GREETING[] = "nx-devlink " SPIKE_VERSION;
    if (!read_request(transport, header, request) || header->type != MESSAGE_HELLO)
        return false;
    if (transport->needs_token && !token_matches(request, header->length)) {
        spike_log("SESSION %s token refused", transport->name);
        return false;
    }
    return send_reply(transport, header->sequence,
                      (struct reply){.type = MESSAGE_HELLO, .data = GREETING, .length = sizeof GREETING - 1});
}

void session_serve(const struct transport *transport, u8 *request, u8 *output)
{
    struct frame_header header;
    if (!open_session(transport, &header, request))
        return;
    spike_log("SESSION %s open", transport->name);
    while (read_request(transport, &header, request)) {
        /* A new HELLO over USB is a new PC program: the cable has no connection of its own. */
        if (header.type == MESSAGE_HELLO) {
            send_reply(transport, header.sequence, (struct reply){.type = MESSAGE_HELLO});
            continue;
        }
        if (!serve_request(transport, &header, request, output))
            break;
    }
    mutexLock(&commands_lock);
    virtual_pad_detach();
    mutexUnlock(&commands_lock);
    spike_log("SESSION %s closed", transport->name);
}
