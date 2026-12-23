#include <span>
// Test harness only. Uses actual projection weights and normalization
// parameters from the prepared graph. Synthetic activations are reproducible.
#include "operators.h"
#include <algorithm>
#include <chrono>
#include <cmath>
#include <iostream>
#include <openvino/op/constant.hpp>
#include <openvino/op/matmul.hpp>
#include <openvino/op/mvn.hpp>
#include <openvino/openvino.hpp>
#include <openvino/pass/constant_folding.hpp>
#include <openvino/pass/manager.hpp>
#include <random>
#include <set>

using namespace std;
using Clock = chrono::steady_clock;
using Constant = ov::op::v0::Constant;

void measure(ov::Core &core, const shared_ptr<ov::Node> &op,
             const shared_ptr<Constant> &param, size_t k, size_t n, bool norm) {
  auto input = make_shared<ov::op::v0::Parameter>(ov::element::f32,
                                                  ov::Shape{1, 200, k});
  auto layer = op->clone_with_new_inputs({input, param});
  auto graph = make_shared<ov::Model>(ov::OutputVector{layer},
                                      ov::ParameterVector{input});
  auto model =
      core.compile_model(graph, "CPU", ov::inference_num_threads(1),
                         ov::hint::inference_precision(ov::element::f32));
  auto request = model.create_infer_request();
  auto x = request.get_input_tensor();
  auto data = x.data<float>();
  mt19937 rng(22);
  for (size_t i = 0; i < x.get_size(); ++i)
    data[i] = (int(rng() % 2001) - 1000) * 0.002f;
  vector<float> result(200 * n);
  vector<float> storage;
  span<float> weights;
  if (!norm) {
    auto original = param->cast_vector<float>();
    storage.resize(original.size()+16);
    size_t offset = (64 - reinterpret_cast<uintptr_t>(storage.data()) % 64) % 64;
    weights = span(storage).subspan(offset / sizeof(float), original.size());
    auto start = Clock::now();
    if (!lb_pack(original.data(), original.size(), k, n, weights.data(),
                 weights.size()) ||
        blood_last_trap_code())
      throw runtime_error("Weight packing failed");
    cout << "Pack us "
         << chrono::duration<double, micro>(Clock::now() - start).count()
         << " ";
  }
  auto blood = [&] {
    auto ok =
        norm ? lb_mvn(data, x.get_size(), result.data(), result.size())
             : lb_linear(data, x.get_size(), weights.data(), weights.size(), k,
                         n, result.data(), result.size());
    if (!ok || blood_last_trap_code())
      throw runtime_error("Blood operator refused input");
  };
  auto check = [&] {
    auto y = request.get_output_tensor();
    if (y.get_size() != result.size())
      throw runtime_error("Shape mismatch");
    double peak = 0;
    for (size_t i = 0; i < result.size(); ++i) {
      double ref = y.data<float>()[i], err = abs(result[i] - ref);
      peak = max(peak, err);
      if (!isfinite(err) || err > 1e-4 + 1e-4 * abs(ref))
        throw runtime_error("Operator tolerance exceeded at " + to_string(i) +
                            " delta " + to_string(err));
    }
    return peak;
  };
  array<vector<double>, 2> times;
  for (int r = 0; r < 10; ++r) {
    for (int j = 0; j < 2; ++j) {
      int which = (j + r) % 2;
      auto start = Clock::now();
      for (int i = 0; i < 8; ++i) {
        if (which)
          blood();
        else
          request.infer();
      }
      if (r)
        times[which].push_back(
            chrono::duration<double, micro>(Clock::now() - start).count() / 8);
    }
  }
  for (auto &v : times)
    sort(v.begin(), v.end());
  double peak = check();
  if (norm) {
    fill_n(data, x.get_size(), 0.75f);
    request.infer();
    blood();
    peak = max(peak, check());
  }
  cout << (norm ? "MVN" : "MatMul") << " 200x" << k << " -> " << n
       << " max error " << peak << " median us OpenVINO " << times[0][4]
       << " Blood " << times[1][4] << endl;
}

int main() try {
  ov::Core core;
  auto graph = core.read_model("ctc/model.onnx");
  map<size_t, ov::PartialShape> shapes;
  for (size_t i = 0; i < 2; ++i)
    shapes[i] = graph->input(i).get_partial_shape().rank() == 3
                    ? ov::PartialShape{1, 80, 800}
                    : ov::PartialShape{1};
  graph->reshape(shapes);
  ov::pass::Manager manager;
  manager.register_pass<ov::pass::ConstantFolding>();
  manager.run_passes(graph);
  set<pair<size_t, size_t>> seen;
  bool norm = false;
  for (auto &op : graph->get_ordered_ops()) {
    if (op->get_input_size() != 2)
      continue;
    auto w = dynamic_pointer_cast<Constant>(
        op->input_value(1).get_node_shared_ptr());
    if (!w)
      continue;
    if (auto mm = dynamic_pointer_cast<ov::op::v0::MatMul>(op)) {
      auto shape = w->get_shape();
      if (mm->get_transpose_a() || mm->get_transpose_b() || shape.size() != 2)
        continue;
      size_t k = shape[0], n = shape[1];
      if (!((k == 176 && (n == 176 || n == 704)) || (k == 704 && n == 176)))
        continue;
      if (seen.emplace(k, n).second)
        measure(core, op, w, k, n, false);
    } else if (auto mvn = dynamic_pointer_cast<ov::op::v6::MVN>(op)) {
      auto axes = w->cast_vector<int64_t>();
      if (norm || axes.size() != 1 || (axes[0] != 2 && axes[0] != -1) ||
          !mvn->get_normalize_variance() || mvn->get_eps() != 1e-5f ||
          mvn->get_eps_mode() != ov::op::MVNEpsMode::INSIDE_SQRT)
        continue;
      measure(core, op, w, 176, 176, true);
      norm = true;
    }
  }
  if (!norm || seen.size() != 3)
    throw runtime_error("Incomplete operator coverage");
} catch (const exception &e) {
  cerr << e.what() << endl;
  return 1;
}
