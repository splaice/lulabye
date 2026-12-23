#pragma once
#include "adapter.hpp"

// The Blood transform writes positive frequencies in bin-major order.
// Padded lanes of the final batch are discarded by lb_normalize.
struct SplitFFT : BloodKernels {
  struct Spectrum {
    alignas(64) float re[257 * 8], im[257 * 8], power[257 * 8];
  };

  static const auto &twiddles() {
    static const auto table = [] {
      std::array<float, 514> values;
      auto ok = lb_twiddles(values.data(), values.size());
      check();
      if (!ok)
        throw std::runtime_error("Invalid FFT twiddle table");
      return values;
    }();
    return table;
  }

  static void fft(const float (&frames)[4096], Spectrum &s) {
    const auto &table = twiddles();
    auto ok = lb_fft8(frames, std::size(frames), table.data(), table.size(),
                      s.re, std::size(s.re), s.im, std::size(s.im), s.power,
                      std::size(s.power));
    check();
    if (!ok)
      throw std::runtime_error("Invalid Blood FFT dimensions");
  }

  static void transform(std::span<const float> audio, size_t count,
                        const float (&win)[400], const ctc::Filterbank &bank,
                        float *data) {
    static_assert(ctc::frames % 8 == 0);
    alignas(64) float frames[4096];
    Spectrum spectrum;
    for (size_t t = 0; t < count; t += 8) {
      windows(audio, t, win, frames);
      fft(frames, spectrum);
      mel8(spectrum.power, bank, t, data);
    }
  }
};

struct BloodFFT : SplitFFT {
  static void transform(std::span<const float> audio, size_t,
                        const float (&win)[400], const ctc::Filterbank &bank,
                        float *data) {
    const auto &table = twiddles();
    const auto &[edges, offsets, bins, weights] = bank;
    auto ok = lb_fused(audio.data(), audio.size(), win, 400, table.data(),
                       table.size(), edges.data(), edges.size(), offsets.data(),
                       offsets.size(), bins.data(), bins.size(), weights.data(),
                       weights.size(), data, bank.bands() * ctc::frames);
    check();
    if (!ok) throw std::runtime_error("Invalid fused feature dimensions");
  }
};
