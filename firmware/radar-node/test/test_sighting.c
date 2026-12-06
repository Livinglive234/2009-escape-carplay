// Host tests for the radar node's pure logic: make -C test
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../main/logic/sighting.h"

static int checks;
#define CHECK(x) do { checks++; if (!(x)) { printf("FAIL %s:%d %s\n", __FILE__, __LINE__, #x); return 1; } } while (0)

static size_t beacon(uint8_t *f, const char *ssid)
{
    memset(f, 0, 64);
    f[0] = 0x80;                                        // management, subtype 8
    const uint8_t bssid[6] = {0x00, 0x30, 0x44, 0x11, 0x22, 0x33};
    memcpy(f + 16, bssid, 6);
    size_t l = strlen(ssid);
    f[36] = 0; f[37] = (uint8_t)l;
    memcpy(f + 38, ssid, l);
    return 38 + l;
}

int main(void)
{
    uint8_t f[128];
    sighting_t s;

    size_t len = beacon(f, "Shop\"WiFi");
    CHECK(frame_sighting(f, len, -61, 6, &s));
    CHECK(s.kind == KIND_WIFI_AP && s.mac[0] == 0x00 && s.mac[5] == 0x33);
    CHECK(strcmp(s.name, "Shop\"WiFi") == 0 && s.rssi == -61 && s.ch == 6);

    memset(f, 0, sizeof f);                             // probe request, wildcard SSID
    f[0] = 0x40;
    f[10] = 0xda; f[15] = 0x01;
    f[24] = 0; f[25] = 0;
    CHECK(frame_sighting(f, 26, -70, 1, &s));
    CHECK(s.kind == KIND_WIFI_CLIENT && s.mac[0] == 0xda && s.name[0] == 0);

    f[0] = 0x08;                                        // a data frame: ignored
    CHECK(!frame_sighting(f, 40, -70, 1, &s));
    CHECK(!frame_sighting(f, 10, -70, 1, &s));          // too short

    len = beacon(f, "x");                               // SSID length past the end: no name, no crash
    f[37] = 200;
    CHECK(frame_sighting(f, len, -50, 11, &s) && s.name[0] == 0);

    merge_t m;
    merge_init(&m);
    sighting_t a = {.kind = KIND_BLE, .mac = {1, 2, 3, 4, 5, 6}, .rssi = -80, .mfg = -1};
    merge_add(&m, &a);
    a.rssi = -55; strcpy(a.name, "Penguin"); a.mfg = 76;
    merge_add(&m, &a);
    a.rssi = -90;
    merge_add(&m, &a);
    CHECK(m.n == 1 && m.hits[0] == 3 && m.s[0].rssi == -55 && strcmp(m.s[0].name, "Penguin") == 0);
    CHECK(m.s[0].mfg == 76);
    a.kind = KIND_WIFI_AP;                              // same MAC, other kind: its own entry
    merge_add(&m, &a);
    CHECK(m.n == 2);
    for (int i = 0; i < MERGE_SLOTS + 10; i++) {
        sighting_t b = {.kind = KIND_BLE, .mac = {9, 9, 9, 9, (uint8_t)(i >> 8), (uint8_t)i}};
        merge_add(&m, &b);
    }
    CHECK(m.n == MERGE_SLOTS);

    char buf[256];
    size_t n = sighting_json(&m.s[0], m.hits[0], buf, sizeof buf);
    CHECK(n > 0 && buf[n - 1] == '\n');
    CHECK(strstr(buf, "\"kind\":\"ble\"") && strstr(buf, "\"mac\":\"01:02:03:04:05:06\""));
    CHECK(strstr(buf, "\"rssi\":-55") && strstr(buf, "\"mfg\":76") && strstr(buf, "\"n\":3"));
    strcpy(s.name, "a\"b\\c\x01");
    s.kind = KIND_WIFI_AP;
    n = sighting_json(&s, 1, buf, sizeof buf);
    CHECK(strstr(buf, "\"name\":\"a\\\"b\\\\c\\u0001\""));
    CHECK(sighting_json(&s, 1, buf, 20) == 0);          // doesn't fit: nothing

    int ch = 0;
    CHECK(parse_command("{\"t\":\"lock\",\"ch\":11}", &ch) == CMD_LOCK && ch == 11);
    CHECK(parse_command("{\"ch\": 6, \"t\": \"lock\"}", &ch) == CMD_LOCK && ch == 6);
    CHECK(parse_command("{\"t\":\"lock\",\"ch\":14}", &ch) == CMD_NONE);
    CHECK(parse_command("{\"t\":\"lock\"}", &ch) == CMD_NONE);
    CHECK(parse_command("{\"t\":\"hop\"}", &ch) == CMD_HOP);
    CHECK(parse_command("garbage", &ch) == CMD_NONE);

    printf("%d checks, 0 failures\n", checks);
    return 0;
}
