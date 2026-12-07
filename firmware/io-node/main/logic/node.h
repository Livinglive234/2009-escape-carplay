// The I/O node's switches, watchdog and power sequence (plan §1, §4, §9, §13). Pure logic: the
// firmware feeds it inputs and the clock and drives the pins from `out`; the host tests drive
// it directly.
#pragma once

#include <stdbool.h>
#include <stdint.h>

#define HB_TIMEOUT_MS        1000      // heartbeat gap that sends everything back to stock
#define RAP_MS          (10*60*1000)  // backup end of retained accessory power (plan §14)
#define KEY_OFF_WAIT_MS   (180*1000)   // keep the Pi up this long after RAP ends (fuel stop)
#define HALT_TIMEOUT_MS     (60*1000)  // backup: cut the Pi this long after asking it to stop
#define RESTART_GAP_MS       2000      // power off this long before powering the Pi again
#define LOW_BATT_MV         11800      // below this during the wait: shut down now
#define PWR_BUTTON_MS         300
#define PWR_BUTTON_COOLDOWN_MS (20*1000)  // no second press this soon (a press asks a running Pi to stop)

typedef enum { USB_STOCK, USB_PI, USB_WIRED_PHONE } usb_mode_t;

typedef enum {
    PWR_OFF,           // Pi unpowered; the node may deep-sleep
    PWR_ON,            // ignition on, Pi powered
    PWR_RAP,           // ignition off, the ACM still on (retained accessory power): still live
    PWR_KEY_OFF_WAIT,  // RAP over: stock, Pi still up for a while
    PWR_SHUTTING,      // Pi asked to shut down, waiting for its halt signal
    PWR_RESTART_GAP,   // cut, about to power again (ignition came back during shutdown)
} power_t;

typedef struct {
    // inputs
    bool ign;
    uint32_t batt_mv;          // 0 = unknown
    bool pi_halted;            // gpio-poweroff signal from the Pi

    // Pi link
    bool ready;                // Pi said ready and the heartbeat is fresh
    uint32_t last_hb;
    bool phone;                // a phone is connected (which way a Voice hold goes)

    // what the Pi asked for (applied only while ready)
    bool want_mux_pi, want_touch_pi;
    usb_mode_t want_usb;

    power_t power;
    uint32_t power_since;
    bool shutdown_sent;        // "shutdown" went to the Pi this cycle
    bool rap_end_pending;      // RAP ended since the last tick

    // outputs
    struct {
        bool mux_pi, touch_pi, bypass;     // bypass: interposer relay energized (wheel via node)
        usb_mode_t usb;
        bool buck_en;                      // the Pi's 5V converter
        bool pwr_button;                   // pulse the Pi's power button
        bool send_shutdown;                // tell the Pi to shut down (one-shot)
        bool send_rap_end;                 // tell the Pi RAP ended (one-shot)
        bool sleep_ok;                     // nothing to do: the node may deep-sleep
    } out;
    uint32_t pwr_button_until;
    uint32_t pwr_button_at;     // when the last press started
    bool pwr_button_pressed;    // pwr_button_at is valid
} node_t;

void node_init(node_t *n, bool ign, uint32_t now);
// Messages from the Pi
void node_ready(node_t *n, uint32_t now);
void node_heartbeat(node_t *n, uint32_t now);
void node_link_lost(node_t *n);
void node_set_mux(node_t *n, bool pi);
void node_set_touch(node_t *n, bool pi);
void node_set_usb(node_t *n, usb_mode_t m);
// Inputs
void node_ignition(node_t *n, bool on, uint32_t now);
// RAP ended (the Pi saw a front door open, or the ACM's RAP state on MS-CAN)
void node_rap_end(node_t *n, uint32_t now);
// Run every ~10 ms; recomputes `out`.
void node_tick(node_t *n, uint32_t now);
