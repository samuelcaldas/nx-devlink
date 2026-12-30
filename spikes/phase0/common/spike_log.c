#include "spike.h"

#include <stdarg.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>

#define LINE_CAPACITY 512

static Mutex log_lock;
static char log_path[128];

u64 spike_milliseconds(void)
{
    return armTicksToNs(armGetSystemTick()) / 1000000ULL;
}

void spike_log_open(const char *name)
{
    mkdir(SPIKE_FOLDER, 0777);
    mkdir(SPIKE_FOLDER "/logs", 0777);
    snprintf(log_path, sizeof log_path, SPIKE_FOLDER "/logs/%s.log", name);
}

void spike_log(const char *format, ...)
{
    char line[LINE_CAPACITY];
    va_list arguments;
    va_start(arguments, format);
    int prefix = snprintf(line, sizeof line, "%llu ", (unsigned long long)spike_milliseconds());
    vsnprintf(line + prefix, sizeof line - (size_t)prefix, format, arguments);
    va_end(arguments);
    svcOutputDebugString(line, strlen(line)); /* visible in an emulator */
    mutexLock(&log_lock);
    FILE *file = fopen(log_path, "a");
    if (file != NULL) {
        fprintf(file, "%s\n", line);
        fclose(file);
    }
    mutexUnlock(&log_lock);
}

void spike_log_process(void)
{
    u64 total = 0, used = 0, program = 0;
    u32 version = hosversionGet();
    svcGetInfo(&total, InfoType_TotalMemorySize, CUR_PROCESS_HANDLE, 0);
    svcGetInfo(&used, InfoType_UsedMemorySize, CUR_PROCESS_HANDLE, 0);
    svcGetInfo(&program, InfoType_ProgramId, CUR_PROCESS_HANDLE, 0);
    spike_log("PROCESS spike=%s hos=%u.%u.%u program=%016llx total=%llu used=%llu", SPIKE_VERSION,
              HOSVER_MAJOR(version), HOSVER_MINOR(version), HOSVER_MICRO(version), (unsigned long long)program,
              (unsigned long long)total, (unsigned long long)used);
}
