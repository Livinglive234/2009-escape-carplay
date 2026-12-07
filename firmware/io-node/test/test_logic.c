// Host tests for the I/O node's pure logic: cc -std=c11 ... (see test/Makefile).
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "../main/logic/jsonl.h"
#include "../main/logic/node.h"
#include "../main/logic/wheel.h"

static int failures, checks;
#define CHECK(c) do { checks++; if (!(c)) { failures++; \
    printf("FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); } } while (0)

// --- jsonl ---
static void test_jsonl(void)
{
    const char *l = "{\"t\":\"wheel\",\"button\":\"media\",\"ms\":150,\"x\":\"a\\\"b\",\"on\":true}";
    char s[16];
    long v;
    bool b;
    CHECK(jsonl_is(l, "wheel"));
    CHECK(!jsonl_is(l, "whee"));
    CHECK(jsonl_str(l, "button", s, sizeof s) && strcmp(s, "media") == 0);
    CHECK(jsonl_int(l, "ms", &v) && v == 150);
    CHECK(jsonl_str(l, "x", s, sizeof s) && strcmp(s, "a\"b") == 0);
    CHECK(jsonl_bool(l, "on", &b) && b);
    CHECK(!jsonl_int(l, "missing", &v));
    // a key name inside a string value is not a key
    CHECK(!jsonl_int("{\"t\":\"ms\"}", "ms", &v));
}

// --- wheel ---
static const ladder_step_t L1[] = {
    {BTN_NONE, INFINITY}, {BTN_SEEK_DOWN, 51.1f}, {BTN_SEEK_UP, 119.2f},
    {BTN_VOL_DOWN, 210.1f}, {BTN_VOL_UP, 334.1f}, {BTN_MEDIA, 508.1f},
};
static const ladder_step_t L2[] = {
    {BTN_NONE, INFINITY}, {BTN_VOICE, 51.1f}, {BTN_PHONE, 119.2f}, {BTN_OK, 210.1f},
};
static const ladder_t LADDERS[WHEEL_PAIRS] = {{L1, 6, 0.12f}, {L2, 4, 0.12f}};
static int8_t PAIR_OF[BTN_COUNT];

static wheel_t W;
static uint32_t T;
static button_t H[2];

static void setup_wheel(bool enabled)
{
    memset(PAIR_OF, -1, sizeof PAIR_OF);
    PAIR_OF[BTN_SEEK_DOWN] = PAIR_OF[BTN_SEEK_UP] = PAIR_OF[BTN_VOL_DOWN] = 0;
    PAIR_OF[BTN_VOL_UP] = PAIR_OF[BTN_MEDIA] = 0;
    PAIR_OF[BTN_VOICE] = PAIR_OF[BTN_PHONE] = PAIR_OF[BTN_OK] = 1;
    wheel_init(&W, LADDERS, PAIR_OF);
    wheel_enable(&W, enabled);
    T = 1000;
    H[0] = H[1] = BTN_NONE;
}

static void run(uint32_t ms) // advance time in 5 ms steps
{
    for (uint32_t i = 0; i < ms; i += 5) {
        wheel_update(&W, T, H);
        T += 5;
    }
}

static int events(wheel_event_t *e)
{
    return wheel_take_events(&W, e, WHEEL_EVENTS);
}

static void test_decode(void)
{
    CHECK(ladder_decode(&LADDERS[0], 1e9f) == BTN_NONE);
    CHECK(ladder_decode(&LADDERS[0], INFINITY) == BTN_NONE);
    CHECK(ladder_decode(&LADDERS[0], 53.0f) == BTN_SEEK_DOWN);
    CHECK(ladder_decode(&LADDERS[0], 500.0f) == BTN_MEDIA);
    CHECK(ladder_decode(&LADDERS[0], 80.0f) == BTN_FAULT);
}

static void test_passthrough(void)
{
    wheel_event_t e[WHEEL_EVENTS];
    setup_wheel(true);
    H[0] = BTN_VOL_UP;
    run(20);
    CHECK(W.present[0] == BTN_VOL_UP);
    H[0] = BTN_NONE;
    run(20);
    CHECK(W.present[0] == BTN_NONE);
    int n = events(e);
    CHECK(n == 2 && e[0].ev == WHEEL_EV_DOWN && e[1].ev == WHEEL_EV_UP);
}

static void test_voice_short_and_hold(void)
{
    wheel_event_t e[WHEEL_EVENTS];
    setup_wheel(true);
    H[1] = BTN_VOICE;
    run(300);
    CHECK(W.present[1] == BTN_NONE);              // held back
    H[1] = BTN_NONE;
    run(20);
    CHECK(W.present[1] == BTN_VOICE);             // short tap goes to the radio on release
    run(200);
    CHECK(W.present[1] == BTN_NONE);
    int n = events(e);
    CHECK(n == 2 && e[0].button == BTN_VOICE && e[0].ev == WHEEL_EV_DOWN && e[1].ev == WHEEL_EV_UP);

    H[1] = BTN_VOICE;
    run(1100);
    n = events(e);
    CHECK(n == 2 && e[1].ev == WHEEL_EV_HOLD);
    H[1] = BTN_NONE;
    run(200);
    for (int i = 0; i < 2; i++)
        CHECK(W.present[1] == BTN_NONE);          // nothing reaches the radio after a hold
}

static void test_seek_holdback(void)
{
    wheel_event_t e[WHEEL_EVENTS];
    setup_wheel(true);
    H[0] = BTN_SEEK_DOWN;
    run(200);
    CHECK(W.present[0] == BTN_NONE);
    run(200);
    CHECK(W.present[0] == BTN_SEEK_DOWN);         // passed after 300 ms
    H[0] = BTN_NONE;
    run(20);
    CHECK(W.present[0] == BTN_NONE);
    int n = events(e);
    CHECK(n == 2 && e[0].button == BTN_SEEK_DOWN && e[1].ev == WHEEL_EV_UP);

    H[0] = BTN_SEEK_DOWN;                         // quick seek tap, inside the hold-back
    run(100);
    H[0] = BTN_NONE;
    run(20);
    CHECK(W.present[0] == BTN_SEEK_DOWN);
}

static void test_combo(void)
{
    wheel_event_t e[WHEEL_EVENTS];
    setup_wheel(true);
    H[0] = BTN_SEEK_DOWN;
    run(100);
    H[1] = BTN_VOICE;
    run(1100);
    int n = events(e);
    bool combo = false, hold = false;
    for (int i = 0; i < n; i++) {
        combo |= e[i].ev == WHEEL_EV_COMBO;
        hold |= e[i].ev == WHEEL_EV_HOLD;
    }
    CHECK(combo && !hold);
    CHECK(W.present[0] == BTN_NONE && W.present[1] == BTN_NONE);
    H[0] = H[1] = BTN_NONE;
    run(300);
    CHECK(W.present[0] == BTN_NONE && W.present[1] == BTN_NONE);   // no taps after a combo
    CHECK(!W.combo);
}

static void test_disabled_and_synth(void)
{
    setup_wheel(false);
    H[1] = BTN_VOICE;
    run(20);
    CHECK(W.present[1] == BTN_VOICE);             // Pi not up: straight through
    H[1] = BTN_NONE;
    run(20);
    CHECK(wheel_press(&W, BTN_MEDIA, 150, T));
    CHECK(wheel_press(&W, BTN_VOL_UP, 100, T));          // same pair: queued behind Media
    run(10);
    CHECK(W.present[0] == BTN_MEDIA);
    run(160);
    CHECK(W.present[0] == BTN_NONE);                     // the gap between the two
    run(100);
    CHECK(W.present[0] == BTN_VOL_UP);
    run(120);
    CHECK(W.present[0] == BTN_NONE);
    H[0] = BTN_VOL_UP;
    run(20);
    CHECK(!wheel_press(&W, BTN_MEDIA, 150, T));   // real press on that pair wins
}

static void test_debounce(void)
{
    wheel_event_t e[WHEEL_EVENTS];
    setup_wheel(true);
    H[0] = BTN_VOL_UP;
    run(5);                                       // one stray reading (e.g. mid-release average)
    H[0] = BTN_NONE;
    run(50);
    CHECK(events(e) == 0);                        // ignored: never shown, never reported
    CHECK(W.present[0] == BTN_NONE);
    H[0] = BTN_VOL_UP;
    run(50);
    H[0] = BTN_MEDIA;                             // a glitch while held...
    run(10);
    H[0] = BTN_VOL_UP;
    run(50);
    int n = events(e);
    CHECK(n == 1 && e[0].button == BTN_VOL_UP);   // ...doesn't release it or press Media
    CHECK(W.present[0] == BTN_VOL_UP);
}

static void test_press_clamp_and_tap_queue(void)
{
    setup_wheel(true);
    CHECK(wheel_press(&W, BTN_VOL_UP, 0xFFFFFFFFu, T));  // a wrapped negative length
    CHECK(W.queue[0][0].ms == PRESS_MAX_MS);
    CHECK(wheel_press(&W, BTN_VOL_DOWN, 1, T));
    CHECK(W.queue[0][1].ms == PRESS_MIN_MS);

    setup_wheel(true);
    CHECK(wheel_press(&W, BTN_MEDIA, 150, T));     // glue stepping sources
    run(20);
    CHECK(W.present[0] == BTN_MEDIA);
    H[0] = BTN_SEEK_DOWN;                         // quick Seek- tap meanwhile...
    run(50);
    H[0] = BTN_NONE;
    run(20);
    CHECK(W.present[0] == BTN_MEDIA);             // ...doesn't cut the Media press short
    run(150);                                     // Media over, then the gap
    CHECK(W.present[0] == BTN_SEEK_DOWN);         // the seek follows it
    run(200);
    CHECK(W.present[0] == BTN_NONE);
}

// --- node ---
static void test_watchdog_and_stock(void)
{
    node_t n;
    node_init(&n, true, 0);
    node_set_mux(&n, true);
    node_tick(&n, 10);
    CHECK(!n.out.mux_pi && n.out.usb == USB_STOCK && !n.out.bypass);   // not ready yet
    node_ready(&n, 100);
    node_set_mux(&n, true);
    node_set_touch(&n, true);
    node_tick(&n, 110);
    CHECK(n.out.mux_pi && n.out.touch_pi && n.out.bypass && n.out.usb == USB_PI);
    node_heartbeat(&n, 600);
    node_tick(&n, 1500);
    CHECK(n.out.mux_pi);
    node_tick(&n, 1700);                          // 1.1 s without a heartbeat
    CHECK(!n.out.mux_pi && !n.out.bypass && n.out.usb == USB_STOCK && !n.ready);
    node_ready(&n, 1800);
    node_tick(&n, 1810);
    CHECK(!n.out.mux_pi);                         // requests were dropped; the Pi re-sends them
}

static void test_power_sequence(void)
{
    node_t n;
    node_init(&n, false, 0);
    node_tick(&n, 1);
    CHECK(!n.out.buck_en && n.out.sleep_ok);
    node_ignition(&n, true, 10);
    node_tick(&n, 11);
    CHECK(n.out.buck_en);
    node_ready(&n, 20);
    node_set_mux(&n, true);
    node_ignition(&n, false, 1000);
    node_heartbeat(&n, 1000);
    node_tick(&n, 1001);
    CHECK(n.out.buck_en && n.out.mux_pi && n.power == PWR_RAP);   // RAP: still live
    node_rap_end(&n, 1002);                                       // front door opened
    node_heartbeat(&n, 1002);
    node_tick(&n, 1003);
    CHECK(n.out.send_rap_end && !n.out.mux_pi && n.power == PWR_KEY_OFF_WAIT);   // stock
    node_tick(&n, 1004);
    CHECK(!n.out.send_rap_end);
    // fuel stop
    node_ignition(&n, true, 60000);
    node_tick(&n, 60001);
    CHECK(n.power == PWR_ON && n.out.buck_en);
    // RAP times out, full wait, then shutdown, halt, cut
    node_ignition(&n, false, 70000 - RAP_MS);
    node_tick(&n, 70000);
    CHECK(n.power == PWR_KEY_OFF_WAIT && n.out.send_rap_end);
    node_tick(&n, 70000 + KEY_OFF_WAIT_MS);
    CHECK(n.power == PWR_SHUTTING && n.out.send_shutdown && n.out.buck_en);
    node_tick(&n, 70010 + KEY_OFF_WAIT_MS);
    CHECK(!n.out.send_shutdown);                  // one-shot
    n.pi_halted = true;
    node_tick(&n, 80000 + KEY_OFF_WAIT_MS);
    CHECK(n.power == PWR_OFF && !n.out.buck_en && n.out.sleep_ok);
}

static void test_low_battery_and_backup(void)
{
    node_t n;
    node_init(&n, true, 0);
    node_ignition(&n, false, 100);
    node_rap_end(&n, 100);
    n.batt_mv = 11500;
    node_tick(&n, 200);
    CHECK(n.power == PWR_SHUTTING);
    node_tick(&n, 200 + HALT_TIMEOUT_MS);         // Pi never halts: cut anyway
    CHECK(n.power == PWR_OFF && !n.out.buck_en);
}

static void test_ignition_during_shutdown_restarts(void)
{
    node_t n;
    node_init(&n, true, 0);
    node_ignition(&n, false, 0);
    node_rap_end(&n, 0);
    node_tick(&n, KEY_OFF_WAIT_MS);
    node_ignition(&n, true, KEY_OFF_WAIT_MS + 100);
    n.pi_halted = true;
    node_tick(&n, KEY_OFF_WAIT_MS + 200);
    CHECK(n.power == PWR_RESTART_GAP && !n.out.buck_en);
    n.pi_halted = false;
    node_tick(&n, KEY_OFF_WAIT_MS + 200 + RESTART_GAP_MS);
    CHECK(n.power == PWR_ON && n.out.buck_en);
}

static void test_power_button_cooldown(void)
{
    node_t n;
    node_init(&n, true, 0);
    n.pi_halted = true;                           // halted on its own while powered
    node_tick(&n, 10);
    CHECK(n.out.pwr_button);
    node_tick(&n, 10 + PWR_BUTTON_MS);            // press over
    CHECK(!n.out.pwr_button);
    n.pi_halted = true;                           // the halt line still reads high
    node_tick(&n, 20 + PWR_BUTTON_MS);
    CHECK(!n.out.pwr_button);                     // no immediate second press
    node_tick(&n, 10 + PWR_BUTTON_COOLDOWN_MS);
    CHECK(n.out.pwr_button);                      // after the cooldown, another try
}

int main(void)
{
    test_jsonl();
    test_decode();
    test_passthrough();
    test_voice_short_and_hold();
    test_seek_holdback();
    test_combo();
    test_disabled_and_synth();
    test_debounce();
    test_press_clamp_and_tap_queue();
    test_watchdog_and_stock();
    test_power_sequence();
    test_low_battery_and_backup();
    test_ignition_during_shutdown_restarts();
    test_power_button_cooldown();
    printf("%d checks, %d failures\n", checks, failures);
    return failures != 0;
}
