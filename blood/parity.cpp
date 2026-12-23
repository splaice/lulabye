#include "adapter.hpp"
#include <cassert>
#include <iostream>
#include <random>

// Exercise the file parser and both formatters with synthetic vocabulary only.
static void test_cleanup(const std::filesystem::path &path) {
  using namespace std;
  mt19937 rng(622);
  const vector<string> fragments{
      "i", "hey", "yo dude", "hello,", "who", "can", "WHAT", "is", "does",
      "tell me how", "git hub", "git hub actions", "GiT", "api", "apiary",
      "api_", "éapi", "🌙", "comma", "exclamation point", "question mark",
      "full stop", "3.5", ".", "?", "!", ":", ",", "  ", "\t", "yodde pate"};
  for (int flags = 0; flags < 4; ++flags) {
    ofstream config(path);
    config << boolalpha << "capitalize = " << bool(flags & 1)
           << "\npunctuate = " << bool(flags & 2) << R"(
[replacements]
"Git Hub" = "GitHub"
"git hub actions" = "gh-actions"
"API" = "aPi"
"comma" = "custom"
"yodde pate" = "You dude"
"x" = ")" << string(300, 'z') << '"' << "\n";
    config.close();
    assert(config);
    auto settings = cleanup::load(path);
    auto compare = [&](const string &input) {
      auto expected = cleanup::format(input, path);
      auto actual = BloodKernels::format(input, settings);
      if (expected != actual) {
        cerr << "Cleanup mismatch for flags " << flags << " [" << input
             << "] expected [" << expected << "] got [" << actual << "]\n";
        abort();
      }
    };
    compare("x x x"); // Requires multiple output buffer expansions.
    compare("yodde pate can i use the api");
    compare("git hub actions comma i use api full stop what now");
    compare("hey, can i go question mark tell me how to use 3.5");
    for (int trial = 0; trial < 500; ++trial) {
      string input;
      auto count = rng() % 20;
      for (size_t i = 0; i < count; ++i) {
        if (rng() % 3) input += ' ';
        input += fragments[rng() % fragments.size()];
      }
      compare(input);
    }
  }
  cout << "C++ and Blood agree on 2016 cleanup cases across all flag combinations\n";
}

static void compare_features(std::span<const float> clip) {
  ov::Tensor a(ov::element::f32, {1, 80, ctc::frames});
  ov::Tensor b(ov::element::f32, {1, 80, ctc::frames});
  std::vector<float> scratch(a.get_size(), -999.f);
  ov::Tensor staged(ov::element::f32, a.get_shape());
  auto count = ctc::features(clip, a);
  assert(ctc::features<BloodKernels>(clip, staged, nullptr, &scratch) == count);
  assert(std::equal(a.data<float>(), a.data<float>() + a.get_size(), staged.data<float>()));
  assert(count == (clip.size() + ctc::hop - 1) / ctc::hop);
  assert(ctc::features<BloodKernels>(clip, b) == count);
  for (size_t i = 0; i < a.get_size(); ++i) {
    float value = b.data<float>()[i];
    assert(std::isfinite(value) && value == a.data<float>()[i]);
    if (i % ctc::frames >= count)
      assert(value == 0);
  }
}

int main(int argc, char **argv) {
  if (argc == 3 && std::string_view(argv[1]) == "--speech") {
    std::ifstream input(argv[2], std::ios::binary | std::ios::ate);
    auto bytes = input.tellg();
    assert(bytes > 0 && bytes <= 128000 * 4 && bytes % 4 == 0);
    std::vector<float> speech(bytes / 4);
    input.seekg(0);
    input.read(reinterpret_cast<char *>(speech.data()), bytes);
    assert(input);
    compare_features(speech);
    std::cout << "ALSA speech features match exactly\n";
    return 0;
  }
  assert(argc == 2);
  test_cleanup(argv[1]);
  using namespace std;
  mt19937 rng(420);
  vector<float> samples(140000);
  for (auto &x : samples)
    x = int(rng() % 2001) / 1000.f - 1.f;
  for (size_t n : {4000, 127999, 128000, 128001, 129333, 131999, 132000, 140000}) {
    auto clip = span(samples).first(n);
    assert(BloodKernels::cut(clip) == ctc::Reference::cut(clip));
  }
  // Keep logf at runtime on both sides. Constant folding can round differently.
  volatile float probe = 0.271484375f;
  float power_probe[257]{};
  power_probe[1] = probe;
  ctc::Filterbank single(1);
  single.edges = {0, 1, 2};
  single.offsets = {0, 1};
  single.bins[0] = 1;
  single.weights[0] = 1;
  float column[ctc::frames]{};
  BloodKernels::mel(power_probe, single, 0, column);
  assert(column[0] == logf(probe + 0x1p-24f));

  for (size_t bands : {40, 80, 128}) {
    ctc::Filterbank ref(bands), candidate(bands);
    ctc::Reference::filterbank(ref);
    BloodKernels::filterbank(candidate);
    assert(ref.edges == candidate.edges && ref.offsets == candidate.offsets);
    assert(ref.bins == candidate.bins && ref.weights == candidate.weights);

    vector<float> raw(bands * ctc::frames), actual(raw.size());
    float power[257]{};
    for (size_t t = 0; t < 100; ++t) {
      if (t)
        for (auto &v : power)
          v = (rng() % 100000) / 10000.f;
      ctc::Reference::mel(power, ref, t, raw.data());
      BloodKernels::mel(power, candidate, t, actual.data());
    }
    assert(raw == actual);
    auto normalized = raw;
    ctc::Reference::normalize(raw.data(), bands, 100);
    BloodKernels::normalize(normalized.data(), bands, 100);
    assert(raw == normalized);
  }
  for (size_t n : {4000, 4001, 16000, 128000})
    compare_features(span(samples).first(n));
  // Every scalar tail length, including a batch at the exact clip boundary.
  for (size_t tail = 0; tail < 8; ++tail)
    compare_features(span(samples).first((32 + tail) * ctc::hop));
  vector<float> signal(16001);
  compare_features(signal);
  signal[8000] = 1.f;
  compare_features(signal);
  for (size_t i = 0; i < signal.size(); ++i)
    signal[i] = sinf(i * 0.17f);
  compare_features(signal);
  // Exercise the generated ABI, including empty and invalid output.
  auto decode = [](vector<string> pieces, vector<size_t> ids) {
    pieces.push_back("<blk>");
    ov::Tensor scores(ov::element::f32, {1, ids.size(), pieces.size()});
    auto data = scores.data<float>();
    fill_n(data, scores.get_size(), 0.f);
    for (size_t i = 0; i < ids.size(); ++i)
      data[i * pieces.size() + ids[i]] = 1.f;
    return BloodKernels::collapse(scores, ids.size() * 4, pieces);
  };
  assert(decode({"é"}, {0, 1, 0}) == "éé");
  assert(decode({"<unk>"}, {1, 1}) == "");
  assert(decode({"<unk>", "<unk>!"}, {0, 1, 0, 1}) == "<unk>!<unk>!");
  assert(decode({"\xe2", "<unk>", "\x96\x81", "🌙"}, {0, 1, 2, 3}) == " 🌙");
  bool refused = false;
  try {
    decode({"\xc0\x80"}, {0});
  } catch (const runtime_error &e) {
    refused = string_view(e.what()).find("UTF-8") != string_view::npos;
  }
  assert(refused);
  array<float,1025> full;
  for (int i=0; i<4096; ++i) {
    for (float &v : full) v = int(rng()%257)-200;
    if (i < 1025) full[i] = 1000;
    assert(lb_best(full.data(),full.size()) ==
           size_t(max_element(full.begin(),full.end())-full.begin()));
    BloodKernels::check();
  }
  cout << "4096 SIMD rows match first maximum including blank\n";
  vector<string> tokens{"<unk>", "▁a", "é", "▁b", "<blk>"};
  for (int test = 0; test < 500; ++test) {
    ov::Tensor scores(ov::element::f32, {1, 1 + rng() % 200, tokens.size()});
    for (size_t i = 0; i < scores.get_size(); ++i)
      scores.data<float>()[i] = int(rng() % 7) - 4;
    auto frames = rng() % 801;
    assert(BloodKernels::collapse(scores, frames, tokens) ==
           ctc::collapse(scores, frames, tokens));
  }
  cout << "C++ and Blood agree on 3 filter banks, 8 cuts, 15 feature tensors and 500 token sequences\n";
}
