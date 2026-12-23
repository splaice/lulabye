#pragma once
#include "../cleanup.hpp"
#include "../ctc.hpp"
#include "lb.h" // Generated from @export by the pinned Blood compiler.

struct BloodKernels {
  static void check() {
    if (blood_last_trap_code())
      throw std::runtime_error("Blood kernel trapped");
  }

  static std::string format(const std::string &input,
                            const cleanup::Settings &settings) {
    std::vector<uint64_t> offsets{0};
    std::string rules;
    for (const auto &[key, value] : settings.rules) {
      rules += key;
      offsets.push_back(rules.size());
      rules += value;
      offsets.push_back(rules.size());
    }
    const uint8_t flags = (settings.cap ? 1 : 0) | (settings.punct ? 2 : 0);
    std::string output(input.size() + 32, '\0');
    for (;;) {
      auto used = lb_cleanup(
          reinterpret_cast<const uint8_t *>(input.data()), input.size(),
          reinterpret_cast<const uint8_t *>(rules.data()), rules.size(),
          offsets.data(), offsets.size(), flags,
          reinterpret_cast<uint8_t *>(output.data()), output.size());
      check();
      if (used <= output.size()) {
        output.resize(used);
        return output;
      }
      if (used != UINT64_MAX - 1 || output.size() > output.max_size() / 2)
        throw std::runtime_error("Invalid Blood cleanup result");
      output.resize(output.size() * 2);
    }
  }

  static void filterbank(ctc::Filterbank &bank) {
    auto &[edges, offsets, bins, weights] = bank;
    auto ok = lb_filterbank(edges.data(), edges.size(), offsets.data(),
                            offsets.size(), bins.data(), bins.size(),
                            weights.data(), weights.size());
    check();
    if (!ok)
      throw std::runtime_error("Invalid Blood mel filter bank");
  }

  static void mel(const float (&power)[257], const ctc::Filterbank &bank,
                  size_t t, float *data) {
    const auto &[edges, offsets, bins, weights] = bank;
    auto ok = lb_mel(power, 257, edges.data(), edges.size(), offsets.data(),
                     offsets.size(), bins.data(), bins.size(), weights.data(),
                     weights.size(), t, data, bank.bands() * ctc::frames);
    check();
    if (!ok)
      throw std::runtime_error("Invalid Blood mel frame");
  }

  static constexpr bool batch = true;

  static void windows(std::span<const float> audio, size_t t,
                      const float (&win)[400], float (&frames)[4096]) {
    auto ok = lb_window8(audio.data(), audio.size(), t * ctc::hop, win, 400,
                         frames, std::size(frames));
    check();
    if (!ok)
      throw std::runtime_error("Invalid Blood window batch");
  }

  static void mel8(const float (&power)[257 * 8], const ctc::Filterbank &bank,
                   size_t t, float *data) {
    const auto &[edges, offsets, bins, weights] = bank;
    auto ok =
        lb_mel8(power, 257 * 8, edges.data(), edges.size(), offsets.data(),
                offsets.size(), bins.data(), bins.size(), weights.data(),
                weights.size(), t, data, bank.bands() * ctc::frames);
    check();
    if (!ok)
      throw std::runtime_error("Invalid Blood mel batch");
  }

#ifndef LULABYE_NATIVE_FFT
  static void batch8(std::span<const float> audio, size_t t,
                     const float (&win)[400], fftwf_plan plan,
                     fftwf_complex (&spectrum)[257],
                     const ctc::Filterbank &bank, float *data) {
    // FFTW new-array execution requires the same alignment as the plan.
    alignas(64) float frames[8 * 512];
    windows(audio, t, win, frames);
    // A lane is one frame. All lanes visit the same bins in the same order.
    alignas(64) float power[257 * 8];
    for (size_t lane = 0; lane < 8; ++lane) {
      fftwf_execute_dft_r2c(plan, frames + lane * 512, spectrum);
      for (size_t k = 0; k < 257; ++k) {
        float re = spectrum[k][0], im = spectrum[k][1];
        power[k * 8 + lane] = re * re + im * im;
      }
    }
    mel8(power, bank, t, data);
  }

#endif

  static void normalize(float *data, size_t bands, size_t count) {
    auto ok = lb_normalize(data, bands * ctc::frames, ctc::frames, count);
    check();
    if (!ok)
      throw std::runtime_error("Invalid Blood feature dimensions");
  }

  static size_t cut(std::span<const float> audio) {
    size_t n = lb_cut(audio.data(), audio.size());
    check();
    if (!n || n > audio.size() || n > ctc::frames * ctc::hop)
      throw std::runtime_error("Invalid Blood chunk length");
    return n;
  }

  static void window(std::span<const float> audio, size_t center,
                     const float (&win)[400], float (&frame)[512]) {
    lb_window(audio.data(), audio.size(), center, win, 400, frame, 512);
    check();
  }

  static std::string collapse(const ov::Tensor &logits, size_t count,
                              const std::vector<std::string> &vocab) {
    auto shape = logits.get_shape();
    if (shape.size() != 3 || shape[0] != 1 || shape[2] != vocab.size() ||
        vocab.empty() || vocab.back() != "<blk>")
      throw std::runtime_error("Unexpected CTC logits or vocabulary");
    std::vector<uint32_t> ids(shape[1]);
    size_t n = lb_collapse(logits.data<const float>(), logits.get_size(),
                           shape[2], count, ids.data(), ids.size());
    check();
    if (n > ids.size())
      throw std::runtime_error("Invalid Blood token count");

    // Marshal the vocabulary without interpreting any token or UTF-8 bytes.
    std::vector<uint64_t> offsets{0};
    offsets.reserve(vocab.size() + 1);
    std::string bytes;
    for (const auto &piece : vocab) {
      bytes += piece;
      offsets.push_back(bytes.size());
    }
    std::string text;
    size_t capacity = 0;
    for (size_t i = 0; i < n; ++i) {
      auto size = vocab.at(ids[i]).size();
      if (size > text.max_size() - capacity)
        throw std::length_error("Oversized CTC transcript");
      capacity += size;
    }
    text.resize(capacity);
    size_t used = lb_assemble(
        ids.data(), n, reinterpret_cast<const uint8_t *>(bytes.data()),
        bytes.size(), offsets.data(), offsets.size(),
        reinterpret_cast<uint8_t *>(text.data()), capacity);
    check();
    if (used > capacity)
      throw std::runtime_error("Invalid CTC token data or UTF-8");
    text.resize(used);
    return text;
  }
};
