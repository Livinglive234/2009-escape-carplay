#include "mcp23017.h"

#include "driver/i2c_master.h"
#include "esp_log.h"

static const char *TAG = "mcp23017";
static i2c_master_dev_handle_t s_dev;
static int32_t s_last = -1;

#define REG_IODIRA 0x00
#define REG_OLATA  0x14

static bool reg_write(uint8_t reg, uint8_t a, uint8_t b)
{
    uint8_t buf[3] = {reg, a, b};       // IOCON.BANK=0: A then B, sequential
    return i2c_master_transmit(s_dev, buf, sizeof buf, 20) == ESP_OK;
}

bool mcp23017_init(int sda, int scl, uint8_t addr)
{
    i2c_master_bus_config_t bus_cfg = {
        .i2c_port = -1, .sda_io_num = sda, .scl_io_num = scl,
        .clk_source = I2C_CLK_SRC_DEFAULT, .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    i2c_master_bus_handle_t bus;
    if (i2c_new_master_bus(&bus_cfg, &bus) != ESP_OK)
        return false;
    i2c_device_config_t dev_cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7, .device_address = addr, .scl_speed_hz = 400000,
    };
    if (i2c_master_bus_add_device(bus, &dev_cfg, &s_dev) != ESP_OK)
        return false;
    // Outputs off first, then make them outputs (no glitch on).
    if (!reg_write(REG_OLATA, 0, 0) || !reg_write(REG_IODIRA, 0, 0)) {
        ESP_LOGE(TAG, "not answering at 0x%02x", addr);
        return false;
    }
    s_last = 0;
    return true;
}

bool mcp23017_write(uint16_t bits)
{
    if (!s_dev)
        return false;
    if ((int32_t)bits == s_last)
        return true;
    if (!reg_write(REG_OLATA, bits & 0xff, bits >> 8)) {
        s_last = -1;                     // retry next time
        return false;
    }
    s_last = bits;
    return true;
}
