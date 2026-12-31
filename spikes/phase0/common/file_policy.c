#include "file_policy.h"

#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>

#define COUNT(array) (sizeof(array) / sizeof((array)[0]))

#define FOLDER_CAPACITY (sizeof "/switch//" + POLICY_NAME_CAPACITY)

static char project_folders[POLICY_PROJECT_LIMIT][FOLDER_CAPACITY];
static size_t project_count;
#define KIT_NAME "nx-devlink-spike"
static const char *const REPORT_FOLDERS[] = {
    "/switch/nx-devlink-spike/logs/", "/atmosphere/crash_reports/", "/atmosphere/fatal_reports/",
    "/atmosphere/fatal_errors/", "/atmosphere/erpt_reports/",
};
static const char *const KIT_FILES[] = {
    "/atmosphere/contents/00FF00004E58444C/exefs.nsp",
    "/switch/nx-devlink-spike/launcher.nro",
    "/switch/nx-devlink-spike/victim.nro",
};
static const char *const PROJECT_TEXT[] = {".log", ".txt", ".ini", ".json", ".csv"};

/* Printable ASCII without the characters FAT or the fs service treat specially, and no part that is empty, starts
 * with "." or ends with "." or a space. */
static bool part_valid(const char *part, size_t length)
{
    if (length == 0 || part[0] == '.' || part[length - 1] == '.' || part[length - 1] == ' ')
        return false;
    for (size_t index = 0; index < length; index++) {
        if (part[index] < 0x20 || part[index] > 0x7E || strchr("\\:*?\"<>|", part[index]) != NULL)
            return false;
    }
    return true;
}

static bool path_valid(const char *path)
{
    if (path[0] != '/' || strlen(path) >= POLICY_PATH_CAPACITY)
        return false;
    for (const char *part = path + 1; ; ) {
        size_t length = strcspn(part, "/");
        if (!part_valid(part, length))
            return false;
        if (part[length] == '\0')
            return true;
        part += length + 1;
    }
}

static bool name_valid(const char *name, size_t length)
{
    return length <= POLICY_NAME_CAPACITY && part_valid(name, length) && memchr(name, '/', length) == NULL &&
           !(length == strlen(KIT_NAME) && strncasecmp(name, KIT_NAME, length) == 0);
}

void file_policy_set_projects(const char *text)
{
    project_count = 0;
    while (*text != '\0' && project_count < POLICY_PROJECT_LIMIT) {
        size_t length = strcspn(text, "\r\n");
        if (name_valid(text, length))
            snprintf(project_folders[project_count++], FOLDER_CAPACITY, "/switch/%.*s/", (int)length, text);
        text += length;
        text += strspn(text, "\r\n");
    }
}

static bool in_project(const char *path)
{
    for (size_t index = 0; index < project_count; index++) {
        if (strncasecmp(path, project_folders[index], strlen(project_folders[index])) == 0)
            return true;
    }
    return false;
}

static bool in_folder(const char *path, const char *const *folders, size_t count)
{
    for (size_t index = 0; index < count; index++) {
        if (strncasecmp(path, folders[index], strlen(folders[index])) == 0)
            return true;
    }
    return false;
}

static bool has_extension(const char *path, const char *extension)
{
    size_t length = strlen(path), tail = strlen(extension);
    return length > tail && strcasecmp(path + length - tail, extension) == 0;
}

static bool has_text_extension(const char *path)
{
    for (size_t index = 0; index < COUNT(PROJECT_TEXT); index++) {
        if (has_extension(path, PROJECT_TEXT[index]))
            return true;
    }
    return false;
}

static bool is_kit_file(const char *path)
{
    for (size_t index = 0; index < COUNT(KIT_FILES); index++) {
        if (strcasecmp(path, KIT_FILES[index]) == 0)
            return true;
    }
    return false;
}

bool file_policy_may_write(const char *path)
{
    if (!path_valid(path))
        return false;
    return is_kit_file(path) || (in_project(path) && has_extension(path, ".nro"));
}

bool file_policy_may_read(const char *path)
{
    if (!path_valid(path))
        return false;
    return in_folder(path, REPORT_FOLDERS, COUNT(REPORT_FOLDERS)) ||
           (in_project(path) && has_text_extension(path));
}

bool file_policy_may_list(const char *path)
{
    char folder[POLICY_PATH_CAPACITY + 1];
    if (!path_valid(path))
        return false;
    strcpy(folder, path);
    strcat(folder, "/");
    return in_project(folder) || in_folder(folder, REPORT_FOLDERS, COUNT(REPORT_FOLDERS));
}
