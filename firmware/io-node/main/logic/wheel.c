#include "wheel.h"

#include <math.h>
#include <string.h>

static const char *const NAMES[BTN_COUNT] = {
    "none", "vol-up", "vol-down", "seek-up", "seek-down", "media", "mute",
    "voice", "phone", "ok", "up", "down", "left", "right",
};

const char *button_name(button_t b)
{
    return b < BTN_COUNT ? NAMES[b] : "fault";
}

button_t button_from_name(const char *name)
{
    for (int i = 1; i < BTN_COUNT; i++)
        if (strcmp(NAMES[i], name) == 0)
            return (button_t)i;
    return BTN_NONE;
}

button_t ladder_decode(const ladder_t *ladder, float ohms)
{
    button_t best = BTN_FAULT;
    float best_err = ladder->tolerance;
    for (int i = 0; i < ladder->count; i++) {
        float nominal = ladder->steps[i].ohms;
        float err = isinf(nominal) ? (isinf(ohms) || ohms > 20000.0f ? 0.0f : 1.0f)
                                   : fabsf(ohms - nominal) / nominal;
        if (err <= best_err) {
            best_err = err;
            best = ladder->steps[i].button;
        }
    }
    return best;
}

static void event(wheel_t *w, button_t b, wheel_ev_t ev)
{
    if (w->n_events < WHEEL_EVENTS)
        w->events[w->n_events++] = (wheel_event_t){b, ev};
}

static bool held_now(const wheel_t *w, button_t b)
{
    int p = w->pair_of[b];
    return p >= 0 && w->phys[p] == b;
}

// A held-back button released (a short Voice or Seek- press): shown to the radio now, or right
// after a synthetic press already in progress on that pair (never cutting it short).
static void tap(wheel_t *w, button_t b, uint32_t now)
{
    int p = w->pair_of[b];
    if (p < 0)
        return;
    bool busy = w->synth[p] != BTN_NONE && (int32_t)(w->synth_free_at[p] - now) > 0;
    if (!busy) {
        w->synth[p] = b;
        w->synth_until[p] = now + TAP_MS;
        w->synth_free_at[p] = now + TAP_MS + PRESS_GAP_MS;
        return;
    }
    // First in the queue; if the queue is full, the last waiting press gives way.
    int n = w->queued[p] < PRESS_QUEUE ? w->queued[p] : PRESS_QUEUE - 1;
    memmove(&w->queue[p][1], &w->queue[p][0], n * sizeof w->queue[p][0]);
    w->queue[p][0].b = b;
    w->queue[p][0].ms = TAP_MS;
    w->queued[p] = n + 1;
}

void wheel_init(wheel_t *w, const ladder_t *ladders, const int8_t pair_of[BTN_COUNT])
{
    memset(w, 0, sizeof *w);
    w->ladders = ladders;
    memcpy(w->pair_of, pair_of, sizeof w->pair_of);
}

void wheel_enable(wheel_t *w, bool on)
{
    w->enabled = on;
}

static void on_down(wheel_t *w, button_t b, uint32_t now)
{
    if (b == BTN_VOICE && w->enabled) {
        w->voice = HB_HELD_BACK;
        w->voice_down_at = now;
        event(w, b, WHEEL_EV_DOWN);         // the Pi's early switch looks at Voice / Phone downs
        if (w->seek == HB_HELD_BACK && now - w->seek_down_at <= COMBO_WINDOW_MS) {
            w->combo = true;
            w->combo_since = now;
        }
    } else if (b == BTN_SEEK_DOWN && w->enabled) {
        w->seek = HB_HELD_BACK;
        w->seek_down_at = now;
        if (w->voice == HB_HELD_BACK && now - w->voice_down_at <= COMBO_WINDOW_MS) {
            w->combo = true;
            w->combo_since = now;
        }
    } else {
        event(w, b, WHEEL_EV_DOWN);
    }
}

static void end_combo_if_done(wheel_t *w)
{
    if (w->combo && w->voice == HB_IDLE && w->seek == HB_IDLE) {
        w->combo = false;
        w->combo_fired = false;
    }
}

static void on_up(wheel_t *w, button_t b, uint32_t now)
{
    if (b == BTN_VOICE && w->voice != HB_IDLE) {
        if (w->voice == HB_HELD_BACK && !w->combo_fired)
            tap(w, BTN_VOICE, now);          // a short press: SYNC voice, slightly late
        w->voice = HB_IDLE;
        event(w, b, WHEEL_EV_UP);
        end_combo_if_done(w);
        if (w->combo && !w->combo_fired)
            w->combo = false;                // the other one carries on alone
    } else if (b == BTN_SEEK_DOWN && w->seek != HB_IDLE) {
        if (w->seek == HB_HELD_BACK && !w->combo_fired)
            tap(w, BTN_SEEK_DOWN, now);      // released inside the hold-back: still a seek
        if (w->seek == HB_PASSED)
            event(w, b, WHEEL_EV_UP);
        w->seek = HB_IDLE;
        end_combo_if_done(w);
        if (w->combo && !w->combo_fired)
            w->combo = false;
    } else {
        event(w, b, WHEEL_EV_UP);
    }
}

void wheel_update(wheel_t *w, uint32_t now, const button_t held[WHEEL_PAIRS])
{
    for (int p = 0; p < WHEEL_PAIRS; p++) {
        button_t was = w->phys[p], is = held[p] == BTN_FAULT ? BTN_NONE : held[p];
        if (is != w->cand[p]) {
            w->cand[p] = is;
            w->cand_n[p] = 1;
        } else if (w->cand_n[p] < WHEEL_DEBOUNCE) {
            w->cand_n[p]++;
        }
        if (was == is || w->cand_n[p] < WHEEL_DEBOUNCE)
            continue;
        w->phys[p] = is;
        if (was != BTN_NONE)
            on_up(w, was, now);
        if (is != BTN_NONE)
            on_down(w, is, now);
    }

    if (w->combo && !w->combo_fired && held_now(w, BTN_VOICE) && held_now(w, BTN_SEEK_DOWN)
            && now - w->combo_since >= COMBO_MS) {
        w->combo_fired = true;
        w->voice = w->seek = HB_FIRED;
        event(w, BTN_NONE, WHEEL_EV_COMBO);
    }
    if (w->seek == HB_HELD_BACK && !w->combo && now - w->seek_down_at >= SEEK_HOLDBACK_MS) {
        w->seek = HB_PASSED;                 // Voice didn't join: an ordinary seek
        event(w, BTN_SEEK_DOWN, WHEEL_EV_DOWN);
    }
    if (w->voice == HB_HELD_BACK && !w->combo && now - w->voice_down_at >= VOICE_HOLD_MS) {
        w->voice = HB_FIRED;
        event(w, BTN_VOICE, WHEEL_EV_HOLD);
    }

    // What the radio sees on each pair: the real button if it's passed through, else a
    // synthetic press, else idle.
    for (int p = 0; p < WHEEL_PAIRS; p++) {
        button_t b = w->phys[p];
        bool pass = b != BTN_NONE && w->enabled
                    ? !((b == BTN_VOICE && w->voice != HB_PASSED) ||
                        (b == BTN_SEEK_DOWN && w->seek != HB_PASSED))
                    : b != BTN_NONE;
        // Start the next queued synthetic press once the last one and its gap are over.
        if (w->queued[p] && b == BTN_NONE && (int32_t)(now - w->synth_free_at[p]) >= 0) {
            w->synth[p] = w->queue[p][0].b;
            w->synth_until[p] = now + w->queue[p][0].ms;
            w->synth_free_at[p] = w->synth_until[p] + PRESS_GAP_MS;
            memmove(&w->queue[p][0], &w->queue[p][1], (--w->queued[p]) * sizeof w->queue[p][0]);
        }
        if (pass) {
            w->present[p] = b;
        } else if (w->synth[p] != BTN_NONE && (int32_t)(w->synth_until[p] - now) > 0) {
            w->present[p] = w->synth[p];
        } else {
            w->synth[p] = BTN_NONE;
            w->present[p] = BTN_NONE;
        }
    }
}

bool wheel_press(wheel_t *w, button_t b, uint32_t ms, uint32_t now)
{
    if (b <= BTN_NONE || b >= BTN_COUNT)
        return false;
    int p = w->pair_of[b];
    if (p < 0 || w->phys[p] != BTN_NONE || w->queued[p] >= PRESS_QUEUE)
        return false;
    (void)now;
    if (ms == 0)
        ms = TAP_MS;
    else if (ms < PRESS_MIN_MS)
        ms = PRESS_MIN_MS;
    else if (ms > PRESS_MAX_MS)
        ms = PRESS_MAX_MS;
    w->queue[p][w->queued[p]].b = b;
    w->queue[p][w->queued[p]].ms = ms;
    w->queued[p]++;
    return true;
}

int wheel_take_events(wheel_t *w, wheel_event_t *out, int max)
{
    int n = w->n_events < max ? w->n_events : max;
    memcpy(out, w->events, n * sizeof *out);
    memmove(w->events, w->events + n, (w->n_events - n) * sizeof *out);
    w->n_events -= n;
    return n;
}
