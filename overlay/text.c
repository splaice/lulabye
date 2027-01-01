#include "text.h"
#include "render.h"
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_MULTIPLE_MASTERS_H
#include <hb-ft.h>
#include <math.h>
#include <stdlib.h>
#include <string.h>

// The same Latin faces for every desktop, without a font lookup or disk cache.
static const unsigned char fraunces[] = {
#embed "fonts/fraunces.woff2"
};
static const unsigned char manrope[] = {
#embed "fonts/manrope.woff2"
};

void partial_init(Partial *p) { memset(p, 0, sizeof *p); }

// 00..FE = level, FF FF = maximum, FF 01 lo hi = UTF-8 replacement.
// Consume oversized packets in full so their payload never becomes levels.
void partial_feed(Partial *p, const unsigned char *data, size_t size) {
  for (size_t i = 0; i < size; i++) {
    unsigned char b = data[i];
    switch (p->state) {
    case 0:
      if (b == 255)
        p->state = 1;
      else
        p->level = b / 255.f;
      break;
    case 1:
      if (b == 255)
        p->level = 1.f;
      p->state = b == 1 ? 2 : 0;
      break;
    case 2:
      p->len = b;
      p->state = 3;
      break;
    case 3:
      p->len |= (unsigned)b << 8;
      p->got = 0;
      if (!p->len)
        p->text[0] = 0;
      p->state = p->len ? 4 : 0;
      break;
    case 4:
      if (p->len < sizeof p->text)
        p->tmp[p->got] = b;
      if (++p->got == p->len) {
        if (p->len < sizeof p->text) {
          memcpy(p->text, p->tmp, p->len);
          p->text[p->len] = 0;
        }
        p->state = 0;
      }
      break;
    }
  }
}

struct Caption {
  FT_Library library;
  FT_Face face;
  hb_font_t *font;
  hb_buffer_t *line;
  int w, h, scale, limit, width, word, shift;
  bool blood;
  float changed;
  char text[PARTIAL_CAPACITY];
  uint8_t mask[];
};

void caption_free(Caption *c) {
  if (!c)
    return;
  if (c->line)
    hb_buffer_destroy(c->line);
  if (c->font)
    hb_font_destroy(c->font);
  if (c->face)
    FT_Done_Face(c->face);
  if (c->library)
    FT_Done_FreeType(c->library);
  free(c);
}

Caption *caption_new(int w, int h, int scale, bool blood) {
  if ((scale != 1 && scale != 2) || w < 48 * scale || w > 32768 ||
      h < 16 * scale || h > 32768)
    return NULL;
  int limit = w - (w < 400 * scale ? w / 4 : 100 * scale);
  if (limit > 1000 * scale)
    limit = 1000 * scale;
  Caption *c = calloc(1, sizeof *c + limit * 28 * scale);
  if (!c)
    return NULL;
  c->w = w;
  c->h = h;
  c->scale = scale;
  c->limit = limit;
  c->blood = blood;
  if (FT_Init_FreeType(&c->library) ||
      FT_New_Memory_Face(c->library, blood ? fraunces : manrope,
                         blood ? sizeof fraunces : sizeof manrope, 0, &c->face))
    goto fail;
  FT_Fixed weight = 650 << 16; // Manrope's only variable axis
  if (!blood && FT_Set_Var_Design_Coordinates(c->face, 1, &weight))
    goto fail;
  int size = ((blood ? 21 : 19) - (w < 390 * scale ? 2 : 0)) * scale;
  if (size > h - 3 * scale)
    size = h - 3 * scale;
  if (FT_Set_Pixel_Sizes(c->face, 0, size))
    goto fail;
  c->font = hb_ft_font_create_referenced(c->face);
  c->line = hb_buffer_create();
  if (!c->font || !hb_buffer_allocation_successful(c->line))
    goto fail;
  hb_ft_font_set_load_flags(c->font, FT_LOAD_NO_HINTING);
  return c;
fail:
  caption_free(c);
  return NULL;
}

// Keep fractional advances (26.6) until positioning each grayscale bitmap.
static void glyph(Caption *c, unsigned id, int x, int y) {
  if (FT_Load_Glyph(c->face, id, FT_LOAD_RENDER | FT_LOAD_NO_HINTING))
    return;
  const FT_GlyphSlot g = c->face->glyph;
  const FT_Bitmap *b = &g->bitmap;
  if (b->pixel_mode != FT_PIXEL_MODE_GRAY)
    return;
  int left = (x + 32) / 64 + g->bitmap_left;
  int baseline = 14 * c->scale + (c->face->size->metrics.y_ppem + 1) / 3;
  int top = baseline - (y + 32) / 64 - g->bitmap_top;
  for (int j = 0; j < (int)b->rows; j++) {
    if (top + j < 0 || top + j >= 28 * c->scale)
      continue;
    for (int i = 0; i < (int)b->width; i++) {
      if (left + i < 0 || left + i >= c->width)
        continue;
      uint8_t *a = &c->mask[(top + j) * c->width + left + i];
      unsigned coverage = b->buffer[j * b->pitch + i];
      *a += (255 - *a) * coverage / 255;
    }
  }
}

static void layout(Caption *c) {
  c->width = 0;
  if (!*c->text)
    return;
  hb_buffer_reset(c->line);
  hb_buffer_add_utf8(c->line, c->text, -1, 0, -1);
  hb_buffer_set_direction(c->line, HB_DIRECTION_LTR);
  hb_buffer_set_script(c->line, HB_SCRIPT_LATIN);
  hb_buffer_set_language(c->line, hb_language_from_string("en", -1));
  hb_shape(c->font, c->line, NULL, 0);
  unsigned n;
  const hb_glyph_info_t *info = hb_buffer_get_glyph_infos(c->line, &n);
  const hb_glyph_position_t *pos = hb_buffer_get_glyph_positions(c->line, NULL);
  if (!n || !info || !pos || !hb_buffer_allocation_successful(c->line))
    return;

  // Fit the newest whole words. For an overlong identifier, keep its tail
  // starting at a complete glyph cluster, never in the middle of a byte
  // sequence.
  const int pad = 2 * c->scale * 64, budget = c->limit * 64 - 2 * pad;
  int advance = 0;
  for (unsigned i = 0; i < n; i++)
    advance += pos[i].x_advance;
  unsigned first = 0;
  int prefix = 0;
  unsigned ellipsis = FT_Get_Char_Index(c->face, 0x2026);
  if (advance > budget) {
    prefix = hb_font_get_glyph_h_advance(c->font, ellipsis);
    if (prefix > budget / 2)
      prefix = 0;
    while (first < n &&
           (advance + prefix > budget ||
            (first && info[first].cluster == info[first - 1].cluster)))
      advance -= pos[first++].x_advance;
    if (first == n)
      return;
    if (c->text[info[first].cluster - 1] != ' ') {
      for (unsigned i = first; i + 1 < n; i++) {
        if (c->text[info[i].cluster] == ' ') {
          while (first <= i)
            advance -= pos[first++].x_advance;
          break;
        }
      }
    }
  }
  if (advance <= 0 || advance + prefix > budget)
    return;
  c->width = (advance + prefix + 2 * pad + 63) / 64;
  memset(c->mask, 0, c->width * 28 * c->scale);
  if (prefix)
    glyph(c, ellipsis, pad, 0);
  int pen = pad + prefix;
  c->word = pen / 64;
  for (unsigned i = first; i < n; i++) {
    glyph(c, info[i].codepoint, pen + pos[i].x_offset, pos[i].y_offset);
    pen += pos[i].x_advance;
    if (c->text[info[i].cluster] == ' ')
      c->word = pen / 64;
  }
}

void caption_draw(Caption *c, uint32_t *pixels, const char *text, float time) {
  if (!c || !pixels || !text)
    return;
  size_t n = strlen(text);
  // The driver sends a bounded byte suffix, possibly starting inside a rune.
  if (n >= sizeof c->text)
    text += n - (sizeof c->text - 1);
  while ((*text & 0xc0) == 0x80 || *text == ' ')
    text++;
  n = strlen(text);
  while (n && text[n - 1] == ' ')
    n--;
  if (strlen(c->text) != n || memcmp(c->text, text, n)) {
    memcpy(c->text, text, n);
    c->text[n] = 0;
    int previous = c->width;
    layout(c);
    c->changed = time;
    c->shift = previous ? (c->width - previous) / 2 : 0;
    int bound = 28 * c->scale;
    if (bound > (c->limit - c->width) / 2)
      bound = (c->limit - c->width) / 2;
    if (c->shift > bound)
      c->shift = bound;
    if (c->shift < -bound)
      c->shift = -bound;
  }
  if (!c->width)
    return;
  float age = fmaxf(0, time - c->changed);
  float u = fminf(1, age / .18f);
  int left =
      (c->w - c->width) / 2 + lroundf(c->shift * (1 - u * u * (3 - 2 * u)));
  lb_caption(pixels, c->w * c->h, c->mask, c->width * 28 * c->scale, c->w, c->h,
             c->scale, c->width, c->word, left, c->blood, time, age);
}
