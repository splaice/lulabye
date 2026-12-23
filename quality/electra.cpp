// Offline public benchmark only. Read packed int32 token IDs, return float logits.
#include <openvino/openvino.hpp>
#include <chrono>
#include <cmath>
#include <fstream>
#include <iostream>
#include <sys/resource.h>

using Clock = std::chrono::steady_clock;
double elapsed(Clock::time_point start) {
    return std::chrono::duration<double, std::milli>(Clock::now() - start).count();
}

int main(int argc, char** argv) try {
    if (argc != 2 && argc != 3) return 1;
    auto start = Clock::now();
    ov::Core core;
    auto load = [&](const char* path) {
        std::ifstream stream(path, std::ios::binary);
        if (!stream) throw std::runtime_error("missing NPU model");
        return core.import_model(stream, "NPU").create_infer_request();
    };
    // Optional residency check with the acoustic model held alongside.
    ov::InferRequest acoustic;
    if (argc == 3) acoustic = load(argv[2]);
    auto request = load(argv[1]);
    auto ids = request.get_input_tensor(0);
    auto mask = request.get_input_tensor(1);
    auto output = request.get_output_tensor();
    if (ids.get_shape() != ov::Shape{8,48} || mask.get_shape() != ov::Shape{8,1,1,48}
        || output.get_shape() != ov::Shape{8,48,1}) return 2;
    auto tokens = ids.data<int32_t>();
    auto padding = mask.data<float>();
    std::cerr << "load_ms " << elapsed(start) << '\n';
    int batches = 0;
    double total = 0;
    while (std::cin.read(reinterpret_cast<char*>(tokens), ids.get_byte_size())) {
        for (size_t i = 0; i < ids.get_size(); ++i) {
            if (tokens[i] < 0 || tokens[i] >= 30522) return 3;
            padding[i] = tokens[i] ? 0.f : -10000.f;
        }
        start = Clock::now();
        request.infer();
        total += elapsed(start);
        ++batches;
        auto logits = output.data<float>();
        for (size_t i = 0; i < output.get_size(); ++i)
            if (!std::isfinite(logits[i])) return 4;
        std::cout.write(reinterpret_cast<char*>(logits), output.get_byte_size()).flush();
    }
    rusage usage{};
    getrusage(RUSAGE_SELF, &usage);
    std::cerr << "batches " << batches << " inference_ms " << total
              << " rss_MB " << usage.ru_maxrss * 0.001024 << '\n';
    return !std::cin.eof() || std::cin.gcount() || !std::cout;
} catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 5;
}
