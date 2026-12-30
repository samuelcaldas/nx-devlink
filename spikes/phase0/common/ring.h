/* Byte ring in shared memory. One writer (the game) and one reader (the agent). The agent owns the memory, so the
 * content stays readable after the game dies. Old bytes are overwritten; `position` counts all bytes ever written. */
#ifndef NXDL_RING_H
#define NXDL_RING_H

#include <stddef.h>
#include <stdint.h>

#define RING_MAGIC 0x52444C4Eu
#define RING_SHARED_BYTES 0x10000u

struct ring {
    uint32_t magic;
    uint32_t capacity;
    uint64_t position;
    uint8_t reserved[48];
    uint8_t bytes[];
};

#define RING_CAPACITY (RING_SHARED_BYTES - (uint32_t)sizeof(struct ring))

void ring_reset(struct ring *ring, uint32_t capacity);
int ring_valid(const struct ring *ring, uint32_t capacity);
void ring_write(struct ring *ring, const void *data, size_t size);
/* Copies the newest bytes (at most `size`) in order and returns how many were copied. */
size_t ring_tail(const struct ring *ring, uint32_t capacity, void *out, size_t size);

#endif
