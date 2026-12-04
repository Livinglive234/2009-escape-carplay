// MS-CAN (125 kbit/s) through the TWAI controller: receive, forward chosen IDs (or everything,
// rate-limited, while logging) to the Pi. Nothing is transmitted yet.
#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef void (*can_frame_cb)(uint32_t id, const uint8_t *data, uint8_t len, bool ext);

bool can_start(int tx, int rx, can_frame_cb cb);
