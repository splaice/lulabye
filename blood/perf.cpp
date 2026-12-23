// Compare equivalent kernels on one thread with an identical FFTW plan policy.
#include "adapter.hpp"
#include <algorithm>
#include <chrono>
#include <iostream>
#include <iomanip>

struct ScalarBlood : BloodKernels {
  static constexpr bool batch = false;
};

template <class Kernel>
double measure(std::span<const float> audio, ov::Tensor &tensor) {
  using namespace std::chrono;
  auto start = steady_clock::now();
  for (int i = 0; i < 16; ++i)
    ctc::features<Kernel>(audio, tensor);
  return duration<double, std::micro>(steady_clock::now() - start).count() / 16;
}

int main() {
  using namespace std;
  vector<float> samples(128000);
  for (size_t i = 0; i < samples.size(); ++i)
    samples[i] = sinf(i * .14f) + cosf(i * .07f);
  cout << "8 s preprocessing, median us/clip (one warmup, 9 rounds)\n";
  array<vector<double>, 3> times;
  const char *names[] = {"C++", "Blood scalar", "Blood SIMD"};
  auto runs = array{measure<ctc::Reference>, measure<ScalarBlood>, measure<BloodKernels>};
  ov::Tensor ref(ov::element::f32, {1, 80, ctc::frames});
  ov::Tensor output(ov::element::f32, ref.get_shape());
  ctc::features(samples, ref);
  for (int round = 0; round <= 9; ++round) {
    for (int i = 0; i < 3; ++i) {
      int k = (round + i) % 3;
      double us = runs[k](samples, output);
      auto p = ref.data<float>();
      if (!equal(p, p + ref.get_size(), output.data<float>()))
        throw runtime_error("Feature mismatch");
      if (round) times[k].push_back(us);
    }
  }
  for (int k = 0; k < 3; ++k) {
    sort(times[k].begin(), times[k].end());
    cout << names[k] << " " << fixed << setprecision(1) << times[k][4] << "\n";
  }
}
