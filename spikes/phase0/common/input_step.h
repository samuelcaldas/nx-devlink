/* One step of the virtual controller: hold buttons and sticks, release everything, wait. */
#ifndef NXDL_INPUT_STEP_H
#define NXDL_INPUT_STEP_H

#include <stdbool.h>
#include <stdint.h>

#define INPUT_STEP_BYTES 16u        /* u64 buttons, u32 hold ms, u32 wait ms */
#define INPUT_STEP_STICKS_BYTES 32u /* the same, then s32 left x, left y, right x, right y */
#define INPUT_STEP_MAX_MS 10000u
#define INPUT_STICK_MAX 0x7FFF

struct input_step {
    uint64_t buttons;
    uint32_t hold_ms, wait_ms;
    int32_t left_x, left_y, right_x, right_y;
};

/* Reads a little-endian step of either size. False when the size, a time or a stick value is not allowed. */
bool input_step_decode(const uint8_t *payload, uint32_t length, struct input_step *step);

#endif
