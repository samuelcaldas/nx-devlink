#include "input_step.h"

#include <string.h>

_Static_assert(sizeof(struct input_step) == INPUT_STEP_STICKS_BYTES, "the struct is the wire layout");

static bool stick_allowed(int32_t value)
{
    return value >= -INPUT_STICK_MAX && value <= INPUT_STICK_MAX;
}

bool input_step_decode(const uint8_t *payload, uint32_t length, struct input_step *step)
{
    if (length != INPUT_STEP_BYTES && length != INPUT_STEP_STICKS_BYTES)
        return false;
    *step = (struct input_step){0};
    memcpy(step, payload, length);
    return step->hold_ms <= INPUT_STEP_MAX_MS && step->wait_ms <= INPUT_STEP_MAX_MS &&
           stick_allowed(step->left_x) && stick_allowed(step->left_y) &&
           stick_allowed(step->right_x) && stick_allowed(step->right_y);
}
