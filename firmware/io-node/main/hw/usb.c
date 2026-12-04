#include "usb.h"

#include <string.h>

#include "class/hid/hid_device.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "tinyusb.h"
#include "tusb_cdc_acm.h"

static const char *TAG = "usb";
static usb_line_cb s_on_line;
static usb_link_cb s_on_link;
static SemaphoreHandle_t s_tx_lock;
static bool s_up;

// --- descriptors ---

enum { ITF_CDC = 0, ITF_CDC_DATA, ITF_HID, ITF_TOTAL };
#define EP_CDC_NOTIF 0x81
#define EP_CDC_OUT   0x02
#define EP_CDC_IN    0x82
#define EP_HID_IN    0x83

// Single-finger touchscreen, absolute 0..4095. Linux's hid-generic maps it to BTN_TOUCH and
// ABS_X/ABS_Y, which labwc treats as a touchscreen.
static const uint8_t HID_REPORT[] = {
    0x05, 0x0D,                    // Usage Page (Digitizer)
    0x09, 0x04,                    // Usage (Touch Screen)
    0xA1, 0x01,                    // Collection (Application)
    0x09, 0x22,                    //   Usage (Finger)
    0xA1, 0x02,                    //   Collection (Logical)
    0x09, 0x42,                    //     Usage (Tip Switch)
    0x09, 0x32,                    //     Usage (In Range)
    0x15, 0x00, 0x25, 0x01,        //     Logical 0..1
    0x75, 0x01, 0x95, 0x02,        //     2 x 1 bit
    0x81, 0x02,                    //     Input (Data, Var, Abs)
    0x95, 0x06, 0x81, 0x03,        //     6 bits padding
    0x05, 0x01,                    //     Usage Page (Generic Desktop)
    0x09, 0x30, 0x09, 0x31,        //     Usage X, Y
    0x15, 0x00, 0x26, 0xFF, 0x0F,  //     Logical 0..4095
    0x75, 0x10, 0x95, 0x02,        //     2 x 16 bits
    0x81, 0x02,                    //     Input (Data, Var, Abs)
    0xC0,                          //   End Collection
    0xC0,                          // End Collection
};

#define CONFIG_LEN (TUD_CONFIG_DESC_LEN + TUD_CDC_DESC_LEN + TUD_HID_DESC_LEN)

static const uint8_t CONFIG_DESC[] = {
    TUD_CONFIG_DESCRIPTOR(1, ITF_TOTAL, 0, CONFIG_LEN, 0x00, 100),
    TUD_CDC_DESCRIPTOR(ITF_CDC, 4, EP_CDC_NOTIF, 8, EP_CDC_OUT, EP_CDC_IN, 64),
    TUD_HID_DESCRIPTOR(ITF_HID, 5, HID_ITF_PROTOCOL_NONE, sizeof(HID_REPORT), EP_HID_IN, 16, 5),
};

static const tusb_desc_device_t DEVICE_DESC = {
    .bLength = sizeof(tusb_desc_device_t),
    .bDescriptorType = TUSB_DESC_DEVICE,
    .bcdUSB = 0x0200,
    .bDeviceClass = TUSB_CLASS_MISC,          // IAD: composite with CDC
    .bDeviceSubClass = MISC_SUBCLASS_COMMON,
    .bDeviceProtocol = MISC_PROTOCOL_IAD,
    .bMaxPacketSize0 = CFG_TUD_ENDPOINT0_SIZE,
    .idVendor = 0x303A,                       // Espressif
    .idProduct = 0x4001,
    .bcdDevice = 0x0100,
    .iManufacturer = 1,
    .iProduct = 2,
    .iSerialNumber = 3,
    .bNumConfigurations = 1,
};

static const char *STRINGS[] = {
    (const char[]){0x09, 0x04},               // English
    "EscaPi",
    "EscaPi I/O node",
    "escapi-io-node",
    "EscaPi link",
    "EscaPi touchscreen",
};

uint8_t const *tud_hid_descriptor_report_cb(uint8_t instance)
{
    (void)instance;
    return HID_REPORT;
}

uint16_t tud_hid_get_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t type,
                               uint8_t *buffer, uint16_t reqlen)
{
    (void)instance; (void)report_id; (void)type; (void)buffer; (void)reqlen;
    return 0;
}

void tud_hid_set_report_cb(uint8_t instance, uint8_t report_id, hid_report_type_t type,
                           uint8_t const *buffer, uint16_t bufsize)
{
    (void)instance; (void)report_id; (void)type; (void)buffer; (void)bufsize;
}

// --- CDC ---

static char s_rx[512];
static size_t s_rx_len;

static void on_rx(int itf, cdcacm_event_t *event)
{
    (void)event;
    uint8_t buf[64];
    size_t n = 0;
    while (tinyusb_cdcacm_read(itf, buf, sizeof buf, &n) == ESP_OK && n > 0) {
        for (size_t i = 0; i < n; i++) {
            char c = (char)buf[i];
            if (c == '\n' || c == '\r') {
                if (s_rx_len) {
                    s_rx[s_rx_len] = '\0';
                    s_on_line(s_rx);
                    s_rx_len = 0;
                }
            } else if (s_rx_len + 1 < sizeof s_rx) {
                s_rx[s_rx_len++] = c;
            } else {
                s_rx_len = 0;                     // overlong line: drop it
            }
        }
    }
}

static void on_line_state(int itf, cdcacm_event_t *event)
{
    (void)itf;
    bool dtr = event->line_state_changed_data.dtr;
    if (dtr != s_up) {
        s_up = dtr;
        s_rx_len = 0;
        s_on_link(dtr);
    }
}

void usb_init(usb_line_cb on_line, usb_link_cb on_link)
{
    s_on_line = on_line;
    s_on_link = on_link;
    s_tx_lock = xSemaphoreCreateMutex();
    const tinyusb_config_t cfg = {
        .device_descriptor = &DEVICE_DESC,
        .string_descriptor = STRINGS,
        .string_descriptor_count = sizeof STRINGS / sizeof STRINGS[0],
        .external_phy = false,
        .configuration_descriptor = CONFIG_DESC,
    };
    ESP_ERROR_CHECK(tinyusb_driver_install(&cfg));
    const tinyusb_config_cdcacm_t acm = {
        .usb_dev = TINYUSB_USBDEV_0,
        .cdc_port = TINYUSB_CDC_ACM_0,
        .rx_unread_buf_sz = 64,
        .callback_rx = on_rx,
        .callback_line_state_changed = on_line_state,
    };
    ESP_ERROR_CHECK(tusb_cdc_acm_init(&acm));
    ESP_LOGI(TAG, "USB up");
}

void usb_send_line(const char *line)
{
    if (!s_up)
        return;
    xSemaphoreTake(s_tx_lock, portMAX_DELAY);
    size_t len = strlen(line);
    tinyusb_cdcacm_write_queue(TINYUSB_CDC_ACM_0, (const uint8_t *)line, len);
    tinyusb_cdcacm_write_queue_char(TINYUSB_CDC_ACM_0, '\n');
    tinyusb_cdcacm_write_flush(TINYUSB_CDC_ACM_0, 0);
    xSemaphoreGive(s_tx_lock);
}

void usb_touch(bool touched, uint16_t x, uint16_t y)
{
    static bool last_t;
    static uint16_t last_x, last_y;
    if (touched == last_t && (!touched || (x == last_x && y == last_y)))
        return;
    if (!tud_hid_ready())
        return;
    uint8_t report[5] = {touched ? 0x03 : 0x00, x & 0xff, x >> 8, y & 0xff, y >> 8};
    if (!touched) {
        report[1] = last_x & 0xff; report[2] = last_x >> 8;
        report[3] = last_y & 0xff; report[4] = last_y >> 8;
    }
    if (tud_hid_report(0, report, sizeof report)) {
        last_t = touched;
        if (touched) { last_x = x; last_y = y; }
    }
}
