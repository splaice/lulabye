#include "render.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

enum {
  W = 800,
  H = 440,
  B = 40,
  Y = 396,
  N = W * (B + H - Y) + 2 * B * (Y - B)
};
static uint32_t pixels[N], copy[N], colors[] = {0xe278a6, 0xf8c080, 0x9cd2fc};
static int32_t dims[] = {W, H, B, Y, 1, 1};
static int draw(float t, float voice, float fade, uint32_t seed) {
  assert(lb_paint(pixels, N, dims, 6, colors, 3, seed, t, voice, fade));
  int lit = 0;
  for (int i = 0; i < N; i++) {
    unsigned p = pixels[i], alpha = p >> 24;
    for (int j = 0; j < 3; j++)
      assert(((p >> (8 * j)) & 255) <= alpha);
    lit += alpha > 0;
  }
  return lit;
}
int main(void) {
  assert(!lb_paint(pixels, N - 1, dims, 6, colors, 3, 1, 1, 1, 0));
  assert(!draw(0, 1, 0, 1));
  assert(draw(4, 1, 0, 1) > 1000);
  memcpy(copy, pixels, sizeof copy);
  assert(draw(4, 0, 0, 1) && memcmp(copy, pixels, sizeof copy));
  assert(draw(4, 1, 0, 2) && memcmp(copy, pixels, sizeof copy));
  assert(draw(4, 1, 0, 1) && !memcmp(copy, pixels, sizeof copy));
  int bands[5] = {0}, lanes[5] = {0};
  for (unsigned seed = 1; seed <= 32; seed++) {
    draw(4, 0.5, 0, seed);
    for (int i = 0; i < W * B; i++)
      assert(!pixels[i]);
    for (int i = 0; i < W; i++) {
      if (i > 100 && i < W - 100)
        assert(pixels[W * B + (H - Y - 1) * W + i]);
      for (int j = 0; j < 20; j++)
        lanes[i / 160] += pixels[W * B + j * W + i] != 0;
    }
    for (int side = 0; side < 2; side++)
      for (int y = B; y < Y; y++)
        for (int x = 0; x < B; x++) {
          unsigned p =
              pixels[W * (B + H - Y) + side * (Y - B) * B + (y - B) * B + x];
          if (y < H / 2)
            assert(!p);
          else
            bands[(y - H / 2) / 44] += p != 0;
        }
  }
  for (int i = 0; i < 5; i++)
    assert(lanes[i] > 0);
  for (int i = 1; i < 4; i++)
    assert(bands[i] > bands[i - 1]);
  assert(!draw(125, 1, 1, 1));
  dims[5] = 0;
  assert(draw(5, 1, 0, 1) > 1000);
  assert(!draw(5, 1, 1, 1));
  puts("Blood frame bounds, gradient, bottom lanes, pool, replay, voice, alpha "
       "and fade passed");
}
