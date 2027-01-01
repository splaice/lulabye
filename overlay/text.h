#ifndef LULABYE_TEXT_H
#define LULABYE_TEXT_H
#include <stddef.h>
#include <stdint.h>

typedef struct {
    char text[256];
    float level;
    int state;
    unsigned len;
    unsigned got;
    unsigned char tmp[256];
} Partial;

void partial_init(Partial *p);
void partial_feed(Partial *p, const unsigned char *data, size_t size);
void draw_partial_text(uint32_t *pixels, int w, int h, const char *text,
                       uint32_t color, uint32_t bg, int scale);
#endif
