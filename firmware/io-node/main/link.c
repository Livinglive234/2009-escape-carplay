#include "link.h"

#include <stdio.h>
#include <string.h>

#include "esp_log.h"
#include "esp_timer.h"
#include "jsonl.h"
#include "usb.h"

static const char *TAG = "link";

static uint32_t now_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

void link_on_up(bool up)
{
    xSemaphoreTake(g_lock, portMAX_DELAY);
    if (!up)
        node_link_lost(&g_node);           // port closed: stock at once, don't wait for the hb
    bool ign = g_node.ign;
    xSemaphoreGive(g_lock);
    if (up) {
        link_send_hello();
        link_send_ign(ign);
    }
}

void link_on_line(const char *line)
{
    char s[24];
    long v;
    bool b;
    uint32_t now = now_ms();

    if (jsonl_is(line, "hb")) {
        xSemaphoreTake(g_lock, portMAX_DELAY);
        node_heartbeat(&g_node, now);
        xSemaphoreGive(g_lock);
        return;
    }
    xSemaphoreTake(g_lock, portMAX_DELAY);
    if (jsonl_is(line, "ready")) {
        node_ready(&g_node, now);
    } else if (jsonl_is(line, "mux") && jsonl_str(line, "to", s, sizeof s)) {
        node_set_mux(&g_node, strcmp(s, "pi") == 0);
    } else if (jsonl_is(line, "touch") && jsonl_str(line, "to", s, sizeof s)) {
        node_set_touch(&g_node, strcmp(s, "pi") == 0);
    } else if (jsonl_is(line, "usb") && jsonl_str(line, "mode", s, sizeof s)) {
        node_set_usb(&g_node, strcmp(s, "pi") == 0 ? USB_PI
                              : strcmp(s, "wired-phone") == 0 ? USB_WIRED_PHONE : USB_STOCK);
    } else if (jsonl_is(line, "wheel") && jsonl_str(line, "button", s, sizeof s)) {
        long ms = 150;
        jsonl_int(line, "ms", &ms);
        if (ms < 0)
            ms = 0;                         // a tap; wheel_press clamps the rest
        button_t btn = button_from_name(s);
        if (!wheel_press(&g_wheel, btn, (uint32_t)ms, now))
            ESP_LOGW(TAG, "press %s refused", s);
    } else if (jsonl_is(line, "phone") && jsonl_bool(line, "connected", &b)) {
        g_node.phone = b;
    } else if (jsonl_is(line, "can-log") && jsonl_bool(line, "on", &b)) {
        g_can_log = b;
    } else if (jsonl_is(line, "hello")) {
        if (jsonl_int(line, "v", &v) && v != PROTOCOL)
            ESP_LOGE(TAG, "glue protocol %ld, node %d", v, PROTOCOL);
    } else if (jsonl_is(line, "rap-end")) {
        node_rap_end(&g_node, now);
    } else if (jsonl_is(line, "shutdown-ok")) {
        // nothing: the halt signal ends the shutdown
    } else {
        ESP_LOGW(TAG, "unknown: %.60s", line);
    }
    xSemaphoreGive(g_lock);
}

void link_send_hello(void)
{
    usb_send_line("{\"t\":\"hello\",\"v\":1,\"fw\":\"" FW_VERSION "\"}");
}

void link_send_ign(bool on)
{
    usb_send_line(on ? "{\"t\":\"ign\",\"on\":true}" : "{\"t\":\"ign\",\"on\":false}");
}

void link_send_wheel(button_t b, wheel_ev_t ev)
{
    static const char *const EV[] = {"down", "up", "hold", "combo"};
    char buf[80];
    snprintf(buf, sizeof buf, "{\"t\":\"wheel\",\"button\":\"%s\",\"ev\":\"%s\"}",
             b == BTN_NONE ? "" : button_name(b), EV[ev]);
    usb_send_line(buf);
}

void link_send_batt(uint32_t mv)
{
    char buf[48];
    snprintf(buf, sizeof buf, "{\"t\":\"batt\",\"mv\":%lu}", (unsigned long)mv);
    usb_send_line(buf);
}

void link_send_rap_end(void)
{
    usb_send_line("{\"t\":\"rap\",\"on\":false}");
}

void link_send_shutdown(void)
{
    usb_send_line("{\"t\":\"shutdown\"}");
}

void link_send_can(uint32_t id, const uint8_t *data, uint8_t len, bool ext)
{
    char buf[80];
    int n = snprintf(buf, sizeof buf, "{\"t\":\"can\",\"id\":%lu,%s\"data\":\"",
                     (unsigned long)id, ext ? "\"ext\":true," : "");
    for (int i = 0; i < len && i < 8; i++)
        n += snprintf(buf + n, sizeof buf - n, "%02x", data[i]);
    snprintf(buf + n, sizeof buf - n, "\"}");
    usb_send_line(buf);
}
