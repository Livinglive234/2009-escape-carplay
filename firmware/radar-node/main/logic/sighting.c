#include "sighting.h"

#include <stdio.h>
#include <string.h>

static void copy_ssid(const uint8_t *ies, size_t len, char *name)
{
    name[0] = 0;
    size_t i = 0;
    while (i + 2 <= len) {
        uint8_t id = ies[i], l = ies[i + 1];
        if (i + 2 + l > len)
            return;
        if (id == 0) {                                  // SSID element
            size_t n = l < 32 ? l : 32;
            memcpy(name, ies + i + 2, n);
            name[n] = 0;
            return;
        }
        i += 2 + l;
    }
}

bool frame_sighting(const uint8_t *f, size_t len, int8_t rssi, uint8_t ch, sighting_t *out)
{
    if (len < 24)
        return false;
    uint8_t type = (f[0] >> 2) & 3, subtype = (f[0] >> 4) & 0xF;
    if (type != 0)                                      // management frames only
        return false;
    memset(out, 0, sizeof *out);
    out->rssi = rssi;
    out->ch = ch;
    out->mfg = -1;
    if (subtype == 8 || subtype == 5) {                 // beacon, probe response
        if (len < 36)
            return false;
        out->kind = KIND_WIFI_AP;
        memcpy(out->mac, f + 16, 6);                    // addr3: BSSID
        copy_ssid(f + 36, len - 36, out->name);         // after timestamp, interval, capability
        return true;
    }
    if (subtype == 4) {                                 // probe request
        out->kind = KIND_WIFI_CLIENT;
        memcpy(out->mac, f + 10, 6);                    // addr2: the client
        copy_ssid(f + 24, len - 24, out->name);
        return true;
    }
    return false;
}

static const char *value_after(const char *line, const char *key)
{
    const char *p = strstr(line, key);
    if (!p)
        return NULL;
    p += strlen(key);
    while (*p == ' ' || *p == ':' || *p == '"')
        p++;
    return p;
}

cmd_t parse_command(const char *line, int *ch)
{
    const char *t = value_after(line, "\"t\"");
    if (!t)
        return CMD_NONE;
    if (strncmp(t, "hop", 3) == 0)
        return CMD_HOP;
    if (strncmp(t, "lock", 4) == 0) {
        const char *c = value_after(line, "\"ch\"");
        int v = 0;
        while (c && *c >= '0' && *c <= '9')
            v = v * 10 + (*c++ - '0');
        if (v < 1 || v > 13)
            return CMD_NONE;
        *ch = v;
        return CMD_LOCK;
    }
    return CMD_NONE;
}

void merge_init(merge_t *m) { m->n = 0; }

void merge_add(merge_t *m, const sighting_t *s)
{
    for (size_t i = 0; i < m->n; i++) {
        sighting_t *e = &m->s[i];
        if (e->kind == s->kind && memcmp(e->mac, s->mac, 6) == 0) {
            if (s->rssi > e->rssi) {
                e->rssi = s->rssi;
                e->ch = s->ch;
            }
            if (!e->name[0] && s->name[0])
                memcpy(e->name, s->name, sizeof e->name);
            if (e->mfg < 0)
                e->mfg = s->mfg;
            if (m->hits[i] < 0xFFFF)
                m->hits[i]++;
            return;
        }
    }
    if (m->n < MERGE_SLOTS) {
        m->s[m->n] = *s;
        m->hits[m->n] = 1;
        m->n++;
    }
}

static const char *kind_name(uint8_t k)
{
    return k == KIND_WIFI_AP ? "ap" : k == KIND_WIFI_CLIENT ? "client" : "ble";
}

size_t sighting_json(const sighting_t *s, uint16_t hits, char *buf, size_t size)
{
    char name[33 * 6 + 1];                              // worst case: every byte as \u00XX
    size_t o = 0;
    for (size_t i = 0; s->name[i] && i < 32; i++) {
        unsigned char c = (unsigned char)s->name[i];
        if (c == '"' || c == '\\') {
            name[o++] = '\\';
            name[o++] = (char)c;
        } else if (c < 0x20 || c >= 0x7F) {
            o += (size_t)snprintf(name + o, sizeof name - o, "\\u%04x", c);
        } else {
            name[o++] = (char)c;
        }
    }
    name[o] = 0;
    int n = snprintf(buf, size,
                     "{\"t\":\"seen\",\"kind\":\"%s\",\"mac\":\"%02x:%02x:%02x:%02x:%02x:%02x\","
                     "\"rssi\":%d,\"ch\":%u,\"name\":\"%s\",\"mfg\":%ld,\"n\":%u}\n",
                     kind_name(s->kind), s->mac[0], s->mac[1], s->mac[2], s->mac[3], s->mac[4],
                     s->mac[5], s->rssi, s->ch, name, (long)s->mfg, hits);
    return n > 0 && (size_t)n < size ? (size_t)n : 0;
}
