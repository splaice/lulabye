#include "text.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    Partial p;
    partial_init(&p);
    unsigned char level[] = {128};
    partial_feed(&p, level, 1);
    assert(p.level > 0.49f && p.level < 0.51f);
    unsigned char maxlevel[] = {0xff, 0xff};
    partial_feed(&p, maxlevel, 2);
    assert(p.level == 1.0f);
    const char *msg = "hello text";
    unsigned char frame[4 + 64];
    frame[0] = 0xff; frame[1] = 1;
    unsigned len = (unsigned)strlen(msg);
    frame[2] = len & 255; frame[3] = len >> 8;
    memcpy(frame + 4, msg, len);
    partial_feed(&p, frame, len + 4);
    assert(strcmp(p.text, msg) == 0);
    uint32_t pixels[200 * 40];
    memset(pixels, 0, sizeof pixels);
    unsigned before = 0;
    draw_partial_text(pixels, 200, 40, p.text, 0xfff4e8, 0x1a1715, 1);
    for (unsigned i = 0; i < sizeof pixels / sizeof pixels[0]; i++)
        before += pixels[i] != 0;
    assert(before > 50);
    assert(pixels[5 * 200 + 5] == 0);
    puts("Overlay text display protocol and drawing passed");
    return 0;
}
