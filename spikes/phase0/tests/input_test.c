/* Decodes one hex payload from the command line; prints the step, or "refused". */
#include <stdio.h>
#include <string.h>

#include "input_step.h"

int main(int count, char **arguments)
{
    uint8_t payload[64];
    uint32_t length = 0;
    const char *text = count > 1 ? arguments[1] : "";
    for (; length < sizeof payload && sscanf(text + 2 * length, "%2hhx", &payload[length]) == 1; length++)
        ;
    struct input_step step;
    if (!input_step_decode(payload, length, &step))
        return puts("refused") < 0;
    return printf("%llx %u %u %d %d %d %d\n", (unsigned long long)step.buttons, step.hold_ms, step.wait_ms,
                  step.left_x, step.left_y, step.right_x, step.right_y) < 0;
}
