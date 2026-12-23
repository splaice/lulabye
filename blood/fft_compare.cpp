#include "native_fft.hpp"
#include <iostream>
#include <fstream>
#include <random>
#include <sndfile.h>

using namespace std;

struct Error {
  float peak = 0;
  size_t outside = 0;
  void check(float ref, float value) {
    if (!isfinite(ref) || !isfinite(value))
      throw runtime_error("Non-finite FFT output");
    float delta = abs(value - ref);
    peak = max(peak, delta);
    outside += delta > 1e-4f + 1e-4f * abs(ref);
  }
};

bool compare(string_view name, span<const float> clip) {
  Error bins, power, features;
  float win[400];
  for (int i = 0; i < 400; ++i)
    win[i] = .5 - .5 * cos(2 * numbers::pi * i / 399);
  alignas(64) float frames[4096];
  fftwf_complex y[257];
  unique_ptr<fftwf_plan_s, decltype(&fftwf_destroy_plan)> plan(
      fftwf_plan_dft_r2c_1d(512, frames, y, FFTW_ESTIMATE), fftwf_destroy_plan);
  if (!plan)
    throw runtime_error("FFTW plan failed");
  BloodFFT::Spectrum s;
  ov::Tensor a(ov::element::f32, {1, 80, ctc::frames});
  ov::Tensor b(ov::element::f32, a.get_shape());
  auto count = ctc::features<BloodKernels>(clip, a);
  ov::Tensor staged(ov::element::f32, a.get_shape());
  ov::Tensor split(ov::element::f32, a.get_shape());
  ctc::features<SplitFFT>(clip, split);
  vector<float> scratch(a.get_size(), numeric_limits<float>::quiet_NaN());
  fill_n(staged.data<float>(), staged.get_size(), -1.f);
  if (ctc::features<BloodFFT>(clip, b) != count ||
      ctc::features<BloodFFT>(clip, staged, nullptr, &scratch) != count)
    throw runtime_error("Frame count mismatch");
  for (size_t t = 0; t < count; t += 8) {
    BloodFFT::windows(clip, t, win, frames);
    BloodFFT::fft(frames, s);
    for (size_t lane = 0; lane < 8 && t + lane < count; ++lane) {
      fftwf_execute_dft_r2c(plan.get(), frames + lane * 512, y);
      for (size_t k = 0; k < 257; ++k) {
        size_t i = k * 8 + lane;
        bins.check(y[k][0], s.re[i]);
        bins.check(y[k][1], s.im[i]);
        power.check(y[k][0] * y[k][0] + y[k][1] * y[k][1], s.power[i]);
      }
    }
  }
  for (size_t i = 0; i < a.get_size(); ++i) {
    if (b.data<float>()[i] != split.data<float>()[i])
      throw runtime_error("Fused and split features differ");
    if (b.data<float>()[i] != staged.data<float>()[i])
      throw runtime_error("Staged and direct native features differ");
    features.check(a.data<float>()[i], b.data<float>()[i]);
    if (i % ctc::frames >= count && b.data<float>()[i] != 0)
      throw runtime_error("Nonzero padding");
  }
  cout << name << " frames=" << count << " max abs error (outside tolerance)";
  for (auto e : {bins, power, features})
    cout << "  " << e.peak << " (" << e.outside << ")";
  cout << '\n';
  return !(bins.outside || power.outside || features.outside);
}

// Match the production layout, including the FFTW power transpose.
// Exclude plan/table creation. Use all eight frames on each iteration.
void time_fft(span<const float> audio) {
  alignas(64) float frames[4096];
  copy_n(audio.begin(), 4096, frames);
  fftwf_complex y[257];
  unique_ptr<fftwf_plan_s, decltype(&fftwf_destroy_plan)> plan(
      fftwf_plan_dft_r2c_1d(512, frames, y, FFTW_ESTIMATE), fftwf_destroy_plan);
  if (!plan)
    throw runtime_error("FFTW plan failed");
  BloodFFT::Spectrum s;
  array<vector<double>, 2> times;
  for (int r = 0; r <= 10; ++r) {
    for (int j = 0; j < 2; ++j) {
      int k = (r + j) % 2;
      auto start = chrono::steady_clock::now();
      for (int iter = 0; iter < 1000; ++iter) {
        if (k) {
          BloodFFT::fft(frames, s);
        } else {
          for (int lane = 0; lane < 8; ++lane) {
            fftwf_execute_dft_r2c(plan.get(), frames + lane * 512, y);
            for (size_t b = 0; b < 257; ++b)
              s.power[b * 8 + lane] = y[b][0] * y[b][0] + y[b][1] * y[b][1];
          }
        }
        asm volatile("" : : "m"(s.power) : "memory");
      }
      auto duration = chrono::steady_clock::now() - start;
      if (r)
        times[k].push_back(chrono::duration<double, micro>(duration).count() /
                           1000);
    }
  }
  cout << "FFT + power median us per eight frames, FFTW then native Blood: ";
  for (auto &v : times) {
    sort(v.begin(), v.end());
    cout << (v[4] + v[5]) / 2 << " ";
  }
  cout << "\n";
}

template <class K> double time_clip(span<const float> clip, ov::Tensor &x) {
  auto start = chrono::steady_clock::now();
  for (int i = 0; i < 16; ++i)
    ctc::features<K>(clip, x);
  return chrono::duration<double, micro>(chrono::steady_clock::now() - start)
             .count() /
         16;
}

int main(int argc, char **argv) {
  if (argc != 2)
    return 1;
  cout << "Columns: complex components, power, normalized features\n";
  vector<float> x(16001);
  bool pass = compare("silence", x);
  x[8000] = 1;
  pass &= compare("impulse", x);
  for (size_t i = 0; i < x.size(); ++i)
    x[i] = sinf(i * .17f);
  pass &= compare("sine", x);
  mt19937 rng(512);
  x.resize(128000);
  for (auto &v : x)
    v = int(rng() % 2001) / 1000.f - 1.f;
  for (size_t tail = 0; tail < 8; ++tail)
    pass &= compare("tail", span(x).first((32 + tail) * ctc::hop));
  pass &= compare("noise", x);
  time_fft(x);
  SF_INFO info{};
  unique_ptr<SNDFILE, decltype(&sf_close)> file(
      sf_open(argv[1], SFM_READ, &info), sf_close);
  if (!file || info.samplerate != 16000 || info.channels != 1 ||
      info.frames < 4000 || info.frames > 128000 ||
      sf_readf_float(file.get(), x.data(), info.frames) != info.frames)
    throw runtime_error("Invalid speech fixture");
  x.resize(info.frames);
  ifstream in(argv[1], ios::binary);
  vector<uint8_t> bytes((istreambuf_iterator<char>(in)), {});
  vector<float> decoded(x.size());
  if (lb_wav(bytes.data(), bytes.size(), decoded.data(), decoded.size()) != x.size()
      || blood_last_trap_code() || decoded != x)
    throw runtime_error("Blood WAV differs from libsndfile");
  cout << "WAV matches libsndfile for " << x.size() << " samples\n";
  pass &= compare("speech", x);

  ov::Tensor tensor(ov::element::f32, {1, 80, ctc::frames});
  array<vector<double>, 3> times;
  auto run = array{time_clip<BloodKernels>, time_clip<SplitFFT>, time_clip<BloodFFT>};
  for (int r = 0; r <= 10; ++r)
    for (int j = 0; j < 3; ++j) {
      int k = (r + j) % 3;
      double us = run[k](x, tensor);
      if (r)
        times[k].push_back(us);
    }
  for (auto &v : times)
    sort(v.begin(), v.end());
  cout << "Speech preprocessing median us, FFTW, split, fused: ";
  for (auto &v : times)
    cout << (v[4] + v[5]) / 2 << " ";
  cout << "\n";
  return pass ? 0 : 2;
}
