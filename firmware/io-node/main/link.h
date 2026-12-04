// The JSON-lines protocol with glue (docs/pi-software.md §3, I/O node), on top of usb.c.
//
// Pi -> node: hello {v}, ready, hb, mux {to: radio|pi}, touch {to: factory|pi},
//             usb {mode: stock|pi|wired-phone}, wheel {button, ms} (synthetic press),
//             phone {connected}, shutdown-ok, can-log {on} (forward every MS-CAN frame),
//             rap-end (a front door opened: retained accessory power is over).
// Node -> Pi: hello {v, fw}, ign {on}, wheel {button, ev: down|up|hold|combo}, batt {mv},
//             can {id, data} (hex), rap {on:false} (RAP over: stock now),
//             shutdown (key-off wait over: shut down now).
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "node.h"
#include "wheel.h"

#define PROTOCOL 1
#define FW_VERSION "0.1"

// Shared with main.c's control loop; take g_lock around any access.
extern SemaphoreHandle_t g_lock;
extern node_t g_node;
extern wheel_t g_wheel;
extern volatile bool g_can_log;

void link_on_line(const char *line);   // from usb.c (TinyUSB task)
void link_on_up(bool up);              // host opened / closed the port

void link_send_hello(void);
void link_send_ign(bool on);
void link_send_wheel(button_t b, wheel_ev_t ev);
void link_send_batt(uint32_t mv);
void link_send_shutdown(void);
void link_send_rap_end(void);
void link_send_can(uint32_t id, const uint8_t *data, uint8_t len, bool ext);
