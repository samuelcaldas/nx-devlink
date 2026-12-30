/* File transfer: one upload at a time, checked by SHA-256 on the card before it replaces the old file. */
#ifndef NXDL_FILES_H
#define NXDL_FILES_H

#include <stddef.h>
#include <switch.h>

#define FILE_HASH_BYTES 32u
#define FILE_READ_LIMIT 0x40000u

enum file_status {
    FILE_OK = 0,
    FILE_REFUSED = 1,  /* the policy does not allow this path */
    FILE_IO = 2,       /* the card answered with an error */
    FILE_MISMATCH = 3, /* size or hash differ: the old file is untouched */
    FILE_STATE = 4,    /* no upload is open, or a block is out of order */
};

enum file_status files_upload_open(const char *path);
enum file_status files_upload_block(u64 offset, const void *data, u32 size);
/* Verifies the part file by reading it back, keeps the old file as <path>.nxdl-previous and puts the new one in place. */
enum file_status files_upload_commit(u64 size, const u8 hash[FILE_HASH_BYTES], void *buffer, u32 capacity);
void files_upload_abort(void);
/* `size` returns how many bytes were read; 0 is the end of the file. */
enum file_status files_read(const char *path, u64 offset, void *buffer, u32 capacity, u32 *size);
/* Lines "d|f <size> <name>". `size` returns the text length; a folder that does not fit ends with "truncated". */
enum file_status files_list(const char *path, char *buffer, u32 capacity, u32 *size);

#endif
