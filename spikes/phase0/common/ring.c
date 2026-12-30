#include "ring.h"

#include <string.h>

void ring_reset(struct ring *ring, uint32_t capacity)
{
    memset(ring, 0, sizeof *ring);
    ring->capacity = capacity;
    __atomic_store_n(&ring->magic, RING_MAGIC, __ATOMIC_RELEASE);
}

/* The reader passes its own capacity: the shared header can be corrupted by a crashing game. */
int ring_valid(const struct ring *ring, uint32_t capacity)
{
    return ring->magic == RING_MAGIC && ring->capacity == capacity;
}

void ring_write(struct ring *ring, const void *data, size_t size)
{
    const uint8_t *bytes = data;
    uint32_t capacity = ring->capacity;
    if (size > capacity) {
        bytes += size - capacity;
        size = capacity;
    }
    uint64_t position = ring->position;
    size_t start = (size_t)(position % capacity);
    size_t first = size < capacity - start ? size : capacity - start;
    memcpy(ring->bytes + start, bytes, first);
    memcpy(ring->bytes, bytes + first, size - first);
    __atomic_store_n(&ring->position, position + size, __ATOMIC_RELEASE);
}

size_t ring_tail(const struct ring *ring, uint32_t capacity, void *out, size_t size)
{
    if (!ring_valid(ring, capacity))
        return 0;
    uint64_t position = __atomic_load_n(&ring->position, __ATOMIC_ACQUIRE);
    uint64_t available = position < capacity ? position : capacity;
    size_t count = size < available ? size : (size_t)available;
    size_t start = (size_t)((position - count) % capacity);
    size_t first = count < capacity - start ? count : capacity - start;
    memcpy(out, ring->bytes + start, first);
    memcpy((uint8_t *)out + first, ring->bytes, count - first);
    return count;
}
