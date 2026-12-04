// SPDX-License-Identifier: GPL-2.0-only
// Input is the previous Linux-compatible ramoops console. Never replay unrelated
// records. The host independently verifies ID, declared byte length and CRC32.
#include <stdio.h>
#include <string.h>

static unsigned char ring[2 * 1024 * 1024 + 1];
int main(void)
{
    size_t size = fread(ring, 1, sizeof ring, stdin);
    size_t start = size, end = size;
    int sealed = 0, saw_begin = 0;
    if (ferror(stdin) || size == sizeof ring) return 4;
    for (size_t i = 0; i < size;) {
        unsigned char *nl = memchr(ring + i, '\n', size - i);
        size_t next = nl ? (size_t)(nl - ring) + 1 : size, n = next - i;
        if (n >= 11 && !memcmp(ring + i, "UFD1 BEGIN ", 11)) {
            saw_begin = 1;
            start = i;
            sealed = 0; // even a torn newer run supersedes an older complete one
        } else if (start < i && !sealed) {
            if (nl && n == 26 && !memcmp(ring + i, "UFD1 END ", 9)) {
                end = next;
                sealed = 1;
            } else if (n < 5 || memcmp(ring + i, "UFD|", 4)) {
                start = size;
            }
        }
        i = next;
    }
    if (!saw_begin) return 2;
    if (!sealed || end - start > 65536 + 192) return 3;
    return fwrite(ring + start, 1, end - start, stdout) != end - start || fflush(stdout) == EOF;
}
