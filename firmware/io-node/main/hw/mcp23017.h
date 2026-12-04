// MCP23017 I²C expander: 16 outputs driving the interposer's optoMOS relays (radio side).
#pragma once

#include <stdbool.h>
#include <stdint.h>

bool mcp23017_init(int sda, int scl, uint8_t addr);
// Set all 16 outputs (bit 0 = GPA0 ... bit 15 = GPB7). Writes only when changed.
bool mcp23017_write(uint16_t bits);
