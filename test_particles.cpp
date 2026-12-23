// Test the same placement and paint path without access to a desktop.
#define main overlay_entry
#include "dust.cpp"
#undef main
#include <cassert>
#include <sys/resource.h>

int main() {
  auto window =
      Json::parse(R"({"monitor":2,"at":[2660,60],"size":[2300,1440]})");
  auto monitors = Json::parse(
      R"([{"id":1},{"id":2,"scale":1.5,"x":2560,"y":0,"name":"DP-2","width":3840,"height":2160}])");
  auto target = locate(window, monitors);
  assert(target.output == "DP-2" && target.scale == 2 && target.x == 100 &&
         target.y == 60 && target.w == 2300 && target.h == 1380);
  Canvas canvas(target.w, target.h, target.scale);
  Field field(target.w, target.h, target.scale);
  array<array<vector<uint32_t>, 4>, 2> buffers;
  for (auto &set : buffers)
    for (int i = 0; i < 4; i++) {
      auto r = canvas.rect[i];
      set[i].resize(r.w * r.h);
    }
  auto draw = [&](int n, float voice, float fade) {
    for (int i = 0; i < 4; i++)
      canvas.buf[i] = buffers[n][i].data();
    field.paint(canvas, 1.2f, voice, fade);
    long opacity = 0;
    for (auto &strip : buffers[n]) {
      long side = 0;
      for (auto p : strip)
        side += p >> 24;
      if (fade < 1)
        assert(side > 0);
      opacity += side;
    }
    return opacity;
  };
  auto quiet = draw(0, 0, 0);
  assert(draw(1, 1, 0) > quiet);
  // Compare opacity-weighted distance from each vertical edge.
  for (int side : {2, 3}) {
    auto r = canvas.rect[side];
    auto spread = [&](int begin, int end) {
      double mass = 0, depth = 0;
      for (int y = begin; y < end; y++)
        for (int x = 0; x < r.w; x++) {
          auto alpha = buffers[1][side][y * r.w + x] >> 24;
          mass += alpha;
          depth += alpha * (side == 2 ? x : r.w - 1 - x);
        }
      return depth / mass;
    };
    assert(spread(0, r.h / 4) * 2 < spread(r.h * 3 / 4, r.h));
  }
  assert(draw(0, .5, 1) == 0);
  for (auto [w, h, s] :
       {array{48, 48, 1}, array{801, 441, 1}, array{800, 440, 2}}) {
    Canvas c(w, h, s, true);
    Flow flow(w, h, s, 42);
    for (auto &events : flow.bursts) {
      array<int, 5> counts{};
      int seen = 0;
      for (auto &e : events) {
        if (e.bottom) {
          assert(e.height >= .8f && e.height < 1);
          continue;
        }
        if (seen++ < 3)
          continue;
        counts[int(e.height * 5)]++;
        if (seen == 18)
          break;
      }
      assert((counts == array<int, 5>{1, 2, 3, 4, 5}));
    }
    array<vector<uint32_t>, 4> pixels;
    for (int k = 0; k < 4; k++) {
      pixels[k].resize(c.rect[k].w * c.rect[k].h);
      c.buf[k] = pixels[k].data();
    }
    auto mass = [&](float t, float voice, float fade) {
      flow.paint(c, t, voice, fade);
      array<long, 4> sum{};
      for (int k = 0; k < 4; k++) {
        for (size_t i = 0; i < pixels[k].size(); ++i) {
          auto p = pixels[k][i], a = p >> 24;
          if (c.rect[k].y + int(i / c.rect[k].w) < c.h / 2)
            assert(!p);
          for (int shift : {0, 8, 16})
            assert(((p >> shift) & 255) <= a);
          sum[k] += a;
        }
      }
      return sum;
    };
    if (h > 48) {
      mass(.24f, 1, 0);
      // Early splatter may reach the corners, but the pool has not formed.
      for (int i = 0; i < c.band; i++)
        assert(c.buf[1][i * c.w + c.w / 2] == 0);
      for (int side : {2, 3}) {
        auto rect = c.rect[side];
        int clusters = 0, gap = 10 * s;
        for (int j = c.h / 2 - rect.y; j < rect.h; j++) {
          int ink = 0;
          for (int i = 0; i < rect.w; i++)
            ink += (c.buf[side][j * rect.w + i] >> 24) > 120;
          if (ink >= 3 * s) {
            if (gap >= 4 * s)
              clusters++;
            gap = 0;
          } else
            gap++;
        }
        assert(clusters >= 3);
      }
    }
    auto quietFlow = mass(3, 0, 0);
    for (int row = 0; row < c.rect[1].h - c.h / 10; row++)
      for (int x = c.band; x < c.w - c.band; x++)
        assert(c.buf[1][row * c.w + x] == 0);
    if (w > 100) {
      assert(c.rect[1].h == h / 10 * s);
      array<bool, 4> regions{};
      for (int y = 0; y < c.rect[1].h - 16 * s; y++)
        for (int x = c.band; x < c.w - c.band; x++)
          regions[x * 4 / c.w] |= c.buf[1][y * c.w + x] != 0;
      assert(all_of(regions.begin(), regions.end(),
                    [](bool value) { return value; }));
    }
    assert(quietFlow[1] && quietFlow[2] && quietFlow[3]);
    assert(mass(3, 1, 0)[2] > quietFlow[2]);
    assert(mass(3, 0, 0) == quietFlow);
    auto first = pixels;
    flow = Flow(w, h, s, 43);
    mass(3, 0, 0);
    assert(pixels != first);
    flow = Flow(w, h, s, 42);
    mass(124.9f, .8f, 0);
    mass(3, 0, 0);
    assert(pixels == first);
    assert((mass(3, 1, 1) == array<long, 4>{}));
    if (w == 800) {
      // Isolate the original side-drop splash from the new bottom bursts.
      for (auto &events : flow.bursts)
        erase_if(events, [](auto &e) { return e.bottom; });
      bool splash = false;
      for (int i = 60; i < 360 && !splash; i++) {
        flow.paint(c, i / 60.f, .6f, 0);
        for (int x = 40 * s; x < 68 * s; x++)
          for (int y = c.rect[1].h - 40 * s; y < c.rect[1].h - 22 * s; y++)
            splash |= c.buf[1][y * c.w + x] != 0;
      }
      assert(splash);
    }
  }
  puts("Blood density gradient, bottom coverage, pool, splashes, premultiplied "
       "alpha, level "
       "and fade "
       "passed.");
  rusage usage{};
  getrusage(RUSAGE_SELF, &usage);
  printf("Scaled geometry, four edges, audio response, fade passed. "
         "Double-buffered renderer peak RSS %.1f MB\n",
         usage.ru_maxrss * 1024. / 1e6);
}
