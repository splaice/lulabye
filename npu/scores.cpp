// Test oracle only. The file worker never links this program or OpenVINO.
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <openvino/openvino.hpp>

int main() {
  std::ifstream file("ctc/NPU.blob", std::ios::binary);
  ov::Core core;
  auto model = core.import_model(file, "NPU");
  auto ref = model.create_infer_request();
  auto input = ref.get_input_tensor(0).get_shape().size() == 3 ? 0 : 1;
  auto x = ref.get_input_tensor(input);
  auto length = ref.get_input_tensor(1 - input);
  auto y = ref.get_output_tensor();
  if (x.get_shape() != ov::Shape{1, 80, 800} || length.get_size() != 1 ||
      y.get_shape() != ov::Shape{1, 200, 1025})
    return 1;
  for (int64_t frames : {800, 2, 25, 31, 32, 33, 159, 160, 161, 799, 800}) {
    for (int i = 0; i < 64000; ++i)
      x.data<float>()[i] =
          i % 800 < frames ? ((i + frames) % 97 - 48) / 32.f : 0;
    *length.data<int64_t>() = frames;
    ref.infer();
    std::cout.write(reinterpret_cast<const char *>(y.data<float>()),
                    ((frames+3)/4)*1025*sizeof(float));
  }
  return !std::cout;
}
