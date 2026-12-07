// Steering-wheel buttons (plan §8): decode each SWC pair's resistance, decide what the radio sees.
//
// - Every button passes straight through to the radio for as long as it's held, except:
// - Voice is held back. Released before VOICE_HOLD_MS: a short Voice tap goes to the radio
//   (SYNC voice recognition). Held past it: a "hold" event to the Pi (Siri / Assistant, or
//   pairing), nothing to the radio.
// - Seek- is held back SEEK_HOLDBACK_MS to see whether Voice joins it; alone, it then goes
//   to the radio as normal.
// - Seek- and Voice down within COMBO_WINDOW_MS of each other and held together COMBO_MS: a
//   "combo" event to the Pi (open/leave the Pi's screens); neither reaches the radio, and the
//   combo wins over the Voice hold.
// - The Pi can press a button synthetically (Media for source switching).
// - While not enabled (Pi not up), nothing is held back: the bypass relay wires the wheel
//   straight to the radio anyway, and this just mirrors it.
//
// Pure logic, no hardware: compiled into the firmware and the host tests.
#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    BTN_NONE = 0,
    BTN_VOL_UP, BTN_VOL_DOWN, BTN_SEEK_UP, BTN_SEEK_DOWN, BTN_MEDIA, BTN_MUTE,
    BTN_VOICE, BTN_PHONE, BTN_OK, BTN_UP, BTN_DOWN, BTN_LEFT, BTN_RIGHT,
    BTN_COUNT,
    BTN_FAULT = 0xff,          // a reading matching no button (open / short / wiring fault)
} button_t;

#define WHEEL_PAIRS 2

#define VOICE_HOLD_MS     1000
#define SEEK_HOLDBACK_MS   300
#define COMBO_WINDOW_MS    500
#define COMBO_MS          1000
#define TAP_MS             150
#define PRESS_GAP_MS        80   // between queued synthetic presses on one pair
#define PRESS_QUEUE          8
#define PRESS_MIN_MS        20   // synthetic press length limits (a Pi request is clamped)
#define PRESS_MAX_MS      2000
#define WHEEL_DEBOUNCE       3   // identical readings in a row before a change counts

typedef struct {
    button_t button;
    float ohms;                // nominal resistance seen across the pair with this button down
} ladder_step_t;

typedef struct {
    const ladder_step_t *steps; // including the idle reading, as BTN_NONE
    int count;
    float tolerance;            // fraction, e.g. 0.12
} ladder_t;

typedef enum { WHEEL_EV_DOWN, WHEEL_EV_UP, WHEEL_EV_HOLD, WHEEL_EV_COMBO } wheel_ev_t;

typedef struct {
    button_t button;
    wheel_ev_t ev;
} wheel_event_t;

#define WHEEL_EVENTS 16

typedef enum { HB_IDLE, HB_HELD_BACK, HB_PASSED, HB_FIRED } holdback_t;

typedef struct {
    // configuration
    const ladder_t *ladders;   // WHEEL_PAIRS entries
    int8_t pair_of[BTN_COUNT]; // which pair each button is on (-1: not present)
    bool enabled;

    // state
    button_t phys[WHEEL_PAIRS];        // currently held on each pair (debounced)
    button_t cand[WHEEL_PAIRS];        // reading that may become phys
    uint8_t cand_n[WHEEL_PAIRS];       // how many times in a row it was read
    holdback_t voice, seek;
    uint32_t voice_down_at, seek_down_at;
    bool combo, combo_fired;
    uint32_t combo_since;
    button_t synth[WHEEL_PAIRS];       // synthetic press on each pair, until synth_until
    uint32_t synth_until[WHEEL_PAIRS];
    uint32_t synth_free_at[WHEEL_PAIRS];   // end of the gap after the last synthetic press
    struct { button_t b; uint32_t ms; } queue[WHEEL_PAIRS][PRESS_QUEUE];  // waiting presses
    int queued[WHEEL_PAIRS];

    // output: what the radio is shown on each pair (BTN_NONE = idle)
    button_t present[WHEEL_PAIRS];

    wheel_event_t events[WHEEL_EVENTS];
    int n_events;
} wheel_t;

const char *button_name(button_t b);
button_t button_from_name(const char *name);

// Resistance -> button for one pair (BTN_NONE when idle, BTN_FAULT when nothing matches).
button_t ladder_decode(const ladder_t *ladder, float ohms);

void wheel_init(wheel_t *w, const ladder_t *ladders, const int8_t pair_of[BTN_COUNT]);
// Call every few ms with the decoded button on each pair. A change counts once it is read
// WHEEL_DEBOUNCE times in a row (a reading between two buttons, or contact bounce, is ignored).
void wheel_update(wheel_t *w, uint32_t now_ms, const button_t held[WHEEL_PAIRS]);
// A synthetic press from the Pi (length clamped to PRESS_MIN_MS..PRESS_MAX_MS, 0 = a tap).
// Queued behind other synthetic presses on the same pair (one button at a time per pair, with a
// gap); refused while a real button is held on that pair or the queue is full.
bool wheel_press(wheel_t *w, button_t b, uint32_t ms, uint32_t now_ms);
void wheel_enable(wheel_t *w, bool on);
// Take the events produced since the last call (returns how many were copied).
int wheel_take_events(wheel_t *w, wheel_event_t *out, int max);
