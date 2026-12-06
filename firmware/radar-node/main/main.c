// Radar node (plan §3, wireless radar): listens to the Wi-Fi and Bluetooth LE signals around the
// car and tells the Pi what it hears, one JSON line per device per half second, over USB.
// Receive only: Wi-Fi in promiscuous mode hopping channels 1-13 (never associated, nothing
// sent), BLE passive scanning (no scan requests). The Pi names the makers and raises alerts.
//
// Two roles, same firmware: the main node (omni antenna, everyday detection) and the hunting node
// (a directional antenna, plugged in to find something): GPIO 4 tied to ground at start-up
// makes it the hunting node. Glue compares the two to tell what's in the antenna's beam.
//
// Pi -> node: {"t":"lock","ch":N} (stay on one channel, to follow one device fast),
// {"t":"hop"}. Node -> Pi: {"t":"hello","fw":"radar-node","v":2,"role":"main|hunt"} on start
// (and again every 10 s with the stats, for a Pi that connects later), {"t":"seen",...} lines
// (logic/sighting.h), {"t":"stats",...} every 10 s.
#include <stdio.h>
#include <string.h>

#include "driver/gpio.h"
#include "driver/usb_serial_jtag.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "host/ble_gap.h"
#include "host/ble_hs.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "nvs_flash.h"

#include "sighting.h"

#define HOP_MS 250             // per Wi-Fi channel: long enough to catch a 100 ms beacon twice
#define FLUSH_MS 500           // merged sightings go to the Pi this often
#define CHANNELS 13
#define ROLE_PIN GPIO_NUM_4    // tied to ground: the hunting node

static QueueHandle_t q;        // sighting_t from the radio callbacks
static merge_t merged;
static uint32_t frames, dropped;
static uint8_t channel = 1;
static volatile bool locked;
static const char *role = "main";

static void put(const char *s, size_t n)
{
    usb_serial_jtag_write_bytes(s, n, pdMS_TO_TICKS(20));
}

// --- Wi-Fi: management frames, from the promiscuous callback (Wi-Fi task: keep it short) ---

static void on_frame(void *buf, wifi_promiscuous_pkt_type_t type)
{
    if (type != WIFI_PKT_MGMT)
        return;
    const wifi_promiscuous_pkt_t *p = buf;
    sighting_t s;
    frames++;
    if (frame_sighting(p->payload, p->rx_ctrl.sig_len, (int8_t)p->rx_ctrl.rssi, channel, &s)
        && xQueueSend(q, &s, 0) != pdTRUE)
        dropped++;
}

static void hop(void *arg)
{
    (void)arg;
    if (locked)
        return;
    channel = channel % CHANNELS + 1;
    esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
}

static void wifi_start(void)
{
    ESP_ERROR_CHECK(esp_netif_init());
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_wifi_set_storage(WIFI_STORAGE_RAM));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_NULL));
    ESP_ERROR_CHECK(esp_wifi_start());
    wifi_promiscuous_filter_t filter = {.filter_mask = WIFI_PROMIS_FILTER_MASK_MGMT};
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous_filter(&filter));
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous_rx_cb(on_frame));
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous(true));
    ESP_ERROR_CHECK(esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE));
    const esp_timer_create_args_t t = {.callback = hop, .name = "hop"};
    esp_timer_handle_t h;
    ESP_ERROR_CHECK(esp_timer_create(&t, &h));
    ESP_ERROR_CHECK(esp_timer_start_periodic(h, HOP_MS * 1000));
}

// --- BLE: passive scan, every advertisement reported (duplicates included: RSSI changes) ---

static int on_gap(struct ble_gap_event *ev, void *arg)
{
    (void)arg;
    if (ev->type != BLE_GAP_EVENT_DISC)
        return 0;
    sighting_t s = {.kind = KIND_BLE, .rssi = ev->disc.rssi, .mfg = -1};
    for (int i = 0; i < 6; i++)
        s.mac[i] = ev->disc.addr.val[5 - i];            // NimBLE stores it little-endian
    struct ble_hs_adv_fields f;
    if (ble_hs_adv_parse_fields(&f, ev->disc.data, ev->disc.length_data) == 0) {
        if (f.name && f.name_len) {
            size_t n = f.name_len < 32 ? f.name_len : 32;
            memcpy(s.name, f.name, n);
            s.name[n] = 0;
        }
        if (f.mfg_data && f.mfg_data_len >= 2)
            s.mfg = f.mfg_data[0] | (f.mfg_data[1] << 8);
    }
    if (xQueueSend(q, &s, 0) != pdTRUE)
        dropped++;
    return 0;
}

static void ble_scan(void)
{
    struct ble_gap_disc_params p = {.passive = 1, .filter_duplicates = 0, .itvl = 0x50, .window = 0x30};
    ble_gap_disc(BLE_OWN_ADDR_PUBLIC, BLE_HS_FOREVER, &p, on_gap, NULL);
}

static void ble_host(void *arg)
{
    (void)arg;
    nimble_port_run();
    nimble_port_freertos_deinit();
}

static void ble_start(void)
{
    ESP_ERROR_CHECK(nimble_port_init());
    ble_hs_cfg.sync_cb = ble_scan;
    nimble_port_freertos_init(ble_host);
}

// --- commands from the Pi ---

static void command_task(void *arg)
{
    (void)arg;
    char line[128];
    size_t n = 0;
    for (;;) {
        uint8_t c;
        if (usb_serial_jtag_read_bytes(&c, 1, portMAX_DELAY) != 1)
            continue;
        if (c != '\n' && n < sizeof line - 1) {
            line[n++] = (char)c;
            continue;
        }
        line[n] = 0;
        n = 0;
        int ch;
        switch (parse_command(line, &ch)) {
        case CMD_LOCK:
            locked = true;
            channel = (uint8_t)ch;
            esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
            break;
        case CMD_HOP:
            locked = false;
            break;
        default:
            break;
        }
    }
}

// --- the link: merge, then one line per device per half second ---

static void link_task(void *arg)
{
    (void)arg;
    char line[256];
    int64_t next = esp_timer_get_time() + FLUSH_MS * 1000, stats = esp_timer_get_time() + 10000000;
    merge_init(&merged);
    for (;;) {
        sighting_t s;
        if (xQueueReceive(q, &s, pdMS_TO_TICKS(20)) == pdTRUE)
            merge_add(&merged, &s);
        int64_t now = esp_timer_get_time();
        if (now >= next) {
            for (size_t i = 0; i < merged.n; i++) {
                size_t n = sighting_json(&merged.s[i], merged.hits[i], line, sizeof line);
                if (n)
                    put(line, n);
            }
            merge_init(&merged);
            next = now + FLUSH_MS * 1000;
        }
        if (now >= stats) {
            int n = snprintf(line, sizeof line,
                             "{\"t\":\"hello\",\"fw\":\"radar-node\",\"v\":2,\"role\":\"%s\"}\n"
                             "{\"t\":\"stats\",\"frames\":%lu,\"dropped\":%lu,\"ch\":%u,\"locked\":%s}\n",
                             role, (unsigned long)frames, (unsigned long)dropped, channel,
                             locked ? "true" : "false");
            put(line, (size_t)n);
            stats = now + 10000000;
        }
    }
}

void app_main(void)
{
    esp_err_t err = nvs_flash_init();                  // Wi-Fi and BLE need NVS
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        nvs_flash_init();
    }
    usb_serial_jtag_driver_config_t usb = USB_SERIAL_JTAG_DRIVER_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(usb_serial_jtag_driver_install(&usb));
    gpio_config_t strap = {.pin_bit_mask = 1ULL << ROLE_PIN, .mode = GPIO_MODE_INPUT,
                           .pull_up_en = GPIO_PULLUP_ENABLE};
    gpio_config(&strap);
    vTaskDelay(pdMS_TO_TICKS(5));
    role = gpio_get_level(ROLE_PIN) == 0 ? "hunt" : "main";
    q = xQueueCreate(256, sizeof(sighting_t));
    char hello[80];
    int n = snprintf(hello, sizeof hello, "{\"t\":\"hello\",\"fw\":\"radar-node\",\"v\":2,\"role\":\"%s\"}\n", role);
    put(hello, (size_t)n);
    xTaskCreate(link_task, "link", 4096, NULL, 5, NULL);
    xTaskCreate(command_task, "cmd", 3072, NULL, 4, NULL);
    wifi_start();
    ble_start();
}
