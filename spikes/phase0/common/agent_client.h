/* What an application needs to talk to the agent. Every call is safe when the agent is absent. */
#ifndef NXDL_AGENT_CLIENT_H
#define NXDL_AGENT_CLIENT_H

#include <switch.h>

struct ring;

bool agent_running(void);
Result agent_start(void);
/* Lets the agent take its virtual controller off, then ends it. Closes this side's connection. */
Result agent_stop(void);
Result agent_connect(void);
void agent_disconnect(void);
/* Maps the agent's log ring, or returns NULL. */
struct ring *agent_map_ring(void);
u32 agent_take_request(void);

#endif
