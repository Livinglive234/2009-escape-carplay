idf_component_register(
    SRCS "main.c" "link.c"
         "logic/jsonl.c" "logic/wheel.c" "logic/node.c"
         "hw/usb.c" "hw/mcp23017.c" "hw/can.c" "hw/touch.c" "hw/analog.c"
    INCLUDE_DIRS "." "logic" "hw"
    REQUIRES driver esp_adc esp_timer esp_driver_twai esp_driver_i2c esp_driver_gpio
)
