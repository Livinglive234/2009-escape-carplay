#include "analog.h"

#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"

static const char *TAG = "analog";
static adc_oneshot_unit_handle_t s_unit;
static adc_cali_handle_t s_cali;
static uint32_t s_configured;      // bit per channel

void analog_init(void)
{
    adc_oneshot_unit_init_cfg_t unit = {.unit_id = ADC_UNIT_1};
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit, &s_unit));
    adc_cali_curve_fitting_config_t cali = {
        .unit_id = ADC_UNIT_1, .atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    if (adc_cali_create_scheme_curve_fitting(&cali, &s_cali) != ESP_OK) {
        ESP_LOGW(TAG, "no ADC calibration; readings are approximate");
        s_cali = NULL;
    }
}

int analog_mv(int gpio, int samples)
{
    adc_unit_t unit;
    adc_channel_t ch;
    if (adc_oneshot_io_to_channel(gpio, &unit, &ch) != ESP_OK || unit != ADC_UNIT_1)
        return -1;
    if (!(s_configured & (1u << ch))) {
        adc_oneshot_chan_cfg_t cfg = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
        if (adc_oneshot_config_channel(s_unit, ch, &cfg) != ESP_OK)
            return -1;
        s_configured |= 1u << ch;
    }
    int sum = 0, n = 0;
    for (int i = 0; i < samples; i++) {
        int raw, mv;
        if (adc_oneshot_read(s_unit, ch, &raw) != ESP_OK)
            continue;
        if (s_cali && adc_cali_raw_to_voltage(s_cali, raw, &mv) == ESP_OK)
            sum += mv;
        else
            sum += raw * 3300 / 4095;
        n++;
    }
    return n ? sum / n : -1;
}
