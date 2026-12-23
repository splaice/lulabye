// Compare optimized and scalar builds without a live compositor or microphone.
#include "dust.hpp"
#include <cstdio>
#include <ctime>
#ifndef LULABYE_SCALAR
#include "ctc.hpp"
#endif

int main() {
  using namespace std;
#ifndef LULABYE_SCALAR
  ov::Tensor input(ov::element::f32, {1, 80, ctc::frames});
  vector<float> audio(ctc::frames * ctc::hop);
  for (size_t i = 0; i < audio.size(); ++i)
    audio[i] = sinf(i * .14f) + cosf(i * .07f);
  for (int seconds : {1, 3, 8}) {
    auto clip = span(audio).first(seconds * 16000);
    ctc::features(clip, input);
    auto start = clock();
    for (int i = 0; i < 100; ++i)
      ctc::features(clip, input);
    fprintf(stderr, "CTC %ds preprocessing %.3f ms/clip\n", seconds,
            (clock() - start) * 10. / CLOCKS_PER_SEC);
  }
#endif
  for (int scale : {1, 2}) {
    dust::Canvas canvas(1920, 1080, scale);
    dust::Field field(1920, 1080, scale);
    array<vector<uint32_t>, 4> strips;
    for (int i = 0; i < 4; ++i) {
      auto rect = canvas.rect[i];
      strips[i].resize(rect.w * rect.h);
      canvas.buf[i] = strips[i].data();
    }
    clock_t elapsed = 0;
    constexpr int frames = 240;
    for (int i = 0; i < frames; ++i) {
      float t = i * .022f;
      auto start = clock();
      field.paint(canvas, t, .5f + .5f * sinf(t * 5),
                  clamp((t - 4.8f) * 2, 0.f, 1.f));
      elapsed += clock() - start;
      // Hash every pixel outside the timed section, without storing a movie.
      for (const auto &strip : strips)
        if (fwrite(strip.data(), sizeof(uint32_t), strip.size(), stdout) !=
            strip.size())
          return 1;
    }
    fprintf(stderr, "%dx rendering %.3f ms/frame\n", scale,
            elapsed * 1000. / (frames * CLOCKS_PER_SEC));
  }
  return fflush(stdout) != 0;
}
