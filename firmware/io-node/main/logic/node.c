#include "node.h"

#include <string.h>

static void enter(node_t *n, power_t p, uint32_t now)
{
    n->power = p;
    n->power_since = now;
}

static void to_stock(node_t *n)
{
    n->ready = false;
    n->want_mux_pi = n->want_touch_pi = false;
    n->want_usb = USB_STOCK;
}

void node_init(node_t *n, bool ign, uint32_t now)
{
    memset(n, 0, sizeof *n);
    n->ign = ign;
    to_stock(n);
    enter(n, ign ? PWR_ON : PWR_OFF, now);
}

void node_ready(node_t *n, uint32_t now)
{
    n->ready = true;
    n->last_hb = now;
    if (n->want_usb == USB_STOCK)
        n->want_usb = USB_PI;        // every key-on starts in Pi mode (plan §9)
}

void node_heartbeat(node_t *n, uint32_t now)
{
    n->last_hb = now;
}

void node_link_lost(node_t *n)
{
    to_stock(n);
}

void node_set_mux(node_t *n, bool pi) { n->want_mux_pi = pi; }
void node_set_touch(node_t *n, bool pi) { n->want_touch_pi = pi; }
void node_set_usb(node_t *n, usb_mode_t m) { n->want_usb = m; }

void node_ignition(node_t *n, bool on, uint32_t now)
{
    if (on == n->ign)
        return;
    n->ign = on;
    if (on) {
        switch (n->power) {
        case PWR_OFF:          enter(n, PWR_ON, now); break;
        case PWR_RAP:          enter(n, PWR_ON, now); break;
        case PWR_KEY_OFF_WAIT: enter(n, PWR_ON, now); break;      // fuel stop: Pi still up
        case PWR_SHUTTING:     break;   // let it finish; restart after the halt (below)
        default: break;
        }
    } else if (n->power == PWR_ON) {
        enter(n, PWR_RAP, now);              // the radio stays on: so do we
    }
}

static void rap_over(node_t *n, uint32_t now)
{
    enter(n, PWR_KEY_OFF_WAIT, now);
    n->rap_end_pending = true;
}

void node_rap_end(node_t *n, uint32_t now)
{
    if (n->power == PWR_RAP)
        rap_over(n, now);
}

void node_tick(node_t *n, uint32_t now)
{
    // Watchdog: no heartbeat for a second means the Pi (or glue) is gone: back to stock.
    if (n->ready && now - n->last_hb > HB_TIMEOUT_MS)
        to_stock(n);

    n->out.send_shutdown = false;
    switch (n->power) {
    case PWR_OFF:
        break;
    case PWR_ON:
        n->shutdown_sent = false;
        break;
    case PWR_RAP:
        if (now - n->power_since >= RAP_MS)
            rap_over(n, now);
        break;
    case PWR_KEY_OFF_WAIT: {
        bool low = n->batt_mv && n->batt_mv < LOW_BATT_MV;
        if (now - n->power_since >= KEY_OFF_WAIT_MS || low) {
            enter(n, PWR_SHUTTING, now);
            n->out.send_shutdown = true;
            n->shutdown_sent = true;
        }
        break;
    }
    case PWR_SHUTTING:
        if (n->pi_halted || now - n->power_since >= HALT_TIMEOUT_MS) {
            to_stock(n);
            enter(n, n->ign ? PWR_RESTART_GAP : PWR_OFF, now);
        }
        break;
    case PWR_RESTART_GAP:
        if (now - n->power_since >= RESTART_GAP_MS)
            enter(n, PWR_ON, now);
        break;
    }

    // Live while the ignition is on or the radio is in RAP; stock once RAP ends, even while the
    // Pi stays up for the shutdown wait.
    bool live = n->ready && (n->ign || n->power == PWR_RAP);
    n->out.mux_pi = live && n->want_mux_pi;
    n->out.touch_pi = live && n->want_touch_pi;
    n->out.usb = live ? n->want_usb : USB_STOCK;
    n->out.bypass = live;
    n->out.buck_en = n->power == PWR_ON || n->power == PWR_RAP || n->power == PWR_KEY_OFF_WAIT ||
                     n->power == PWR_SHUTTING;

    // A Pi that halted on its own while powered (POWER_OFF_ON_HALT) needs its button to start
    // again; with ignition on and a halt seen, press it. Once per cooldown: if the halt line
    // stays high, pressing again and again would ask a Pi that did start to shut down.
    bool cooled = !n->pwr_button_pressed || now - n->pwr_button_at >= PWR_BUTTON_COOLDOWN_MS;
    if (n->power == PWR_ON && n->pi_halted && n->pwr_button_until == 0 && cooled) {
        n->pwr_button_until = now + PWR_BUTTON_MS;
        n->pwr_button_at = now;
        n->pwr_button_pressed = true;
    }
    if (n->pwr_button_until && (int32_t)(n->pwr_button_until - now) <= 0) {
        n->pwr_button_until = 0;
        n->pi_halted = false;            // assume it's starting; the halt line will say otherwise
    }
    n->out.pwr_button = n->pwr_button_until != 0;
    n->out.sleep_ok = n->power == PWR_OFF && !n->ign;
    n->out.send_rap_end = n->rap_end_pending;    // one-shot: the tick after it happened
    n->rap_end_pending = false;
}
