// Radar node (plan §3, wireless radar): what a sighting is, how a Wi-Fi management frame turns
// into one, how sightings are merged before they go to the Pi, and the JSON line for each.
// Pure C, no ESP-IDF: host-tested in test/.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum kind { KIND_WIFI_AP = 0, KIND_WIFI_CLIENT = 1, KIND_BLE = 2 };

typedef struct {
    uint8_t kind;          // enum kind
    uint8_t mac[6];
    int8_t rssi;           // dBm
    uint8_t ch;            // Wi-Fi channel (0 for BLE)
    char name[33];         // SSID (AP: its network; client: the network it probes for) or BLE name
    int32_t mfg;           // BLE manufacturer (company) id, or -1
} sighting_t;

// A received 802.11 frame (from the 802.11 header on) -> a sighting. Beacons and probe
// responses: the access point (addr3, its SSID). Probe requests: the client (addr2, the SSID it
// asks for, "" for any). Anything else: false.
bool frame_sighting(const uint8_t *frame, size_t len, int8_t rssi, uint8_t ch, sighting_t *out);

// Merging: the same device and kind seen many times in a window becomes one line, with its
// strongest signal and any name seen. Fixed size; when full, new devices are dropped until the
// next flush.
#define MERGE_SLOTS 160
typedef struct {
    sighting_t s[MERGE_SLOTS];
    uint16_t hits[MERGE_SLOTS];
    size_t n;
} merge_t;

void merge_init(merge_t *m);
void merge_add(merge_t *m, const sighting_t *s);

// Commands from the Pi, one JSON line each (parsed loosely, no JSON library):
//   {"t":"lock","ch":6}  stay on Wi-Fi channel 6 (hunting one device)
//   {"t":"hop"}          back to hopping channels 1-13
typedef enum { CMD_NONE = 0, CMD_LOCK, CMD_HOP } cmd_t;
cmd_t parse_command(const char *line, int *ch);

// {"t":"seen","kind":"ap|client|ble","mac":"aa:bb:..","rssi":-60,"ch":6,"name":"..","mfg":76,"n":3}
// Returns the length written (without the NUL), or 0 if it didn't fit.
size_t sighting_json(const sighting_t *s, uint16_t hits, char *buf, size_t size);
