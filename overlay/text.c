#include "text.h"
#include <string.h>

/* 3x5 text font; lowercase maps to uppercase. */
static const unsigned char FONT[95][5] = {
    {0, 0, 0, 0, 0}, /*   */
    {2, 2, 2, 0, 2}, /* ! */
    {5, 5, 0, 0, 0}, /* " */
    {5, 7, 5, 7, 5}, /* # */
    {3, 6, 2, 3, 6}, /* $ */
    {5, 1, 2, 4, 5}, /* % */
    {2, 5, 2, 5, 3}, /* & */
    {2, 2, 0, 0, 0}, /* ' */
    {2, 4, 4, 4, 2}, /* ( */
    {2, 1, 1, 1, 2}, /* ) */
    {5, 2, 5, 0, 0}, /* * */
    {0, 2, 7, 2, 0}, /* + */
    {0, 0, 0, 2, 4}, /* , */
    {0, 0, 7, 0, 0}, /* - */
    {0, 0, 0, 0, 2}, /* . */
    {1, 1, 2, 4, 4}, /* / */
    {7, 5, 5, 5, 7}, /* 0 */
    {2, 6, 2, 2, 7}, /* 1 */
    {6, 1, 2, 4, 7}, /* 2 */
    {6, 1, 2, 1, 6}, /* 3 */
    {5, 5, 7, 1, 1}, /* 4 */
    {7, 4, 6, 1, 6}, /* 5 */
    {3, 4, 7, 5, 7}, /* 6 */
    {7, 1, 2, 2, 2}, /* 7 */
    {7, 5, 7, 5, 7}, /* 8 */
    {7, 5, 7, 1, 6}, /* 9 */
    {0, 2, 0, 2, 0}, /* : */
    {0, 2, 0, 2, 4}, /* ; */
    {1, 2, 4, 2, 1}, /* < */
    {0, 7, 0, 7, 0}, /* = */
    {4, 2, 1, 2, 4}, /* > */
    {6, 1, 2, 0, 2}, /* ? */
    {2, 5, 7, 4, 3}, /* @ */
    {2, 5, 7, 5, 5}, /* A */
    {6, 5, 6, 5, 6}, /* B */
    {3, 4, 4, 4, 3}, /* C */
    {6, 5, 5, 5, 6}, /* D */
    {7, 4, 6, 4, 7}, /* E */
    {7, 4, 6, 4, 4}, /* F */
    {3, 4, 5, 5, 3}, /* G */
    {5, 5, 7, 5, 5}, /* H */
    {7, 2, 2, 2, 7}, /* I */
    {1, 1, 1, 5, 2}, /* J */
    {5, 5, 6, 5, 5}, /* K */
    {4, 4, 4, 4, 7}, /* L */
    {5, 7, 7, 5, 5}, /* M */
    {6, 5, 5, 5, 5}, /* N */
    {2, 5, 5, 5, 2}, /* O */
    {6, 5, 6, 4, 4}, /* P */
    {2, 5, 5, 7, 3}, /* Q */
    {6, 5, 6, 5, 5}, /* R */
    {3, 4, 2, 1, 6}, /* S */
    {7, 2, 2, 2, 2}, /* T */
    {5, 5, 5, 5, 7}, /* U */
    {5, 5, 5, 5, 2}, /* V */
    {5, 5, 7, 7, 5}, /* W */
    {5, 5, 2, 5, 5}, /* X */
    {5, 5, 2, 2, 2}, /* Y */
    {7, 1, 2, 4, 7}, /* Z */
    {6, 4, 4, 4, 6}, /* [ */
    {7, 5, 5, 5, 7}, /* \ */
    {3, 1, 1, 1, 3}, /* ] */
    {2, 5, 0, 0, 0}, /* ^ */
    {0, 0, 0, 0, 7}, /* _ */
    {4, 2, 0, 0, 0}, /* ` */
    {2, 5, 7, 5, 5}, /* a */
    {6, 5, 6, 5, 6}, /* b */
    {3, 4, 4, 4, 3}, /* c */
    {6, 5, 5, 5, 6}, /* d */
    {7, 4, 6, 4, 7}, /* e */
    {7, 4, 6, 4, 4}, /* f */
    {3, 4, 5, 5, 3}, /* g */
    {5, 5, 7, 5, 5}, /* h */
    {7, 2, 2, 2, 7}, /* i */
    {1, 1, 1, 5, 2}, /* j */
    {5, 5, 6, 5, 5}, /* k */
    {4, 4, 4, 4, 7}, /* l */
    {5, 7, 7, 5, 5}, /* m */
    {6, 5, 5, 5, 5}, /* n */
    {2, 5, 5, 5, 2}, /* o */
    {6, 5, 6, 4, 4}, /* p */
    {2, 5, 5, 7, 3}, /* q */
    {6, 5, 6, 5, 5}, /* r */
    {3, 4, 2, 1, 6}, /* s */
    {7, 2, 2, 2, 2}, /* t */
    {5, 5, 5, 5, 7}, /* u */
    {5, 5, 5, 5, 2}, /* v */
    {5, 5, 7, 7, 5}, /* w */
    {5, 5, 2, 5, 5}, /* x */
    {5, 5, 2, 2, 2}, /* y */
    {7, 1, 2, 4, 7}, /* z */
    {7, 5, 5, 5, 7}, /* { */
    {2, 2, 2, 2, 2}, /* | */
    {7, 5, 5, 5, 7}, /* } */
    {0, 3, 6, 0, 0}, /* ~ */
};

void partial_init(Partial *p) {
    memset(p, 0, sizeof *p);
}

static void finish_text(Partial *p) {
    unsigned n = p->got < sizeof p->text - 1 ? p->got : sizeof p->text - 1;
    memcpy(p->text, p->tmp, n);
    p->text[n] = 0;
}

/* Stream protocol: 0..254 raw level; FF FF level=1.0; FF 01 len_lo len_hi
   followed by UTF-8 bytes replaces the partial text. */
void partial_feed(Partial *p, const unsigned char *data, size_t size) {
    for (size_t i = 0; i < size; i++) {
        unsigned char b = data[i];
        if (p->state == 0) {
            if (b == 0xff) p->state = 1;
            else p->level = b / 255.f;
        } else if (p->state == 1) {
            if (b == 0xff) { p->level = 1.f; p->state = 0; }
            else if (b == 1) p->state = 2;
            else p->state = 0;
        } else if (p->state == 2) {
            p->len = b; p->state = 3;
        } else if (p->state == 3) {
            p->len |= (unsigned)b << 8;
            if (p->len > sizeof p->tmp) p->len = sizeof p->tmp;
            p->got = 0;
            if (p->len == 0) { finish_text(p); p->state = 0; }
            else p->state = 4;
        } else if (p->state == 4) {
            p->tmp[p->got++] = b;
            if (p->got == p->len) { finish_text(p); p->state = 0; }
        }
    }
}

static void put_pixel(uint32_t *dst, uint32_t color, unsigned alpha) {
    if (alpha == 0) return;
    unsigned sr = ((color >> 16) & 255) * alpha / 255;
    unsigned sg = ((color >> 8) & 255) * alpha / 255;
    unsigned sb = (color & 255) * alpha / 255;
    unsigned da = *dst >> 24;
    unsigned dr = *dst & 255, dg = (*dst >> 8) & 255, db = (*dst >> 16) & 255;
    unsigned inv = 255 - alpha;
    unsigned oa = alpha + da * inv / 255;
    unsigned or_ = sr + dr * inv / 255;
    unsigned og = sg + dg * inv / 255;
    unsigned ob = sb + db * inv / 255;
    if (or_ > oa) or_ = oa;
    if (og > oa) og = oa;
    if (ob > oa) ob = oa;
    *dst = (oa << 24) | (or_ << 16) | (og << 8) | ob;
}

static unsigned glyph_row(unsigned char ch, int row) {
    if (ch < 32 || ch > 126) ch = '?';
    if (ch >= 'a' && ch <= 'z') ch -= 32;
    return FONT[ch - 32][row];
}

void draw_partial_text(uint32_t *pixels, int w, int h, const char *text,
                       uint32_t color, uint32_t bg, int scale) {
    if (!pixels || !text || !*text || w < 8 || h < 8 || scale < 1) return;
    size_t len = strlen(text);
    int px = 2 * scale;
    int advance = 4 * px;
    int max_chars = (w - 4 * scale) / advance;
    if (max_chars < 1) return;
    const char *shown = text;
    size_t shown_len = len;
    if ((int)len > max_chars) {
        shown_len = max_chars;
        shown = text + len - shown_len;
    }
    int tw = (int)shown_len * advance - px;
    int bar_h = 5 * px + 2 * scale;
    int x0 = (w - tw) / 2;
    int y0 = (h - bar_h) / 2;
    int pad = 2 * scale;
    for (int y = y0 - pad; y < y0 + 5 * px + pad; y++) {
        if (y < 0 || y >= h) continue;
        for (int x = x0 - pad; x < x0 + tw + pad; x++) {
            if (x < 0 || x >= w) continue;
            put_pixel(pixels + y * w + x, bg, 210);
        }
    }
    int x = x0;
    for (size_t i = 0; i < shown_len; i++, x += advance) {
        unsigned char ch = (unsigned char)shown[i];
        for (int row = 0; row < 5; row++) {
            unsigned bits = glyph_row(ch, row);
            for (int col = 0; col < 3; col++) {
                if (!(bits & (1u << (2 - col)))) continue;
                for (int yy = 0; yy < px; yy++)
                    for (int xx = 0; xx < px; xx++) {
                        int gx = x + col * px + xx;
                        int gy = y0 + row * px + yy;
                        if (gx >= 0 && gx < w && gy >= 0 && gy < h)
                            put_pixel(pixels + gy * w + gx, color, 245);
                    }
            }
        }
    }
}
