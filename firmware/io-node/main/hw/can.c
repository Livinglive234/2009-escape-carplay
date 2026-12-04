#include "can.h"

#include "driver/twai.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "can";
static can_frame_cb s_cb;

static void rx_task(void *arg)
{
    for (;;) {
        twai_message_t m;
        if (twai_receive(&m, pdMS_TO_TICKS(1000)) == ESP_OK) {
            if (!m.rtr && s_cb)
                s_cb(m.identifier, m.data, m.data_length_code, m.extd);
            continue;
        }
        twai_status_info_t st;
        if (twai_get_status_info(&st) != ESP_OK)
            continue;
        if (st.state == TWAI_STATE_BUS_OFF)
            twai_initiate_recovery();
        else if (st.state == TWAI_STATE_STOPPED)
            twai_start();
    }
}

bool can_start(int tx, int rx, can_frame_cb cb)
{
    s_cb = cb;
    // Normal mode: the node ACKs like any other module. It sends nothing until a feature needs
    // it (plan §1: a hardware TX cut is the fallback).
    twai_general_config_t g = TWAI_GENERAL_CONFIG_DEFAULT(tx, rx, TWAI_MODE_NORMAL);
    g.rx_queue_len = 64;
    twai_timing_config_t t = TWAI_TIMING_CONFIG_125KBITS();
    twai_filter_config_t f = TWAI_FILTER_CONFIG_ACCEPT_ALL();
    if (twai_driver_install(&g, &t, &f) != ESP_OK || twai_start() != ESP_OK) {
        ESP_LOGE(TAG, "TWAI start failed");
        return false;
    }
    xTaskCreate(rx_task, "can_rx", 3072, NULL, 5, NULL);
    return true;
}
