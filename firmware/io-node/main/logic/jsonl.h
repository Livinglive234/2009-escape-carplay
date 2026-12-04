// Minimal JSON-lines helpers for the Pi link: flat objects only ({"t":"mux","to":"pi"}).
// Pure C, no allocation; compiled into the firmware and the host tests.
#pragma once

#include <stdbool.h>
#include <stddef.h>

// Copy the string value of `key` into out (NUL-terminated). Returns false if absent/not a string.
bool jsonl_str(const char *line, const char *key, char *out, size_t out_len);
// Integer value of `key`. Returns false if absent or not a number.
bool jsonl_int(const char *line, const char *key, long *out);
// Boolean value of `key` (true/false). Returns false if absent.
bool jsonl_bool(const char *line, const char *key, bool *out);
// True if the line's "t" equals `type`.
bool jsonl_is(const char *line, const char *type);
