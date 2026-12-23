// Offline assessment only. The standalone worker does not link this utility.
#include <algorithm>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <map>
#include <openvino/openvino.hpp>

using namespace std;
using Clock = chrono::steady_clock;
double ms(Clock::time_point start) {
  return chrono::duration<double, milli>(Clock::now() - start).count();
}

int main(int argc, char **argv) try {
  if (argc != 2)
    return 1;
  string device = argv[1];
  ov::Core core;
  if (device == "graph") {
    auto graph = core.read_model("ctc/model.onnx");
    map<string, size_t> ops;
    size_t constants = 0;
    for (auto &node : graph->get_ordered_ops()) {
      ++ops[node->get_type_name()];
      if (string(node->get_type_name()) == "Constant")
        constants += ov::shape_size(node->get_output_shape(0)) *
                     node->get_output_element_type(0).size();
    }
    cout << "Imported graph nodes " << graph->get_ops().size()
         << ", operator kinds " << ops.size() << ", constant bytes "
         << constants << "\n";
    for (auto &[op, count] : ops)
      cout << op << " " << count << "\n";
    return 0;
  }
  if (device != "NPU")
    return 1;
  cout << device << " " << core.get_property(device, ov::device::full_name)
       << "\n";
  ifstream file("ctc/" + device + ".blob", ios::binary);
  if (!file)
    return 1;
  auto start = Clock::now();
  auto model = core.import_model(file, device);
  auto request = model.create_infer_request();
  cout << "Import and request ms " << ms(start) << "\n";
  auto input = request.get_input_tensor(0).get_shape().size() == 3 ? 0 : 1;
  auto data = request.get_input_tensor(input);
  auto len = request.get_input_tensor(1 - input);
  if (data.get_shape() != ov::Shape{1, 80, 800} ||
      data.get_element_type() != ov::element::f32 || len.get_size() != 1)
    return 1;
  if (len.get_element_type() == ov::element::i64)
    *len.data<int64_t>() = 800;
  else if (len.get_element_type() == ov::element::i32)
    *len.data<int32_t>() = 800;
  else
    return 1;
  // Same deterministic input across devices. Exclude the host transfer and
  // decoding.
  auto ptr = data.data<float>();
  for (size_t i = 0; i < data.get_size(); i++)
    ptr[i] = (int(i % 97) - 48) / 32.f;
  vector<double> times;
  for (int i = 0; i <= 20; i++) {
    start = Clock::now();
    request.infer();
    double elapsed = ms(start);
    if (i)
      times.push_back(elapsed);
    else
      cout << "First infer ms " << elapsed << "\n";
  }
  auto y = request.get_output_tensor(0);
  if (y.get_shape() != ov::Shape{1, 200, 1025} ||
      y.get_element_type() != ov::element::f32)
    return 1;
  auto scores = y.data<float>();
  for (size_t i = 0; i < y.get_size(); i++)
    if (!isfinite(scores[i]))
      return 1;
  sort(times.begin(), times.end());
  cout << "20 warm inferences, median ms " << (times[9] + times[10]) / 2
       << ", min " << times.front() << ", max " << times.back() << "\n";
  return 0;
} catch (const exception &e) {
  cerr << e.what() << "\n";
  return 1;
}
