#pragma once
#include <array>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#ifndef LULABYE_NATIVE_FFT
#include <fftw3.h>
#endif
#include <fstream>
#include <memory>
#include <numbers>
#include <numeric>
#include <openvino/openvino.hpp>
#include <span>

// BranchKit's NVIDIA English NeMo Conformer CTC small export.
// Keep the graph static for Intel NPU compilation, mask padding using length.
namespace ctc {
using namespace std;
constexpr size_t frames = 800, hop = 160;

// Each of the 256 positive-frequency bins belongs to at most two triangles.
struct Filterbank {
  vector<float> edges;
  vector<uint64_t> offsets;
  array<uint32_t, 512> bins{};
  array<float, 512> weights{};

  explicit Filterbank(size_t bands) : edges(bands + 2), offsets(bands + 1) {}
  size_t bands() const { return offsets.size() - 1; }
};

struct Reference {
  static constexpr bool batch = false;

  static void filterbank(Filterbank &bank) {
    auto &[edges, offsets, bins, weights] = bank;
    size_t bands = bank.bands(), pos = 0;
    double step = log(6.4) / 27;
    for (size_t b = 0; b < edges.size(); b++) {
      double m = b * (15 + log(8.) / step) / (bands + 1);
      edges[b] = m < 15 ? m * 200 / 3 : 1000 * exp(step * (m - 15));
    }
    for (size_t b = 0; b < bands; b++) {
      float l = edges[b], m = edges[b + 1], r = edges[b + 2];
      for (int k = int(l / 31.25) + 1; k <= 256 && k * 31.25 < r; k++) {
        float hz = k * 31.25f;
        bins.at(pos) = k;
        weights[pos++] = min((hz - l) / (m - l), (r - hz) / (r - m));
      }
      offsets[b + 1] = pos;
    }
  }

  static void mel(const float (&power)[257], const Filterbank &bank,
                  size_t t, float *data) {
    const auto &[edges, offsets, bins, weights] = bank;
    for (size_t b = 0; b < bank.bands(); b++) {
      float l = edges[b], r = edges[b + 2], sum = 0;
      for (size_t i = offsets[b]; i < offsets[b + 1]; i++)
        sum += power[bins[i]] * weights[i];
      data[b * frames + t] = logf(sum * 2 / (r - l) + 0x1p-24f);
    }
  }

  static void normalize(float *data, size_t bands, size_t count) {
    for (size_t b = 0; b < bands; b++) {
      auto row = data + b * frames;
      double mean = accumulate(row, row + count, 0.) / count, var = 0;
      for (size_t t = 0; t < count; t++)
        var += pow(row[t] - mean, 2);
      double scale = sqrt(var / (count - 1)) + 1e-5;
      for (size_t t = 0; t < count; t++)
        row[t] = (row[t] - mean) / scale;
    }
  }

  static size_t cut(span<const float> audio) {
    size_t n = min(audio.size(), frames * hop);
    if (n < audio.size()) {
      // Cut at a quiet 60 ms interval and avoid a very short final chunk.
      float best = INFINITY;
      for (size_t end = min(n, audio.size() - 4000);
           end > frames * hop * 3 / 4; end -= hop) {
        float energy = 0;
        for (float x : audio.subspan(end - 960, 960))
          energy += x * x;
        if (energy < best) {
          best = energy;
          n = end - 480;
        }
      }
    }
    return n;
  }

  static void window(span<const float> audio, size_t center,
                     const float (&win)[400], float (&frame)[512]) {
    for (int i = 0; i < 400; i++) {
      int p = int(center) + i - 200;
      frame[i] = p >= 0 && p < int(audio.size())
                     ? win[i] * (audio[p] - (p ? 0.97f * audio[p - 1] : 0.f))
                     : 0;
    }
  }

  static string collapse(const ov::Tensor &, size_t, const vector<string> &);
};

// Opt-in timing for file benchmarks. No audio or text is logged.
struct Profile {
  using Clock = chrono::steady_clock;
  bool enabled = getenv("LULABYE_PROFILE") != nullptr;
  Clock::time_point previous{};
  double cut = 0, fft = 0, normalize = 0, infer = 0, decode = 0;
  void mark(double &total) {
    if (!enabled) return;
    auto now = Clock::now();
    total += chrono::duration<double, milli>(now - previous).count();
    previous = now;
  }
};

#ifndef LULABYE_NATIVE_FFT
template <class Kernels>
inline void fftw_transform(span<const float> audio, size_t count,
                           const float (&win)[400], const Filterbank &bank,
                           float *data) {
  float power[257];
  alignas(64) float frame[512]{};
  fftwf_complex spectrum[257];
  unique_ptr<fftwf_plan_s, decltype(&fftwf_destroy_plan)> plan(
      fftwf_plan_dft_r2c_1d(512, frame, spectrum, FFTW_ESTIMATE),
      fftwf_destroy_plan);
  if (!plan)
    throw runtime_error("FFT initialization failed");
  size_t t = 0;
  if constexpr (Kernels::batch) {
    for (; t + 8 <= count; t += 8)
      Kernels::batch8(audio, t, win, plan.get(), spectrum, bank, data);
  }
  for (; t < count; t++) {
    Kernels::window(audio, t * hop, win, frame);
    fftwf_execute(plan.get());
    for (int k = 0; k <= 256; k++)
      power[k] =
          spectrum[k][0] * spectrum[k][0] + spectrum[k][1] * spectrum[k][1];
    Kernels::mel(power, bank, t, data);
  }
}

#endif

template <class Kernels = Reference>
inline size_t features(span<const float> audio, ov::Tensor input, Profile *profile = nullptr,
                       vector<float> *scratch = nullptr) {
  size_t bands = input.get_shape().at(1);
  size_t count = (audio.size() + hop - 1) / hop;
  if (count < 2 || count > frames ||
      input.get_shape() != ov::Shape{1, bands, frames})
    throw runtime_error("Unexpected CTC input size");
  // NPU input can be expensive to read. Normalize in CPU memory and
  // write the completed tensor to the device once, in contiguous order.
  if (scratch) scratch->resize(input.get_size());
  float *data = scratch ? scratch->data() : input.data<float>();
  fill_n(data, input.get_size(), 0.f);
  Filterbank bank(bands);
  Kernels::filterbank(bank);
  float win[400];
  for (int i = 0; i < 400; i++)
    win[i] = .5 - .5 * cos(2 * numbers::pi * i / 399);
#ifndef LULABYE_NATIVE_FFT
  if constexpr (!requires { Kernels::transform(audio, count, win, bank, data); })
    fftw_transform<Kernels>(audio, count, win, bank, data);
  else
#endif
    Kernels::transform(audio, count, win, bank, data);
  if (profile) profile->mark(profile->fft);
  Kernels::normalize(data, bands, count);
  if (scratch) copy_n(data, input.get_size(), input.data<float>());
  return count;
}

inline string collapse(const ov::Tensor &logits, size_t count,
                       const vector<string> &vocab) {
  auto shape = logits.get_shape();
  if (shape.size() != 3 || shape[0] != 1 || shape[2] != vocab.size() ||
      vocab.empty() || vocab.back() != "<blk>")
    throw runtime_error("Unexpected CTC logits or vocabulary");
  auto row = logits.data<const float>();
  size_t previous = vocab.size();
  string text;
  for (size_t i = 0; i < min(shape[1], (count + 3) / 4); i++, row += shape[2]) {
    size_t id = max_element(row, row + shape[2]) - row;
    if (id != previous && id + 1 < vocab.size() && vocab[id] != "<unk>")
      text += vocab[id];
    previous = id;
  }
  for (auto p = text.find("▁"); p != string::npos; p = text.find("▁", p + 1))
    text.replace(p, string("▁").size(), " ");
  return text;
}

inline void prepare(const filesystem::path &dir, const string &device,
                    const filesystem::path &cache) {
  if (device != "NPU") throw runtime_error("Expected NPU");
  filesystem::create_directories(cache);
  ov::Core core;
  auto graph = core.read_model(dir / "model.onnx");
  map<size_t, ov::PartialShape> shapes;
  for (size_t i = 0; i < graph->inputs().size(); i++) {
    auto shape = graph->input(i).get_partial_shape();
    if (shape.rank() == 3) {
      int64_t bands = shape[1].is_static() ? shape[1].get_length() : 80;
      shapes[i] = {1, bands, frames};
    } else if (shape.rank() == 1)
      shapes[i] = {1};
    else
      throw runtime_error("Unexpected NeMo input");
  }
  graph->reshape(shapes);
  auto compiled = core.compile_model(graph, device);
  auto dest = cache / (device + ".blob");
  auto tmp = dest.string() + ".part";
  try {
    ofstream out(tmp, ios::binary);
    out.exceptions(ios::failbit | ios::badbit);
    compiled.export_model(out);
    out.close();
    filesystem::rename(tmp, dest);
  } catch (...) {
    error_code ignored;
    filesystem::remove(tmp, ignored);
    throw;
  }
}

inline string Reference::collapse(const ov::Tensor &logits, size_t count,
                                  const vector<string> &vocab) {
  return ctc::collapse(logits, count, vocab);
}

class Pipeline {
  ov::Core core;
  ov::InferRequest request;
  vector<string> vocab;
  size_t input = 0;

public:
  Pipeline(const filesystem::path &dir, const string &device)
      : Pipeline(dir, device, dir) {}
  Pipeline(const filesystem::path &dir, const string &device,
           const filesystem::path &cache) {
    if (device != "NPU") throw runtime_error("Expected NPU");
    ifstream file(cache / (device + ".blob"), ios::binary);
    if (!file)
      throw runtime_error("Run lulabye prepare-ctc " + device + " first");
    auto compiled = core.import_model(file, device);
    request = compiled.create_infer_request();
    if (compiled.inputs().size() != 2)
      throw runtime_error("Expected audio and length inputs");
    input = compiled.input(0).get_shape().size() == 3 ? 0 : 1;
    ifstream tokens(dir / "tokens.txt");
    string piece;
    size_t id;
    while (tokens >> piece >> id) {
      if (id > 65536)
        throw runtime_error("Invalid CTC token index");
      if (id >= vocab.size())
        vocab.resize(id + 1);
      vocab[id] = piece;
    }
    if (vocab.empty() || vocab.back() != "<blk>")
      throw runtime_error("Invalid NeMo token file");
  }
  template <class Kernels = Reference>
  string decode(span<const float> audio) {
    // Match Blood's exact-zero padding rule before feature normalization.
    auto end = audio.size();
    while (end && audio[end - 1] == 0.f) --end;
    if (!end) return {};
    if (audio.size() - end >= 16000) audio = audio.first(end + 4000);
    string result;
    Profile profile;
    vector<float> scratch;
    if (profile.enabled) profile.previous = Profile::Clock::now();
    while (!audio.empty()) {
      size_t n = Kernels::cut(audio);
      profile.mark(profile.cut);
      auto count = features<Kernels>(audio.first(n), request.get_input_tensor(input),
                                     profile.enabled ? &profile : nullptr,
                                     &scratch);
      profile.mark(profile.normalize);
      auto length = request.get_input_tensor(1 - input);
      if (length.get_element_type() == ov::element::i64)
        *length.data<int64_t>() = count;
      else
        *length.data<int32_t>() = count;
      request.infer();
      profile.mark(profile.infer);
      auto text = Kernels::collapse(request.get_output_tensor(0), count, vocab);
      if (!result.empty() && !text.empty() && text.front() != ' ')
        result += ' ';
      result += text;
      audio = audio.subspan(n);
      profile.mark(profile.decode);
    }
    if (profile.enabled)
      fprintf(stderr, "CTC-ms %.3f %.3f %.3f %.3f %.3f\n", profile.cut,
              profile.fft, profile.normalize, profile.infer, profile.decode);
    return result;
  }
};
} // namespace ctc
