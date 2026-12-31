/* Which files on the SD card the PC may write and read. Pure code, tested natively.
 * Paths are absolute from the card's root ("/switch/mygame/mygame.nro"). FAT ignores case, so the comparison does too. */
#ifndef NXDL_FILE_POLICY_H
#define NXDL_FILE_POLICY_H

#include <stdbool.h>

#define POLICY_PATH_CAPACITY 256u
#define POLICY_PROJECT_LIMIT 16u
#define POLICY_NAME_CAPACITY 64u

/* One folder name below /switch per line. Bad names are left out; without a list no project folder is open.
 * The list is not writable through the agent, so the PC cannot give itself more. */
void file_policy_set_projects(const char *text);

/* The .nro files of the listed projects and the kit's own files. */
bool file_policy_may_write(const char *path);
/* Logs and settings of the listed projects, the kit's logs and Atmosphere's reports. Never saves, keys or the token. */
bool file_policy_may_read(const char *path);
bool file_policy_may_list(const char *path);

#endif
