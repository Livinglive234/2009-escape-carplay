// The node's USB device: CDC-ACM (JSON lines to and from glue) + HID touchscreen (Pi mode).
// Serial number "escapi-io-node", so a udev rule can name it /dev/io-node.
#pragma once

#include <stdbool.h>
#include <stdint.h>

typedef void (*usb_line_cb)(const char *line);       // one received line, without the newline
typedef void (*usb_link_cb)(bool up);                // host opened (DTR set) / closed the port

void usb_init(usb_line_cb on_line, usb_link_cb on_link);
// Send one line (a newline is appended). Dropped if the host isn't listening.
void usb_send_line(const char *line);
// Touchscreen report: touched or not, x/y 0..4095. Sends only on change.
void usb_touch(bool touched, uint16_t x, uint16_t y);
