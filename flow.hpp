#pragma once
#include "dust.hpp"
#include <span>

namespace dust {
// Screen-space approximation. All motion is in logical pixels and seconds.
// Evaluating by elapsed time keeps impacts consistent across skipped frames.
struct Flow {
  int w, h, s;
  struct Splat {
    float time, x, height, radius, drift;
    uint32_t key;
    bool bottom = false;
  };
  uint32_t seed;
  array<vector<Splat>, 2> bursts;
  // Sample each event once. Frames can be skipped or replayed without
  // changing the release position, splash pattern or timing.
  Flow(int width, int height, int scale, uint32_t session = random_device{}())
      : w(width), h(height), s(scale), seed(session) {
    mt19937 rng(seed);
    auto pick = [&](float lo, float hi) {
      return uniform_real_distribution<float>(lo, hi)(rng);
    };
    for (auto &events : bursts) {
      // Five equal bands from midpoint to sill, with 1:2:3:4:5 impacts.
      array<int, 15> bands{0, 1, 1, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 4};
      // Start in three separate vertical zones, then scatter freely.
      array<int, 3> zones{0, 1, 2};
      shuffle(zones.begin(), zones.end(), rng);
      float time = 0;
      for (int n = 0; time < 126; n++) {
        int index = (n - 3) % 15;
        if (index == 0)
          shuffle(bands.begin(), bands.end(), rng);
        float height = n < 3 ? .07f + .285f * zones[n] + pick(0, .065f)
                             : (bands[index] + pick(.02f, .94f)) * .2f;
        float radius = pick(.38f, .91f) * (.77f + .46f * height);
        events.push_back(
            {time, pick(5, 29), height, radius, pick(-6, 6), uint32_t(rng())});
        time += n < 2 ? pick(.044f, .077f) : pick(.12f, .35f);
      }
      // Spread hits across the width in shuffled groups, with a bias
      // toward the pool. Positions here are logical pixels from this side.
      {
        float inset = min(40.f, w * .25f);
        array<int, 5> lanes{0, 1, 2, 3, 4};
        float interval = clamp(180.f / w, .085f, .44f);
        time = pick(.28f, .44f);
        for (int n = 0; time < 126; n++) {
          if (n % 5 == 0)
            shuffle(lanes.begin(), lanes.end(), rng);
          float x =
              inset + (w * .5f - inset) * (lanes[n % 5] + pick(.03f, .97f)) / 5;
          float height = .8f + .18f * sqrtf(pick(0, 1));
          events.push_back({time, x, height, pick(.29f, .78f), pick(-5, 5),
                            uint32_t(rng()), true});
          time += interval * pick(.8f, 1.2f);
        }
        sort(events.begin(), events.end(),
             [](const auto &a, const auto &b) { return a.time < b.time; });
      }
    }
  }
  static float sample(uint32_t key, uint32_t index) {
    uint32_t x = key + index * 0x9e3779b9u;
    x ^= x >> 16;
    x *= 0x7feb352du;
    x ^= x >> 15;
    x *= 0x846ca68bu;
    x ^= x >> 16;
    return (x >> 8) * (1.f / 16777216);
  }
  static float noise(uint32_t key, float t) {
    int n = int(floorf(t));
    return 2 * lerp(sample(key, n), sample(key, n + 1), smooth(t - n)) - 1;
  }
  static float unit(float x) { return clamp(x, 0.f, 1.f); }
  static float sq(float x) { return x * x; }
  static float bell(float x) { return expf(-x * x); }
  static float smooth(float x) {
    x = unit(x);
    return x * x * (3 - 2 * x);
  }

  void paint(Canvas &c, float t, float voice, float fade) const {
    for (int i = 0; i < 4; ++i)
      fill_n(c.buf[i], c.rect[i].w * c.rect[i].h, 0u);
    if (fade >= 1)
      return;
    const float mid = h * .5f, band = float(c.band) / s;
    const float size = band / 40,
                opacity = (1 - smooth(fade)) * smooth(t / .12f);
    // Approximate capillary length at 3.6 px/mm. Time is slowed for legibility.
    const float cap = 3600 * sqrtf(.060f / (1055 * 9.81f));
    const float gravity = 2 * mid / sq(.57f);
    for (int side = 0; side < 2; ++side) {
      float weight = 1;
      bool bottom = false;
      auto pixel = [&](int x, int y, float depth, float gleam, float cover) {
        if (y < c.h / 2 || x < 0 || x >= c.w ||
            (bottom && y < c.h - c.h / 10) ||
            (x >= c.band && x < c.w - c.band && y < c.h - c.h / 10))
          return;
        RGB color = mix({255, 28, 46}, {116, 0, 19}, unit(depth));
        color = mix(color, {255, 174, 156}, unit(gleam));
        c.dot(side ? c.w - 1 - x : x, y, color,
              weight * opacity * unit(cover) * (.28f + .59f * unit(depth)));
      };
      auto bead = [&](float x, float y, float r, float stretch) {
        float ry = r * stretch, rx = r / sqrtf(stretch);
        for (int j = int((y - ry) * s) - 1; j <= (y + ry) * s + 1; ++j)
          for (int i = int((x - rx) * s) - 1; i <= (x + rx) * s + 1; ++i) {
            float u = ((i + .5f) / s - x) / rx, v = ((j + .5f) / s - y) / ry;
            float d = sqrtf(u * u + v * v);
            if (d < 1.25f)
              pixel(i, j, .9f - .56f * d,
                    .84f * bell((u - .36f) * 5) * bell((v + .44f) * 7) +
                        .29f * bell((d - .78f) * 11),
                    (.99f - d) * s * rx + .5f);
          }
      };
      // A tapered streak ending in a satellite drop. Work in the
      // direction of the spray so diagonal marks remain smooth at either scale.
      auto streak = [&](float x, float y, float dx, float dy, float radius) {
        float length = hypotf(dx, dy);
        if (length < .5f)
          return;
        int steps = int(ceilf(length * s));
        for (int i = 0; i <= steps; i++) {
          float u = float(i) / steps;
          float width = radius * (1 - .84f * u);
          float cx = x + dx * u, cy = y + dy * u;
          for (int k = -int(width * s); k <= int(width * s); k++) {
            float d = k / length;
            pixel(int(cx * s - d * dy), int(cy * s + d * dx), .51f, .05f,
                  (width * s - fabsf(k) + .5f) * .69f);
          }
        }
      };
      // Keep overlapping ripples when drops arrive in quick succession.
      struct Hit {
        float x, age, power;
        uint32_t key;
      };
      array<Hit, 112> impacts{};
      int count = 0;
      // Use one continuous surface coordinate across both strips.
      auto surface = [&](float x, float time) {
        float pos = side ? w - x : x;
        float reach = smooth((time - .70f) / 1.45f) * (.5f * w + 30);
        float pool = size * 9 * smooth((time - .70f) / .53f);
        return pool *
               (.77f + .36f * noise(seed + 32, pos * .014f + time * .69f) +
                .19f * noise(seed + 48, pos * .038f - time * 1.8f) +
                .75f * expf(-x / (2 * cap))) *
               smooth((reach - x) / 30);
      };
      const auto &events = bursts[side];
      auto first =
          lower_bound(events.begin(), events.end(), t - 4.5f,
                      [](const Splat &e, float time) { return e.time < time; });
      // A 4.5s window contains at most 41 side events (120ms minimum
      // after opening) plus 67 bottom events (68ms minimum).
      for (auto it = first; it != events.end() && it->time <= t; ++it) {
        const auto &e = *it;
        float age = t - e.time;
        auto rnd = [&](int k) { return sample(e.key, k); };
        bottom = e.bottom;
        float x = bottom ? e.x : e.x * size, y = mid * (1 + e.height),
              r = size * cap * e.radius;
        float punch = smooth(age / .065f);
        float wet = 1 - smooth((age - 1.4f) / 3.1f);
        float fresh = 1 - smooth(age / .4f);
        float spread = .28f + .72f * punch + .25f * bell((age - .075f) / .052f);
        float core = r * spread * (1 + .23f * voice * fresh) *
                     (1 - .38f * smooth(age / 1.1f));
        weight = wet * (.82f + .18f * voice * fresh);
        // Overlapping lobes give each stain an asymmetric torn edge.
        bead(x, y, core, 1.08f);
        for (int k = 0; k < 7; k++) {
          float a = 6.283f * rnd(k);
          float d = core * (.45f + .57f * rnd(10 + k));
          bead(x + d * cosf(a), y + d * sinf(a),
               core * (.22f + .34f * rnd(20 + k)), 1.1f);
        }
        // The spray expands rapidly, then adheres. Only newly arriving
        // spray responds to speech so old marks stay anchored.
        float direction = bottom ? -3.14f * rnd(31) : 5 * rnd(31) - 2.5f;
        for (int k = 0; k < 22; k++) {
          float a = direction + (rnd(40 + k) - .5f) * (k < 10 ? 1.7f : 6.28f);
          float distance = (.8f + 4.8f * rnd(70 + k)) * r;
          float u = 1 - sq(1 - unit(age / (.06f + .15f * rnd(100 + k))));
          float dx = cosf(a) * distance * u,
                dy = sinf(a) * distance * u * 1.45f;
          float radius = size * (.53f + 1.42f * sq(rnd(130 + k)));
          weight = wet * (.63f + .35f * fresh) * (.78f + .22f * voice * fresh);
          if (k < 7)
            streak(x, y, dx * .76f, dy * .76f, radius * 1.46f);
          if (k >= 12)
            weight *= .5f + .5f * voice * fresh;
          bead(x + dx, y + dy + size * sq(u) * 3, radius, 1 + .56f * (1 - u));
        }
        // A brief fan of fine, fast spray lifts off the edge at impact.
        // The wet specks underneath stay fixed when speech subsides.
        if (age < .36f) {
          for (int k = 0; k < 14; ++k) {
            float p = age / (.17f + .19f * rnd(200 + k));
            if (p >= 1)
              continue;
            float vx = (rnd(220 + k) - .28f) * 45, vy = 110 * rnd(240 + k) - 74;
            weight = (.24f + .76f * voice) * (1 - smooth(p));
            bead(x + size * vx * p, y + size * (vy * p + 26 * p * p),
                 size * (.65f + 1.1f * rnd(260 + k)), 1.36f);
          }
        }
        // Small stains cling to the surface. Larger ones feed their own
        // runnel, leave a wet trail and shed a single falling bead.
        if (e.radius < .51f)
          continue;
        float delay = .09f + .29f * rnd(170);
        float duration = .39f + .82f * rnd(171);
        float u = unit((age - delay) / duration);
        float run = min(mid * (.09f + .36f * rnd(172)), (h - y) * .64f);
        float path = run * u * u;
        auto axis = [&](float d) {
          return x + size * (e.drift * d +
                             2.2f * noise(e.key, 4 * d) * sinf(3.14159f * d));
        };
        float pulse = voice * (1 - smooth(age / 1.3f));
        weight = wet * (.74f + .26f * pulse);
        for (int j = int(y * s); j < (y + path) * s; j++) {
          float d = unit(((j + .5f) / s - y) / run);
          float center = axis(d);
          float width =
              r * (.19f + .13f * pulse + .09f * noise(e.key + 4, d * 7));
          for (int i = int((center - width) * s); i < (center + width) * s;
               ++i) {
            float dist = (i + .5f) / s - center;
            pixel(i, j, .6f, .35f * bell((dist - .55f * width) * s),
                  .5f + (width - fabsf(dist)) * s);
          }
        }
        float radius = .65f * r;
        float fall = age - delay - duration;
        if (fall < 0) {
          bead(axis(u * u), y + path, radius * (.42f + .58f * u),
               1.18f + .23f * u);
          continue;
        }
        float release = y + run;
        auto position = [&](float a) {
          return clamp(axis(1) + a * e.drift * size, 2 * size,
                       bottom ? w * .5f : band - radius);
        };
        float flight = 0;
        for (int n = 0; n < 4; n++)
          flight =
              sqrtf(2 *
                    max(0.f, h -
                                 surface(position(flight),
                                         e.time + delay + duration + flight) -
                                 radius - release) /
                    gravity);
        weight = 1;
        if (fall < flight)
          bead(position(fall), release + .5f * gravity * fall * fall, radius,
               1.4f - .26f * sinf(fall * 24));
        else if (fall - flight < .62f)
          impacts[count++] = {
              position(flight), fall - flight,
              size * (.45f + .75f * e.radius) * unit(flight * 4), e.key};
      }
      weight = 1;
      bottom = false;
      auto hits = span(impacts).first(count);
      // Growing contact line, curved meniscus, impact crater, travelling rim.
      for (int i = 0; i < (c.w + side) / 2 && t > .70f; ++i) {
        float x = (i + .5f) / s;
        float depth = surface(x, t);
        for (auto hit : hits) {
          float a = hit.age;
          if (a < 0 || a > .62f)
            continue;
          float d = fabsf(x - hit.x);
          depth += hit.power * expf(-6 * a) *
                   (12 * bell((d - 4 - 100 * a) / 3) - 6 * bell(d / 5) +
                    8 * bell((a - .11f) / .06f) * bell(d / 3));
        }
        for (int j = max(c.h - c.band, int((h - depth) * s)); j < c.h; ++j) {
          float y = (j + .5f) / s - h + depth;
          pixel(i, j, .29f + .67f * unit(y / 8),
                (.36f + .22f * sinf(.18f * (side ? w - x : x) - 3 * t)) *
                    bell((y - .92f) * 1.7f),
                y * s + .5f);
        }
      }
      for (auto hit : hits) {
        float a = hit.age;
        if (a < 0 || a > .33f)
          continue;
        int beads = 1 + int(sample(hit.key, 0) * 5);
        for (int k = 0; k < beads; k++) {
          float p = a / (.18f + .15f * sample(hit.key, 1 + k));
          if (p >= 1)
            continue;
          float travel = sample(hit.key, 10 + k) * 76 - 28;
          float rise =
              4 * p * (1 - p) * (10 + 16 * sample(hit.key, 20 + k)) * hit.power;
          float x = max(0.f, hit.x + travel * p * size);
          bead(x, h - surface(x, t) - rise,
               (.8f + 1.4f * sample(hit.key, 30 + k)) * size, 1.2f);
        }
      }
    }
  }
};
} // namespace dust
