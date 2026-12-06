idf_component_register(
    SRCS "main.c" "logic/sighting.c"
    INCLUDE_DIRS "." "logic"
    REQUIRES esp_driver_gpio esp_wifi esp_netif nvs_flash esp_timer bt esp_driver_usb_serial_jtag
)
