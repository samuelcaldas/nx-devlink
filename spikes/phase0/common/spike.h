/* Names shared by the agent, the launcher and the victim of the phase 0 spike. */
#ifndef NXDL_SPIKE_H
#define NXDL_SPIKE_H

#include <switch.h>

#define SPIKE_VERSION "phase0-5"
#define AGENT_PROGRAM_ID 0x00FF00004E58444CULL
#define SPIKE_FOLDER "sdmc:/switch/nx-devlink-spike"
#define LAUNCHER_PATH SPIKE_FOLDER "/launcher.nro"
#define VICTIM_PATH SPIKE_FOLDER "/victim.nro"
#define TOKEN_PATH SPIKE_FOLDER "/token.txt"
#define PROJECTS_PATH SPIKE_FOLDER "/projects.txt"
#define TRANSPORT_PATH SPIKE_FOLDER "/transport.txt"
#define AGENT_PATH "sdmc:/atmosphere/contents/00FF00004E58444C/exefs.nsp"
#define AGENT_PREVIOUS_PATH AGENT_PATH ".nxdl-previous"
#define AGENT_REFUSED_PATH AGENT_PATH ".nxdl-refused"
#define AGENT_SERVICE "nxdl"

enum agent_command {
    AGENT_COMMAND_GET_RING = 0,     /* out: copy handle of the shared memory */
    AGENT_COMMAND_TAKE_REQUEST = 1, /* out: u32 victim mode, VICTIM_NONE when nothing is queued */
    AGENT_COMMAND_PREPARE_STOP = 2, /* takes the virtual controller off; no input is accepted afterwards */
};

enum victim_mode {
    VICTIM_NONE = 0,
    VICTIM_RETURN = 1,       /* envSetNextLoad(launcher), then return from main */
    VICTIM_EXIT_PROCESS = 2, /* svcExitProcess, no way back by itself */
    VICTIM_RELAUNCH = 3,     /* appletRequestLaunchApplication(0): the system opens this title again */
    VICTIM_CRASH = 4,        /* write to address 0 */
    VICTIM_HANG = 5,         /* main thread never comes back */
    VICTIM_MODE_COUNT = 6,
};

/* Appends one line to SPIKE_FOLDER/logs/<name>.log and closes the file, so a crash loses nothing. */
void spike_log_open(const char *name);
void spike_log(const char *format, ...) __attribute__((format(printf, 1, 2)));
u64 spike_milliseconds(void);
/* Logs applet type, program id, memory and next-load support of this process (spike S1). */
void spike_log_process(void);

#endif
