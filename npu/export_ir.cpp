// One-time conversion on a build machine with the pinned OpenVINO SDK.
#include <openvino/openvino.hpp>
int main(int argc, char **argv) {
  ov::Core core;
  auto model = core.read_model("ctc/model.onnx");
  model->reshape(std::map<std::string, ov::PartialShape>{
      {"audio_signal", {1, 80, 800}}, {"length", {1}}});
  if (argc == 2 && std::string(argv[1]) == "--fp16")
    ov::save_model(model, ".build/npu-ir/model.xml", true);
  else if (argc == 1)
    ov::serialize(model, ".build/npu-ir/model.xml", ".build/npu-ir/model.bin");
  else
    return 2;
}
