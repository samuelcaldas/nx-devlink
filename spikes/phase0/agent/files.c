#include "files.h"

#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "file_policy.h"

#ifndef FILE_ROOT
#define FILE_ROOT "sdmc:"
#endif
#define HOST_CAPACITY (POLICY_PATH_CAPACITY + 256u)
#define LIST_LINE_CAPACITY 320u
#define TRUNCATED "truncated\n"

static struct {
    int file;
    u64 size;
    char target[HOST_CAPACITY], part[HOST_CAPACITY], previous[HOST_CAPACITY];
} upload = {.file = -1};

static void name_file(char out[HOST_CAPACITY], const char *path, const char *suffix)
{
    snprintf(out, HOST_CAPACITY, "%s%s%s", FILE_ROOT, path, suffix);
}

static bool file_exists(const char *path)
{
    struct stat status;
    return stat(path, &status) == 0;
}

/* Removes a file that may be absent. */
static bool clear_name(const char *path)
{
    return unlink(path) == 0 || errno == ENOENT;
}

void files_upload_abort(void)
{
    if (upload.file < 0)
        return;
    close(upload.file);
    upload.file = -1;
    unlink(upload.part);
}

enum file_status files_upload_open(const char *path)
{
    if (!file_policy_may_write(path))
        return FILE_REFUSED;
    files_upload_abort();
    name_file(upload.target, path, "");
    name_file(upload.part, path, ".nxdl-part");
    name_file(upload.previous, path, ".nxdl-previous");
    upload.size = 0;
    upload.file = open(upload.part, O_WRONLY | O_CREAT | O_TRUNC, 0644);
    return upload.file >= 0 ? FILE_OK : FILE_IO;
}

enum file_status files_upload_block(u64 offset, const void *data, u32 size)
{
    if (upload.file < 0 || offset != upload.size)
        return FILE_STATE;
    if (write(upload.file, data, size) != (ssize_t)size) {
        files_upload_abort();
        return FILE_IO;
    }
    upload.size += size;
    return FILE_OK;
}

static enum file_status hash_file(const char *path, u8 hash[FILE_HASH_BYTES], void *buffer, u32 capacity)
{
    Sha256Context context;
    ssize_t size;
    int file = open(path, O_RDONLY);
    if (file < 0)
        return FILE_IO;
    sha256ContextCreate(&context);
    while ((size = read(file, buffer, capacity)) > 0)
        sha256ContextUpdate(&context, buffer, (size_t)size);
    close(file);
    sha256ContextGetHash(&context, hash);
    return size == 0 ? FILE_OK : FILE_IO;
}

/* The fs service never renames over an existing file, so the old one steps aside first and returns on failure. */
static enum file_status put_in_place(void)
{
    bool replaces = file_exists(upload.target);
    if (replaces && (!clear_name(upload.previous) || rename(upload.target, upload.previous) != 0))
        return FILE_IO;
    if (rename(upload.part, upload.target) == 0)
        return FILE_OK;
    if (replaces)
        rename(upload.previous, upload.target);
    return FILE_IO;
}

enum file_status files_upload_commit(u64 size, const u8 hash[FILE_HASH_BYTES], void *buffer, u32 capacity)
{
    u8 found[FILE_HASH_BYTES];
    if (upload.file < 0)
        return FILE_STATE;
    bool closed = close(upload.file) == 0;
    upload.file = -1;
    enum file_status status = closed ? hash_file(upload.part, found, buffer, capacity) : FILE_IO;
    if (status == FILE_OK && (size != upload.size || memcmp(found, hash, sizeof found) != 0))
        status = FILE_MISMATCH;
    if (status == FILE_OK)
        status = put_in_place();
    if (status != FILE_OK)
        unlink(upload.part);
    return status;
}

enum file_status files_read(const char *path, u64 offset, void *buffer, u32 capacity, u32 *size)
{
    char host[HOST_CAPACITY];
    if (!file_policy_may_read(path))
        return FILE_REFUSED;
    name_file(host, path, "");
    int file = open(host, O_RDONLY);
    if (file < 0)
        return FILE_IO;
    ssize_t got = lseek(file, (off_t)offset, SEEK_SET) < 0 ? -1 : read(file, buffer, capacity);
    close(file);
    *size = got > 0 ? (u32)got : 0;
    return got >= 0 ? FILE_OK : FILE_IO;
}

static u32 describe_entry(const char *folder, const char *name, char line[LIST_LINE_CAPACITY])
{
    char host[HOST_CAPACITY + LIST_LINE_CAPACITY];
    struct stat status;
    snprintf(host, sizeof host, "%s/%s", folder, name);
    if (stat(host, &status) != 0)
        return 0;
    int size = snprintf(line, LIST_LINE_CAPACITY, "%c %llu %s\n", S_ISDIR(status.st_mode) ? 'd' : 'f',
                        (unsigned long long)status.st_size, name);
    return size < (int)LIST_LINE_CAPACITY ? (u32)size : 0;
}

enum file_status files_list(const char *path, char *buffer, u32 capacity, u32 *size)
{
    char host[HOST_CAPACITY], line[LIST_LINE_CAPACITY];
    const struct dirent *entry;
    if (!file_policy_may_list(path))
        return FILE_REFUSED;
    name_file(host, path, "");
    DIR *folder = opendir(host);
    if (folder == NULL)
        return FILE_IO;
    *size = 0;
    while ((entry = readdir(folder)) != NULL) {
        u32 length = entry->d_name[0] == '.' ? 0 : describe_entry(host, entry->d_name, line);
        if (*size + length + sizeof TRUNCATED > capacity) {
            memcpy(buffer + *size, TRUNCATED, sizeof TRUNCATED - 1);
            *size += sizeof TRUNCATED - 1;
            break;
        }
        memcpy(buffer + *size, line, length);
        *size += length;
    }
    closedir(folder);
    return FILE_OK;
}
