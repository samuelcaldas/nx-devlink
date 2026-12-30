/* Which files on the SD card the PC may write and read. Pure code, tested natively.
 * Paths are absolute from the card's root ("/switch/aoe2/aoe2_game.nro"). FAT ignores case, so the comparison does too. */
#ifndef NXDL_FILE_POLICY_H
#define NXDL_FILE_POLICY_H

#include <stdbool.h>

#define POLICY_PATH_CAPACITY 256u

/* The .nro files of the registered ports and the kit's own files. */
bool file_policy_may_write(const char *path);
/* Logs and settings of the registered ports, the kit's logs and Atmosphere's reports. Never saves, keys or the token. */
bool file_policy_may_read(const char *path);
bool file_policy_may_list(const char *path);

#endif
