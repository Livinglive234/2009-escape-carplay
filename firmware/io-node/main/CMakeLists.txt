# TWAI is its own component (esp_driver_twai) from ESP-IDF 5.5; before that it's in `driver`.
set(requires driver esp_adc esp_timer esp_driver_i2c esp_driver_gpio)
if("${IDF_VERSION_MAJOR}.${IDF_VERSION_MINOR}" VERSION_GREATER_EQUAL "5.5")
    list(APPEND requires esp_driver_twai)
endif()

idf_component_register(
    SRCS "main.c" "link.c"
         "logic/jsonl.c" "logic/wheel.c" "logic/node.c"
         "hw/usb.c" "hw/mcp23017.c" "hw/can.c" "hw/touch.c" "hw/analog.c"
    INCLUDE_DIRS "." "logic" "hw"
    REQUIRES ${requires}
)
