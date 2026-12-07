// Pins and car-specific values. PLACEHOLDERS until the teardown and measurements
// (build-checklist steps 5 and the touch/teardown steps): pin choices follow plan §4
// (non-strapping pins for stock-default selects; GPIO 19/20 are USB; 35-37 lost to octal PSRAM;
// 38/48 may be the RGB LED; 47/48 are 1.8V on WROOM-2; 43/44 are UART0, wired to the board's
// USB-to-serial chip, which drives 44).
#pragma once

#include "wheel.h"

// --- Pins ---
// Touch panel (ADC1-capable): driven in Pi mode, high-impedance reads in factory mode
#define PIN_TOUCH_XP      1
#define PIN_TOUCH_XM      2
#define PIN_TOUCH_YP      4
#define PIN_TOUCH_YM      5
// Wheel-side ladder inputs (ADC1), each with a precision pull-up to 3.3V
#define PIN_SWC1          6
#define PIN_SWC2          7
// 12V battery through a divider (ADC1)
#define PIN_BATT          8
// Pi's gpio-poweroff halt signal (input, high = halted)
#define PIN_PI_HALT       9
// Selects; every one is pulled to stock in hardware and gated by the alive line
#define PIN_VIDEO_SEL     10
#define PIN_TOUCH_SEL     11
#define PIN_USB_C_SEL0    12      // Mux C: console -> SYNC (0,0) | Pi hub (1,0) | Carlinkit (x,1)
#define PIN_USB_C_SEL1    13
#define PIN_USB_S_SEL     14      // Mux S: SYNC -> console (0) | Pi USB-C iPod (1)
#define PIN_VBUS_CONSOLE  15      // console VBUS from our 5V switch (Pi / phone modes)
#define PIN_VBUS_SYNC     16      // console VBUS from SYNC (stock); inverted sense in hardware
// MS-CAN transceiver (SN65HVD230)
#define PIN_CAN_TX        17
#define PIN_CAN_RX        18
// Ignition sense (optocoupler, low = ignition on); RTC-capable for deep-sleep wake
#define PIN_IGN           21
// Pi power
#define PIN_PI_PWR_BTN    39      // open-drain to the Pi's power button pad
#define PIN_BUCK_EN       40
// Interposer bypass relay (energized = wheel goes through the node)
#define PIN_BYPASS        41
// MCP23017 (optoMOS outputs, radio side of the interposer)
#define PIN_I2C_SDA       42
#define PIN_I2C_SCL       43
// Charge-pump "alive" line: toggled by the control loop only (plan §1). GPIO 3 is a strapping
// pin, but its level only matters with a JTAG eFuse burned, and a toggling line can't hold
// anything out of stock while the chip boots. (Not 44: the USB-to-serial chip drives it.)
#define PIN_ALIVE         3

#define IGN_ACTIVE_LOW    1
#define BATT_DIVIDER      (110.0f / 10.0f)  // 100k / 10k: 12V -> ~1.1V at the pin
#define LADDER_PULLUP_OHMS 1000.0f          // precision pull-up on each SWC input
#define LADDER_VREF_MV    3300.0f
#define MCP23017_ADDR     0x20

// --- Wheel ladders: MEASURE ON THE CAR (radio unplugged, across C240A 18/19 and 16/17) ---
// The nominal steps from the workshop manual are 51.1, 68.1, 90.9, 124, 174 and 604 Ω; which
// buttons sit on which pair, and in which order, isn't known yet. These are placeholders.
static const ladder_step_t LADDER_SWC1[] = {
    {BTN_NONE, 1e9f},               // idle: open (or the series total: measure)
    {BTN_SEEK_DOWN, 51.1f},
    {BTN_SEEK_UP, 119.2f},
    {BTN_VOL_DOWN, 210.1f},
    {BTN_VOL_UP, 334.1f},
    {BTN_MEDIA, 508.1f},
    {BTN_MUTE, 1112.1f},
};
static const ladder_step_t LADDER_SWC2[] = {
    {BTN_NONE, 1e9f},
    {BTN_VOICE, 51.1f},
    {BTN_PHONE, 119.2f},
    {BTN_OK, 210.1f},
    {BTN_UP, 334.1f},
    {BTN_DOWN, 508.1f},
    {BTN_LEFT, 1112.1f},
};
static const ladder_t LADDERS[WHEEL_PAIRS] = {
    {LADDER_SWC1, sizeof LADDER_SWC1 / sizeof LADDER_SWC1[0], 0.12f},
    {LADDER_SWC2, sizeof LADDER_SWC2 / sizeof LADDER_SWC2[0], 0.12f},
};

// MCP23017 bit (0-15) of the optoMOS that presents each button's resistance to the radio,
// -1 if none. The idle reading is presented by leaving every output of that pair off (open), or
// by IDLE_BIT if the idle reading turns out to be a resistance.
static const int8_t RADIO_BIT[BTN_COUNT] = {
    [BTN_NONE] = -1,
    [BTN_SEEK_DOWN] = 0, [BTN_SEEK_UP] = 1, [BTN_VOL_DOWN] = 2, [BTN_VOL_UP] = 3,
    [BTN_MEDIA] = 4, [BTN_MUTE] = 5,
    [BTN_VOICE] = 8, [BTN_PHONE] = 9, [BTN_OK] = 10, [BTN_UP] = 11, [BTN_DOWN] = 12,
    [BTN_LEFT] = 13, [BTN_RIGHT] = -1,
};
static const int8_t IDLE_BIT[WHEEL_PAIRS] = {-1, -1};

// --- Touch (Pi mode): raw ADC corners -> 0..4095, calibrate on the panel ---
#define TOUCH_X_MIN_MV   200
#define TOUCH_X_MAX_MV  3000
#define TOUCH_Y_MIN_MV   200
#define TOUCH_Y_MAX_MV  3000
#define TOUCH_PRESS_MV  2900   // pressure-check reading below this = touched
#define TOUCH_SWAP_XY      0
#define TOUCH_FLIP_X       0
#define TOUCH_FLIP_Y       0
