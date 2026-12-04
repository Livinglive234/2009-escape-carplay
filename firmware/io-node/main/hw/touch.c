#include "touch.h"

#include "analog.h"
#include "config.h"
#include "driver/gpio.h"
#include "esp_rom_sys.h"

static void hiz(int pin)
{
    gpio_reset_pin(pin);
    gpio_set_direction(pin, GPIO_MODE_DISABLE);
    gpio_set_pull_mode(pin, GPIO_FLOATING);
}

static void drive(int pin, int level)
{
    gpio_set_direction(pin, GPIO_MODE_OUTPUT);
    gpio_set_level(pin, level);
}

void touch_init(void)
{
    touch_release();
}

void touch_release(void)
{
    hiz(PIN_TOUCH_XP);
    hiz(PIN_TOUCH_XM);
    hiz(PIN_TOUCH_YP);
    hiz(PIN_TOUCH_YM);
}

static uint16_t scale(int mv, int lo, int hi, bool flip)
{
    int v = (mv - lo) * 4095 / (hi - lo);
    v = v < 0 ? 0 : v > 4095 ? 4095 : v;
    return flip ? 4095 - v : v;
}

bool touch_read(uint16_t *x, uint16_t *y)
{
    // Pressure: X- low, Y+ pulled up; a touch pulls Y+ down through the panel.
    touch_release();
    drive(PIN_TOUCH_XM, 0);
    gpio_set_direction(PIN_TOUCH_YP, GPIO_MODE_INPUT);
    gpio_set_pull_mode(PIN_TOUCH_YP, GPIO_PULLUP_ONLY);
    esp_rom_delay_us(50);
    int p = analog_mv(PIN_TOUCH_YP, 4);
    hiz(PIN_TOUCH_YP);
    if (p < 0 || p > TOUCH_PRESS_MV) {
        touch_release();
        return false;
    }

    // X: drive X+ high, X- low, read Y+ (Y- floating).
    touch_release();
    drive(PIN_TOUCH_XP, 1);
    drive(PIN_TOUCH_XM, 0);
    esp_rom_delay_us(50);
    int xm = analog_mv(PIN_TOUCH_YP, 8);

    // Y: drive Y+ high, Y- low, read X+.
    touch_release();
    drive(PIN_TOUCH_YP, 1);
    drive(PIN_TOUCH_YM, 0);
    esp_rom_delay_us(50);
    int ym = analog_mv(PIN_TOUCH_XP, 8);
    touch_release();
    if (xm < 0 || ym < 0)
        return false;

    uint16_t sx = scale(xm, TOUCH_X_MIN_MV, TOUCH_X_MAX_MV, TOUCH_FLIP_X);
    uint16_t sy = scale(ym, TOUCH_Y_MIN_MV, TOUCH_Y_MAX_MV, TOUCH_FLIP_Y);
    *x = TOUCH_SWAP_XY ? sy : sx;
    *y = TOUCH_SWAP_XY ? sx : sy;
    return true;
}
