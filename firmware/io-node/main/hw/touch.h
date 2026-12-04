// 4-wire resistive panel, Pi mode: the node drives the panel and reads X, Y and pressure.
// (Factory mode, reading the factory controller's drive passively, needs its drive phases
// captured first: not written yet.)
#pragma once

#include <stdbool.h>
#include <stdint.h>

void touch_init(void);
// Release all four lines (high impedance): call when the touch switch goes to factory.
void touch_release(void);
// One reading. Returns true if touched; x, y in 0..4095 (calibrated, see config.h).
bool touch_read(uint16_t *x, uint16_t *y);
