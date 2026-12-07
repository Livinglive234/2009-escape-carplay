// EscaPi I/O node (ESP32-S3): touch, wheel interposer, video/touch/USB switches, ignition and
// Pi power, MS-CAN. The decisions live in logic/ (host-tested); this file reads the pins, runs
// the logic every 2 ms and drives the outputs. Plan §1, §4, §6, §8, §9, §13.

#include <string.h>

#include "analog.h"
#include "can.h"
#include "config.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_sleep.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "link.h"
#include "mcp23017.h"
#include "touch.h"
#include "usb.h"

static const char *TAG = "io-node";

SemaphoreHandle_t g_lock;
node_t g_node;
wheel_t g_wheel;
volatile bool g_can_log;

static int8_t s_pair_of[BTN_COUNT];
static bool s_mcp_ok;      // without the expander, presses can't reach the radio: stay stock

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

// --- pins ---

static void out_pin(int pin, int level)
{
    gpio_reset_pin(pin);
    gpio_set_level(pin, level);                 // level first, so it never glitches on
    gpio_set_direction(pin, GPIO_MODE_OUTPUT);
}

static void in_pin(int pin, gpio_pull_mode_t pull)
{
    gpio_reset_pin(pin);
    gpio_set_direction(pin, GPIO_MODE_INPUT);
    gpio_set_pull_mode(pin, pull);
}

static void pins_init(void)
{
    // Every output starts at its stock level (the hardware pulls agree, and the alive line
    // gates them anyway until the control loop runs).
    out_pin(PIN_VIDEO_SEL, 0);
    out_pin(PIN_TOUCH_SEL, 0);
    out_pin(PIN_USB_C_SEL0, 0);
    out_pin(PIN_USB_C_SEL1, 0);
    out_pin(PIN_USB_S_SEL, 0);
    out_pin(PIN_VBUS_CONSOLE, 0);
    out_pin(PIN_VBUS_SYNC, 0);
    out_pin(PIN_BYPASS, 0);
    out_pin(PIN_BUCK_EN, 0);
    out_pin(PIN_ALIVE, 0);
    gpio_reset_pin(PIN_PI_PWR_BTN);             // open drain, released
    gpio_set_level(PIN_PI_PWR_BTN, 1);
    gpio_set_direction(PIN_PI_PWR_BTN, GPIO_MODE_OUTPUT_OD);
    in_pin(PIN_IGN, GPIO_FLOATING);
    in_pin(PIN_PI_HALT, GPIO_PULLDOWN_ONLY);
}

static bool read_ign(void)
{
    int l = gpio_get_level(PIN_IGN);
    return IGN_ACTIVE_LOW ? l == 0 : l == 1;
}

// USB router: break before make on VBUS, so two supplies never meet (plan §9). Called every
// loop; never blocks (a 50 ms wait here would stall the alive line and drop every switch).
#define USB_BREAK_MS 50
static void apply_usb(usb_mode_t mode, uint32_t now)
{
    static int last = -1;           // mode the router is in (-1: not set yet)
    static bool breaking = false;   // VBUS off, waiting out the break before switching
    static uint32_t break_at;
    if ((int)mode != last) {
        if (!breaking) {
            gpio_set_level(PIN_VBUS_CONSOLE, 0);
            gpio_set_level(PIN_VBUS_SYNC, 0);
            breaking = true;
            break_at = now;
            return;
        }
        if (now - break_at < USB_BREAK_MS)
            return;
        last = mode;
    }
    breaking = false;   // switched, or asked back to the mode it was in during the break
    bool stock = mode == USB_STOCK;
    gpio_set_level(PIN_USB_C_SEL0, mode == USB_PI);
    gpio_set_level(PIN_USB_C_SEL1, mode == USB_WIRED_PHONE);
    gpio_set_level(PIN_USB_S_SEL, !stock);
    gpio_set_level(PIN_VBUS_SYNC, !stock);       // 1 = SYNC's VBUS cut (inverted in hardware)
    gpio_set_level(PIN_VBUS_CONSOLE, !stock);
}

// --- wheel ---

static float ladder_ohms(int mv)
{
    if (mv < 0)
        return 1e9f;
    if (mv >= LADDER_VREF_MV - 5)
        return 1e9f;                             // open
    return LADDER_PULLUP_OHMS * mv / (LADDER_VREF_MV - mv);
}

static uint16_t radio_bits(const wheel_t *w)
{
    uint16_t bits = 0;
    for (int p = 0; p < WHEEL_PAIRS; p++) {
        button_t b = w->present[p];
        int bit = b == BTN_NONE ? IDLE_BIT[p] : RADIO_BIT[b];
        if (bit >= 0)
            bits |= 1u << bit;
    }
    return bits;
}

// --- CAN ---

static void on_can(uint32_t id, const uint8_t *data, uint8_t len, bool ext)
{
    // Logging mode forwards everything (the USB link copes with MS-CAN's 125 kbit/s). Decoding
    // (ignition, source, lights) comes once the logs show the IDs.
    if (g_can_log)
        link_send_can(id, data, len, ext);
}

// --- control loop ---

static void control_task(void *arg)
{
    (void)arg;
    esp_task_wdt_add(NULL);
    bool alive = false, touch_was_pi = false, ign_raw = read_ign();
    uint32_t ign_since = now_ms(), last_batt = 0, last_batt_sent = 0, tick = 0;

    for (;;) {
        uint32_t now = now_ms();
        alive = !alive;                          // the charge pump only charges while this runs
        gpio_set_level(PIN_ALIVE, alive);
        esp_task_wdt_reset();

        // Ignition, debounced 50 ms
        bool ign = read_ign();
        if (ign != ign_raw) {
            ign_raw = ign;
            ign_since = now;
        }
        bool ign_changed = false;
        // Battery, once a second
        uint32_t batt_mv = 0;
        if (now - last_batt >= 1000) {
            last_batt = now;
            int mv = analog_mv(PIN_BATT, 8);
            batt_mv = mv > 0 ? (uint32_t)(mv * BATT_DIVIDER) : 0;
        }

        wheel_event_t evs[WHEEL_EVENTS];
        int n_ev = 0;
        bool send_shutdown, touch_pi;

        xSemaphoreTake(g_lock, portMAX_DELAY);
        if (ign_raw != g_node.ign && now - ign_since >= 50) {
            node_ignition(&g_node, ign_raw, now);
            ign_changed = true;
        }
        if (batt_mv)
            g_node.batt_mv = batt_mv;
        g_node.pi_halted = gpio_get_level(PIN_PI_HALT) == 1;
        node_tick(&g_node, now);

        // Wheel, every 10 ms. The wheel-side inputs only see the wheel while the bypass relay
        // is energized; otherwise the wheel is wired straight to the radio.
        if (tick % 5 == 0) {
            button_t held[WHEEL_PAIRS] = {BTN_NONE, BTN_NONE};
            if (g_node.out.bypass && s_mcp_ok) {
                held[0] = ladder_decode(&LADDERS[0], ladder_ohms(analog_mv(PIN_SWC1, 4)));
                held[1] = ladder_decode(&LADDERS[1], ladder_ohms(analog_mv(PIN_SWC2, 4)));
            }
            wheel_enable(&g_wheel, g_node.out.bypass && s_mcp_ok);
            wheel_update(&g_wheel, now, held);
            n_ev = wheel_take_events(&g_wheel, evs, WHEEL_EVENTS);
        }
        uint16_t bits = radio_bits(&g_wheel);
        send_shutdown = g_node.out.send_shutdown;
        bool rap_end = g_node.out.send_rap_end;
        touch_pi = g_node.out.touch_pi;
        bool mux_pi = g_node.out.mux_pi, bypass = g_node.out.bypass && s_mcp_ok;
        bool buck = g_node.out.buck_en, pwr_btn = g_node.out.pwr_button;
        bool sleep_ok = g_node.out.sleep_ok;
        usb_mode_t usb = g_node.out.usb;
        bool ign_now = g_node.ign;
        xSemaphoreGive(g_lock);

        // Outputs. Radio-side optoMOS first, then the bypass relay, so the radio never sees a
        // gap between stock wiring and our idle reading.
        mcp23017_write(bypass ? bits : 0);
        gpio_set_level(PIN_BYPASS, bypass);
        gpio_set_level(PIN_VIDEO_SEL, mux_pi);
        gpio_set_level(PIN_TOUCH_SEL, touch_pi);
        apply_usb(usb, now);
        gpio_set_level(PIN_BUCK_EN, buck);
        gpio_set_level(PIN_PI_PWR_BTN, pwr_btn ? 0 : 1);

        // Touch: drive the panel only while it's switched to us.
        if (touch_pi && tick % 5 == 0) {
            uint16_t x, y;
            bool t = touch_read(&x, &y);
            usb_touch(t, x, y);
        } else if (!touch_pi && touch_was_pi) {
            touch_release();
            usb_touch(false, 0, 0);
        }
        touch_was_pi = touch_pi;

        // Messages to the Pi
        if (ign_changed)
            link_send_ign(ign_now);
        for (int i = 0; i < n_ev; i++)
            link_send_wheel(evs[i].button, evs[i].ev);
        if (rap_end)
            link_send_rap_end();
        if (send_shutdown)
            link_send_shutdown();
        if (g_node.batt_mv && now - last_batt_sent >= 10000) {
            last_batt_sent = now;
            link_send_batt(g_node.batt_mv);
        }

        if (sleep_ok) {
            ESP_LOGI(TAG, "key off, Pi off: sleeping until ignition");
            esp_sleep_enable_ext0_wakeup(PIN_IGN, IGN_ACTIVE_LOW ? 0 : 1);
            esp_deep_sleep_start();
        }

        tick++;
        vTaskDelay(pdMS_TO_TICKS(2));
    }
}

void app_main(void)
{
    pins_init();
    g_lock = xSemaphoreCreateMutex();

    memset(s_pair_of, -1, sizeof s_pair_of);
    for (int p = 0; p < WHEEL_PAIRS; p++)
        for (int i = 0; i < LADDERS[p].count; i++)
            if (LADDERS[p].steps[i].button != BTN_NONE)
                s_pair_of[LADDERS[p].steps[i].button] = (int8_t)p;
    wheel_init(&g_wheel, LADDERS, s_pair_of);
    node_init(&g_node, read_ign(), now_ms());

    analog_init();
    touch_init();
    s_mcp_ok = mcp23017_init(PIN_I2C_SDA, PIN_I2C_SCL, MCP23017_ADDR);
    if (!s_mcp_ok)
        ESP_LOGE(TAG, "MCP23017 missing: wheel presses can't reach the radio (bypass stays stock)");
    usb_init(link_on_line, link_on_up);
    can_start(PIN_CAN_TX, PIN_CAN_RX, on_can);

    xTaskCreatePinnedToCore(control_task, "control", 4096, NULL, 10, NULL, 1);
    ESP_LOGI(TAG, "running, ignition %s", read_ign() ? "on" : "off");
}
