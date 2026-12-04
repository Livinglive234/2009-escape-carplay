#include "jsonl.h"

#include <ctype.h>
#include <stdlib.h>
#include <string.h>

// Find the value after "key": at the top level of a flat object. Returns NULL if not found.
static const char *find_value(const char *line, const char *key)
{
    size_t klen = strlen(key);
    const char *p = line;
    bool in_str = false;
    while (*p) {
        if (*p == '\\' && in_str && p[1]) {
            p += 2;
            continue;
        }
        if (*p == '"') {
            if (!in_str && strncmp(p + 1, key, klen) == 0 && p[1 + klen] == '"') {
                const char *q = p + 2 + klen;
                while (isspace((unsigned char)*q))
                    q++;
                if (*q == ':') {
                    q++;
                    while (isspace((unsigned char)*q))
                        q++;
                    return q;
                }
            }
            in_str = !in_str;
        }
        p++;
    }
    return NULL;
}

bool jsonl_str(const char *line, const char *key, char *out, size_t out_len)
{
    const char *v = find_value(line, key);
    if (!v || *v != '"' || out_len == 0)
        return false;
    v++;
    size_t n = 0;
    while (*v && *v != '"') {
        char c = *v++;
        if (c == '\\' && *v) {
            c = *v++;
            if (c == 'n') c = '\n';
            else if (c == 't') c = '\t';
        }
        if (n + 1 < out_len)
            out[n++] = c;
    }
    out[n] = '\0';
    return *v == '"';
}

bool jsonl_int(const char *line, const char *key, long *out)
{
    const char *v = find_value(line, key);
    if (!v || !(*v == '-' || isdigit((unsigned char)*v)))
        return false;
    *out = strtol(v, NULL, 10);
    return true;
}

bool jsonl_bool(const char *line, const char *key, bool *out)
{
    const char *v = find_value(line, key);
    if (!v)
        return false;
    if (strncmp(v, "true", 4) == 0) { *out = true; return true; }
    if (strncmp(v, "false", 5) == 0) { *out = false; return true; }
    return false;
}

bool jsonl_is(const char *line, const char *type)
{
    char t[24];
    return jsonl_str(line, "t", t, sizeof t) && strcmp(t, type) == 0;
}
