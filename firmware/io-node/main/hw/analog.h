// ADC1 one-shot reads in mV (calibrated), for the wheel ladders, the battery and the touch panel.
#pragma once

#include <stdint.h>

void analog_init(void);
// Averaged reading of an ADC1 GPIO (1-10), in mV. Returns -1 on error.
int analog_mv(int gpio, int samples);
