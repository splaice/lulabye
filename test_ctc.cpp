#include "ctc.hpp"
#include <cassert>
#include <openvino/opsets/opset13.hpp>

int main(int argc, char **argv) {
  using namespace std;
  assert(argc == 2);
  filesystem::path dir = argv[1];
  ov::Tensor logits(ov::element::f32, {1, 7, 3});
  float *values = logits.data<float>();
  fill_n(values, 21, 0);
  for (int id : {0, 0, 2, 0, 1, 1, 0}) {
    values[id] = 1;
    values += 3;
  }
  assert(ctc::collapse(logits, 24, {"▁a", "b", "<blk>"}) == " a ab");
  vector<float> audio(16000);
  for (size_t i = 0; i < audio.size(); i++)
    audio[i] = sin(i * .17f);
  ov::Tensor input(ov::element::f32, {1, 80, 800});
  assert(ctc::features(audio, input) == 100);
  for (int i = 0; i < 80; i++) {
    auto row = input.data<float>() + i * 800;
    assert(abs(accumulate(row, row + 100, 0.0)) < .001);
    assert(all_of(row + 100, row + 800, [](float v) { return v == 0; }));
  }
  // Test the two-input compiled model interface without any speech weights.
  namespace op = ov::opset13;
  auto x = make_shared<op::Parameter>(ov::element::f32, ov::Shape{1, 80, 800});
  auto len = make_shared<op::Parameter>(ov::element::i64, ov::Shape{1});
  auto transpose = make_shared<op::Transpose>(
      x, op::Constant::create(ov::element::i64, {3}, {0, 2, 1}));
  auto y = make_shared<op::Add>(
      transpose, make_shared<op::Convert>(len, ov::element::f32));
  auto graph =
      make_shared<ov::Model>(ov::OutputVector{y}, ov::ParameterVector{x, len});
  ov::Core core;
  auto compiled = core.compile_model(graph, "NPU");
  ofstream stream(dir / "NPU.blob", ios::binary);
  compiled.export_model(stream);
  stream.close();
  ofstream tokens(dir / "tokens.txt");
  for (int i = 0; i < 79; i++)
    tokens << "▁test " << i << "\n";
  tokens << "<blk> 79\n";
  tokens.close();
  ctc::Pipeline pipeline(dir, "NPU");
  assert(pipeline.decode(audio).find("test") != string::npos);
  cout << "CTC preprocessing, blank and repeat handling, and test graph "
          "passed\n";
}
