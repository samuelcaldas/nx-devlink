/* Wire side of files.c: unpacks the payloads of the file messages. */
#include <string.h>

#include "agent.h"
#include "file_policy.h"
#include "files.h"
#include "spike.h"

static struct reply reply_status(u16 type, enum file_status status, u8 *output)
{
    u32 value = status;
    memcpy(output, &value, sizeof value);
    return (struct reply){.type = status == FILE_OK ? type : MESSAGE_FILE_ERROR, .data = output, .length = sizeof value};
}

/* Copies a path that fills the rest of a payload. A NUL inside it would hide what follows from the policy. */
static bool take_path(char path[POLICY_PATH_CAPACITY], const u8 *payload, u32 length)
{
    if (length == 0 || length >= POLICY_PATH_CAPACITY || memchr(payload, '\0', length) != NULL)
        return false;
    memcpy(path, payload, length);
    path[length] = '\0';
    return true;
}

struct reply file_command_open(const u8 *payload, u32 length, u8 *output)
{
    char path[POLICY_PATH_CAPACITY];
    if (!take_path(path, payload, length))
        return reply_status(MESSAGE_FILE_OPEN, FILE_REFUSED, output);
    enum file_status status = files_upload_open(path);
    spike_log("UPLOAD open %s status=%u", path, status);
    return reply_status(MESSAGE_FILE_OPEN, status, output);
}

struct reply file_command_block(const u8 *payload, u32 length, u8 *output)
{
    u64 offset;
    if (length <= sizeof offset)
        return reply_status(MESSAGE_FILE_BLOCK, FILE_STATE, output);
    memcpy(&offset, payload, sizeof offset);
    return reply_status(MESSAGE_FILE_BLOCK,
                        files_upload_block(offset, payload + sizeof offset, length - (u32)sizeof offset), output);
}

struct reply file_command_commit(const u8 *payload, u32 length, u8 *output)
{
    u64 size;
    if (length != sizeof size + FILE_HASH_BYTES)
        return reply_status(MESSAGE_FILE_COMMIT, FILE_STATE, output);
    memcpy(&size, payload, sizeof size);
    enum file_status status = files_upload_commit(size, payload + sizeof size, output, REPLY_CAPACITY);
    spike_log("UPLOAD commit size=%llu status=%u", (unsigned long long)size, status);
    return reply_status(MESSAGE_FILE_COMMIT, status, output);
}

struct reply file_command_read(const u8 *payload, u32 length, u8 *output)
{
    char path[POLICY_PATH_CAPACITY];
    u64 offset;
    u32 size = 0;
    if (length <= sizeof offset || !take_path(path, payload + sizeof offset, length - (u32)sizeof offset))
        return reply_status(MESSAGE_FILE_READ, FILE_REFUSED, output);
    memcpy(&offset, payload, sizeof offset);
    enum file_status status = files_read(path, offset, output, FILE_READ_LIMIT, &size);
    if (status != FILE_OK)
        return reply_status(MESSAGE_FILE_READ, status, output);
    return (struct reply){.type = MESSAGE_FILE_READ, .data = output, .length = size};
}

struct reply file_command_list(const u8 *payload, u32 length, u8 *output)
{
    char path[POLICY_PATH_CAPACITY];
    u32 size = 0;
    if (!take_path(path, payload, length))
        return reply_status(MESSAGE_FILE_LIST, FILE_REFUSED, output);
    enum file_status status = files_list(path, (char *)output, REPLY_CAPACITY, &size);
    if (status != FILE_OK)
        return reply_status(MESSAGE_FILE_LIST, status, output);
    return (struct reply){.type = MESSAGE_FILE_LIST, .data = output, .length = size};
}
