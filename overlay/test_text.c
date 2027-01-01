#include "render.h"
#include "text.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void stream(void) {
  Partial p;
  partial_init(&p);
  const unsigned char packet[] = "\200\xff\xff\xff\x01\x05\x00"
                                 "café";
  for (size_t i = 0; i < sizeof packet - 1; i++) {
    assert(!p.text[0]);
    partial_feed(&p, packet + i, 1);
    if (!i)
      assert(p.level > .49f && p.level < .51f);
  }
  assert(p.level == 1 && !strcmp(p.text, "café"));
  // Even embedded control bytes inside an oversized frame remain data.
  unsigned char big[304] = {255, 1, 44, 1};
  big[298] = 255;
  big[299] = 1;
  partial_feed(&p, big, sizeof big);
  assert(!p.state && p.level == 1 && !strcmp(p.text, "café"));
  const unsigned char clear[] = {255, 1, 0, 0, 0};
  partial_feed(&p, clear, sizeof clear);
  assert(!p.text[0] && !p.level);
}

static void render(int scale, bool blood, int width, int height) {
  int w = width * scale, h = height * scale, n = w * h;
  size_t bytes = n * sizeof(uint32_t);
  uint32_t *mem = calloc(n + 2, sizeof *mem), *copy = calloc(n, sizeof *copy);
  Caption *c = caption_new(w, h, scale, blood);
  assert(c && mem && copy);
  uint32_t *px = mem + 1;
  mem[0] = mem[n + 1] = 0x12345678;
  caption_draw(c, px, "", 0);
  assert(!memcmp(copy, px, bytes));
  const char *word = "Light café";
  caption_draw(c, px, word, 0);
  memcpy(copy, px, bytes);
  memset(px, 0, bytes);
  caption_draw(c, px, word, 1);
  assert(memcmp(copy, px, bytes));
  int ink = 0, shadow = 0;
  for (int i = 0; i < n; i++) {
    uint32_t p = px[i], a = p >> 24;
    for (int shift = 0; shift < 24; shift += 8)
      assert(((p >> shift) & 255) <= a);
    ink += a == 255 && ((p >> 16) & 255) > 240;
    shadow += a > 210 && ((p >> 16) & 255) < 40;
  }
  assert(ink > 10 * scale * scale && shadow > 75 * scale * scale);
  memcpy(copy, px, bytes);
  memset(px, 0, bytes);
  caption_draw(c, px, "\xa9 Light café  ", 1);
  assert(!memcmp(copy, px, bytes));

  // A correction must replace the old mask, even if its byte count matches.
  memset(px, 0, bytes);
  caption_draw(c, px, "Light Cafe!", 1);
  assert(memcmp(copy, px, bytes));
  char phrase[400];
  memset(phrase, 'W', sizeof phrase);
  strcpy(phrase + 380, " latest word");
  caption_draw(c, px, phrase, 2);
  memset(px, 0, bytes);
  caption_draw(c, px, phrase, 3);
  memcpy(copy, px, bytes);
  memset(px, 0, bytes);
  memset(phrase, 'M', 380);
  caption_draw(c, px, phrase, 2);
  memset(px, 0, bytes);
  caption_draw(c, px, phrase, 3);
  assert(!memcmp(copy, px, bytes)); // Same visible tail.
  memset(px, 0, bytes);
  memset(copy, 0, bytes);
  caption_draw(c, px, phrase + 381, 4);
  assert(memcmp(copy, px, bytes));
  memset(px, 0, bytes);
  caption_draw(c, px, "   ", 5);
  assert(!memcmp(copy, px, bytes));
  memset(phrase, 'g', sizeof phrase - 1);
  phrase[sizeof phrase - 1] = 0;
  caption_draw(c, px, phrase, 125);
  assert(memcmp(copy, px, bytes));
  assert(mem[0] == 0x12345678 && mem[n + 1] == 0x12345678);
  caption_free(c);
  free(copy);
  free(mem);
}

int main(void) {
  stream();
  assert(!caption_new(800, 40, 0, false));
  assert(!caption_new(47, 40, 1, false));
  uint32_t px[40] = {0};
  uint8_t mask[28] = {0};
  assert(!lb_caption(px, 39, mask, 28, 1, 40, 1, 1, 0, 0, 0, 1, 0));
  assert(!lb_caption(px, 40, mask, 27, 1, 40, 1, 1, 0, 0, 0, 1, 0));
  assert(!lb_caption(px, 40, mask, 28, 1, 40, 1, 1, 0, 1, 0, 1, 0));
  assert(!lb_caption(px, 40, mask, 28, 1, 40, 1, 1, 0, 0, 0, NAN, 0));
  for (int s = 1; s <= 2; s++)
    for (int b = 0; b <= 1; b++) {
      render(s, b, 800, b ? 64 : 40);
      render(s, b, 230, 40);
      render(s, b, 48, 16);
    }
  puts("Live text framing, layout, animation and compositing passed");
}
