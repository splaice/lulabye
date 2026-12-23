#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <random>
#include <string>
#include <vector>
#if defined(__SSE2__) && !defined(LULABYE_SCALAR)
#include <emmintrin.h>
#endif

namespace dust {
using namespace std;
struct RGB {
  float r, g, b;
};
inline RGB mix(RGB a, RGB b, float k) {
  return {a.r + (b.r - a.r) * k, a.g + (b.g - a.g) * k, a.b + (b.b - a.b) * k};
}
struct Palette {
  RGB accent{226, 120, 166}, gold{248, 192, 128}, ice{156, 210, 252};
  Palette() {
    const char *state = getenv("XDG_STATE_HOME"), *home = getenv("HOME");
    if (!home)
      return;
    string base = state && *state ? state : string(home) + "/.local/state";
    ifstream file(base + "/omarchy/current/theme/colors.toml");
    string line;
    while (getline(file, line)) {
      auto p = line.find('#');
      if (p == string::npos || p + 7 > line.size())
        continue;
      auto value = strtoul(line.substr(p + 1, 6).c_str(), nullptr, 16);
      RGB c{float(value >> 16), float((value >> 8) & 255), float(value & 255)};
      if (line.starts_with("accent "))
        accent = c;
      if (line.starts_with("bright_yellow "))
        gold = c;
      if (line.starts_with("bright_cyan "))
        ice = c;
    }
  }
};

struct Rect {
  int x, y, w, h;
};
struct Canvas {
  int w, h, band;
  array<Rect, 4> rect;
  array<uint32_t *, 4> buf{};
  Canvas(int width, int height, int scale, bool flow = false)
      : w(width * scale), h(height * scale),
        band(min({40, width / 3, height / 3}) * scale),
        rect{{{0, 0, w, band},
              {0, h - band, w, band},
              {0, band, band, h - 2 * band},
              {w - band, band, band, h - 2 * band}}} {
    if (flow) {
      int extra = max(0, height / 10 * scale - band);
      rect[1].y -= extra;
      rect[1].h += extra;
      rect[2].h -= extra;
      rect[3].h -= extra;
    }
  }
  void dot(int x, int y, RGB color, float a) {
    if (x < 0 || y < 0 || x >= w || y >= h || a < 0.004f)
      return;
    int n = y < band ? 0 : y >= rect[1].y ? 1 : x < band ? 2 : 3;
    auto q = rect[n];
    if (x < q.x || x >= q.x + q.w)
      return;
    auto &p = buf[n][(y - q.y) * q.w + (x - q.x)];
    a = min(1.f, a);
#if defined(__SSE2__) && !defined(LULABYE_SCALAR)
    // Blend BGRA channels together. Match scalar evaluation order and rounding.
    const auto zero = _mm_setzero_si128();
    auto bytes = _mm_unpacklo_epi8(_mm_cvtsi32_si128(p), zero);
    auto dst = _mm_cvtepi32_ps(_mm_unpacklo_epi16(bytes, zero));
    auto src = _mm_set_ps(255.f, color.r, color.g, color.b);
    auto mixed = _mm_add_ps(_mm_mul_ps(src, _mm_set1_ps(a)),
                            _mm_mul_ps(dst, _mm_set1_ps(1.f - a)));
    auto rounded = _mm_cvttps_epi32(_mm_add_ps(mixed, _mm_set1_ps(.5f)));
    p = _mm_cvtsi128_si32(
        _mm_packus_epi16(_mm_packs_epi32(rounded, zero), zero));
#else
    auto blend = [&](int shift, float v) {
      return uint32_t(v * a + ((p >> shift) & 255) * (1 - a) + 0.5f) << shift;
    };
    p = blend(24, 255) | blend(16, color.r) | blend(8, color.g) |
        blend(0, color.b);
#endif
  }
  void grain(float x, float y, float radius, RGB color, float strength) {
    if (strength < .004f)
      return;
    float r = max(1.f, radius);
    float inv = 1 / (r * r);
    for (int j = ceil(y - r); j <= y + r; j++)
      for (int i = ceil(x - r); i <= x + r; i++) {
        float k = 1 - ((i - x) * (i - x) + (j - y) * (j - y)) * inv;
        if (k > 0)
          dot(i, j, color, k * k * strength);
      }
  }
};

struct Seed {
  float arc, phase, speed, depth, size, hue, twinkle;
};
struct Field {
  Palette theme;
  vector<Seed> seeds;
  int width, height, scale;
  float perimeter;
  Field(int w, int h, int s)
      : width(w), height(h), scale(s), perimeter(2.f * (w + h)) {
    mt19937 rng(0x4d5552);
    auto u = [&] { return generate_canonical<float, 24>(rng); };
    seeds.reserve(ceil(perimeter * 1.85f));
    for (int i = 0; i < perimeter * 1.85f; i++)
      seeds.push_back({u(), u(), u(), u(), u(), u(), u()});
  }
  void paint(Canvas &c, float t, float voice, float ending) {
    for (int i = 0; i < 4; i++)
      fill_n(c.buf[i], c.rect[i].w * c.rect[i].h, 0u);
    constexpr float tau = 6.2831853f;
    float appear = clamp(t * 5.f, 0.f, 1.f),
          fade = appear * (1 - ending * ending);
    // Slow the drift without delaying the recording cue or the exit fade.
    t *= .65f;
    for (const auto &p : seeds) {
      // Independent lifetimes keep the moving clusters from looping together.
      float life = fmodf(p.phase + t * (.42f + .54f * p.speed), 1.f);
      float arc = p.arc * perimeter +
                  (p.hue < .23f ? -1 : 1) * life * (14 + 42 * p.speed) +
                  4 * sinf(5 * t + tau * p.phase);
      arc = fmodf(arc + perimeter, perimeter);
      float angle = tau * arc / perimeter;
      float crest = .5f + .5f * sinf(angle * 5 - 2.8f * t +
                                     1.7f * sinf(angle * 3 + 1.4f * t));
      float wave = crest * crest;
      float flicker =
          .68f + .22f * sinf(t * (4 + 9 * p.speed) + p.twinkle * tau);
      float pulse = sinf(tau * .5f * life);
      float brightness =
          fade * pulse * (.52f + .68f * wave + .49f * voice) * flicker;
      // Height along the unperturbed perimeter, continuous at all four corners.
      float down =
          clamp((min(arc - width, perimeter - arc)) / height, 0.f, 1.f);
      float taper = down * down * (3 - 2 * down);
      brightness *= .53f + .47f * taper;
      float drift = p.depth * p.depth;
      float distance = 1 + drift * (3 + life * (12 + 12 * wave + 12 * voice)) +
                       ending * ending * (5 + 16 * p.depth);
      distance += p.depth * 1.4f * sinf(angle * 15 + 4 * t + tau * p.phase);
      distance = .7f + (distance - .7f) * (.22f + .78f * taper);
      if (distance > c.band / scale - 4)
        brightness *= max(0.f, (c.band / scale - distance) / 4);
      float x, y;
      if (arc < width) {
        x = arc;
        y = distance;
      } else if ((arc -= width) < height) {
        x = width - distance;
        y = arc;
      } else if ((arc -= height) < width) {
        x = width - arc;
        y = height - distance;
      } else {
        x = distance;
        y = height - (arc - width);
      }
      x = x * scale - .5f;
      y = y * scale - .5f;
      float size = p.size * p.size * p.size;
      float r =
          (.75f + 1.13f * size + .2f * voice) * (.77f + .23f * taper) * scale;
      RGB color = p.hue < .13f
                      ? theme.ice
                      : mix(theme.accent, theme.gold, p.hue * p.hue * p.hue);
      if (p.size > .86f) {
        c.grain(x, y, r * 3.7f, color, brightness * .33f);
        color = mix(color, {255, 249, 237}, size * .62f);
      }
      c.grain(x, y, r, color, brightness * (.86f + size));
      if (p.twinkle > .982f && brightness > .46f)
        for (int j = 1; j <= 4 * scale; j++) {
          float a = brightness * .6f * (1 - j / (4.f * scale));
          c.dot(int(x) + j, y, color, a);
          c.dot(int(x) - j, y, color, a);
          c.dot(x, int(y) + j, color, a);
          c.dot(x, int(y) - j, color, a);
        }
    }
  }
};
} // namespace dust
