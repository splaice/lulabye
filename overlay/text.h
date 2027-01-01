#ifndef LULABYE_TEXT_H
#define LULABYE_TEXT_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

enum { PARTIAL_CAPACITY = 256 };
typedef struct {
  char text[PARTIAL_CAPACITY];
  float level;
  int state;
  unsigned len;
  unsigned got;
  unsigned char tmp[PARTIAL_CAPACITY];
} Partial;

void partial_init(Partial *p);
void partial_feed(Partial *p, const unsigned char *data, size_t size);
// One layout cache per bottom strip, in physical pixels. A null cache leaves
// the capture animation running without captions.
typedef struct Caption Caption;
Caption *caption_new(int w, int h, int scale, bool blood);
void caption_free(Caption *caption);
void caption_draw(Caption *caption, uint32_t *pixels, const char *text,
                  float time);
#endif
