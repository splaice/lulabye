#include "cleanup.hpp"
#include <algorithm>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <filesystem>
#include <iostream>
#include <memory>
#include <sndfile.h>
#include <span>
#include <stdexcept>
#include <string>
#include <string_view>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/wait.h>
#include <system_error>
#include <thread>
#include <unistd.h>
#include <vector>
#ifndef TEST_ENGINE
#include "ctc.hpp"
#include <dlfcn.h>
#include <malloc.h>
#ifdef LULABYE_BLOOD
#include "blood/adapter.hpp"
#ifdef LULABYE_NATIVE_FFT
#include "blood/native_fft.hpp"
#endif
#elif !defined(LULABYE_PACKAGE)
#include <openvino/genai/whisper_pipeline.hpp>
#endif
#include <openvino/runtime/core.hpp>
#endif

namespace fs = std::filesystem;
using namespace std;
using namespace std::chrono_literals;
using Clock = chrono::steady_clock;
struct Audio {
  struct Unmap {
    size_t bytes = 0;
    void operator()(void *p) const { munmap(p, bytes); }
  };
  vector<float> owned;
  unique_ptr<void, Unmap> mapped{nullptr, Unmap{}};

  span<const float> samples() const {
    if (!mapped)
      return owned;
    return {static_cast<const float *>(mapped.get()),
            mapped.get_deleter().bytes / sizeof(float)};
  }
};
constexpr int rate = 16000;

double elapsed(Clock::time_point start) {
  return chrono::duration<double>(Clock::now() - start).count();
}

#ifndef TEST_ENGINE
fs::path model_cache(const fs::path &data) {
#ifdef LULABYE_PACKAGE
  (void)data;
  fs::path base;
  if (auto cache = getenv("XDG_CACHE_HOME");
      cache && fs::path(cache).is_absolute())
    base = cache;
  else if (auto home = getenv("HOME"); home && *home)
    base = fs::path(home) / ".cache";
  else
    throw runtime_error("Set HOME or XDG_CACHE_HOME");
  return base / "lulabye/conformer-1088fc73-ov2651";
#else
  return data / "ctc";
#endif
}

void check_npu() {
  auto loader = dlopen("libze_loader.so.1", RTLD_NOW | RTLD_LOCAL);
  if (!loader)
    throw runtime_error(string(dlerror()) +
                        "\nInstall intel-npu-driver and level-zero-loader.");
  dlclose(loader);
  for (const auto &id : ov::Core().get_available_devices())
    if (id == "NPU" || id.starts_with("NPU."))
      return;
  // Only probe the expected Intel device to explain failed discovery.
  const char *node = "/dev/accel/accel0";
  int fd = open(node, O_RDWR | O_CLOEXEC);
  if (fd < 0) {
    int err = errno;
    string hint;
    if (err == ENOENT)
      hint = fs::exists("/sys/class/accel/accel0")
                 ? "The kernel registered accel0 but this session cannot see "
                   "its device node. Check /dev/accel in a host terminal."
                 : "No accel0 registered. Check the intel_vpu kernel driver.";
    else if (err == EACCES || err == EPERM)
      hint = "Check ls -l /dev/accel/accel0 and id. If the device requires "
             "group render, sign out and back in after joining it.";
    throw runtime_error(string(node) + ": " + generic_category().message(err) +
                        ". " + hint);
  }
  close(fd);
  throw runtime_error("OpenVINO cannot see the NPU. Check intel-npu-driver "
                      "and Level Zero. Check access to /dev/accel/accel0.");
}

#if defined(LULABYE_PACKAGE) || defined(LULABYE_BLOOD)
struct Engine {
  ctc::Pipeline pipeline;
  Engine(const fs::path &data, const string &device)
      : pipeline(data / "ctc", "NPU",
                 model_cache(data)) {}
  string decode(const Audio &audio) {
#ifdef LULABYE_NATIVE_FFT
    if (getenv("LULABYE_FUSED")) return pipeline.decode<BloodFFT>(audio.samples());
    return pipeline.decode<SplitFFT>(audio.samples());
#elif defined(LULABYE_BLOOD)
    return pipeline.decode<BloodKernels>(audio.samples());
#else
    return pipeline.decode(audio.samples());
#endif
  }
};
#else
struct Engine {
  unique_ptr<ctc::Pipeline> ctc_pipe;
  unique_ptr<ov::genai::WhisperPipeline> pipe;
  Engine(const fs::path &root, const string &device) {
    if (device == "CTC") {
      ctc_pipe = make_unique<ctc::Pipeline>(root / "ctc",
                                            "NPU");
      return;
    }
    pipe = make_unique<ov::genai::WhisperPipeline>(
          (root / "model").string(), device,
          ov::AnyMap{{"CACHE_DIR", (root / "cache" / device).string()}});
  }
  string decode(Audio &audio) {
    if (ctc_pipe)
      return ctc_pipe->decode(audio.samples());
    auto config = pipe->get_generation_config();
    config.language = "<|en|>";
    config.task = "transcribe";
    // Only the experimental GenAI Whisper API requires a vector.
    if (audio.mapped) {
      auto samples = audio.samples();
      audio.owned.assign(samples.begin(), samples.end());
      audio.mapped.reset();
    }
    auto result = pipe->generate(audio.owned, config);
    return static_cast<string>(result);
  }
};
#endif
#else
#include "test_engine.hpp"
#endif

vector<float> read_file(const string &path) {
  SF_INFO info{};
  unique_ptr<SNDFILE, decltype(&sf_close)> file(
      sf_open(path.c_str(), SFM_READ, &info), sf_close);
  if (!file)
    throw runtime_error(sf_strerror(nullptr));
  if (info.channels != 1 || info.samplerate != rate || info.frames <= 0 ||
      info.frames > rate * 120)
    throw runtime_error("Expected mono 16 kHz audio up to 120 seconds");
  vector<float> samples(info.frames);
  if (sf_readf_float(file.get(), samples.data(), info.frames) != info.frames)
    throw runtime_error("Incomplete audio");
  return samples;
}

void deliver(const string &text, bool type) {
  // Dictation must never inject Return, Tab or other terminal controls.
  if (type && any_of(text.begin(), text.end(),
                     [](unsigned char c) { return c < 32 || c == 127; }))
    throw runtime_error("Refusing to type control characters");
  signal(SIGPIPE, SIG_IGN);
  FILE *out = popen(type ? "wtype -" : "wl-copy", "w");
  if (!out)
    throw runtime_error("Could not launch output tool");
  auto written = fwrite(text.data(), 1, text.size(), out);
  int flush = fflush(out);
  if (pclose(out) != 0 || flush || written != text.size())
    throw runtime_error("Output failed");
}

struct Lock {
  int fd;
  bool acquired;
  explicit Lock(const fs::path &path)
      : fd(open(path.c_str(), O_CREAT | O_CLOEXEC | O_RDWR, 0600)),
        acquired(flock(fd, LOCK_EX | LOCK_NB) == 0) {
    if (!acquired && errno != EWOULDBLOCK)
      throw runtime_error("Cannot lock runtime directory");
  }
  ~Lock() { close(fd); }
};

struct Recorder {
  int fd = memfd_create("lulabye", MFD_CLOEXEC);
  pid_t pid = -1;
  Recorder() {
    if (fd < 0)
      throw runtime_error("Cannot allocate capture buffer");
    pid = fork();
    if (pid < 0)
      throw runtime_error("Cannot start recorder");
    if (pid == 0) {
      if (prctl(PR_SET_PDEATHSIG, SIGTERM) != 0)
        _exit(126);
      if (dup2(fd, STDOUT_FILENO) < 0)
        _exit(126);
      execlp("pw-record", "pw-record", "--raw", "--rate", "16000", "--channels",
             "1", "--format", "f32", "-", nullptr);
      _exit(127);
    }
  }
  void stop() {
    if (pid <= 0)
      return;
    kill(pid, SIGTERM);
    for (int i = 0; i < 100; i++) {
      if (waitpid(pid, nullptr, WNOHANG) == pid) {
        pid = -1;
        return;
      }
      this_thread::sleep_for(10ms);
    }
    kill(pid, SIGKILL);
    while (waitpid(pid, nullptr, 0) < 0 && errno == EINTR) {
    }
    pid = -1;
  }
  ~Recorder() {
    stop();
    close(fd);
  }
  void map_into(Audio &audio) {
    auto size = lseek(fd, 0, SEEK_END);
    if (size <= 0 || size > rate * 121 * 4 || size % 4)
      throw runtime_error(
          "Invalid recording. Check PipeWire and microphone access");
    // The stopped recorder cannot change the size. The mapping survives close().
    void *p = mmap(nullptr, size, PROT_READ, MAP_SHARED, fd, 0);
    if (p == MAP_FAILED)
      throw system_error(errno, generic_category(), "Cannot map recording");
    audio.mapped.get_deleter().bytes = size;
    audio.mapped.reset(p);
  }
};

bool omarchy_adapter(const char *name) {
  return fs::path(name).filename() == "omarchy-dictation-lulabye";
}

// The renderer gets only amplitude bytes, never microphone samples or text.
// Closing the pipe starts its short exit animation, even on worker failure.
struct DustIndicator {
  int channel = -1;
  off_t last = 0;
  explicit DustIndicator(const fs::path &root) {
    if (!getenv("WAYLAND_DISPLAY") || getenv("LULABYE_NO_DUST"))
      return;
    int ends[2];
    if (pipe2(ends, O_CLOEXEC))
      return;
    auto binary = root / "lulabye-dust";
    const pid_t child = fork();
    if (child == 0) {
      close(ends[1]);
      if (dup2(ends[0], STDIN_FILENO) < 0)
        _exit(126);
      execl(binary.c_str(), "lulabye-dust", nullptr);
      _exit(127);
    }
    close(ends[0]);
    if (child < 0) {
      close(ends[1]);
      return;
    }
    signal(SIGPIPE, SIG_IGN);
    channel = ends[1];
    fcntl(channel, F_SETFL, O_NONBLOCK);
  }
  void meter(int fd) {
    if (channel < 0)
      return;
    struct stat info{};
    if (fstat(fd, &info))
      return;
    off_t end = info.st_size - info.st_size % sizeof(float);
    if (end <= last)
      return;
    float pcm[640];
    off_t offset = max(last, end - off_t(sizeof(pcm)));
    ssize_t bytes = pread(fd, pcm, end - offset, offset);
    if (bytes < ssize_t(sizeof(float)))
      return;
    last = end;
    size_t n = bytes / sizeof(float);
    float power = 0;
    for (size_t i = 0; i < n; i++)
      power += pcm[i] * pcm[i];
    // Compress the input range so even quiet speech stirs the dust.
    float db = 10 * log10f(1e-10f + power / n);
    unsigned char level = 255 * clamp((db + 58) / 39, 0.f, 1.f);
    if (write(channel, &level, 1) < 0 && errno == EPIPE) {
      close(channel);
      channel = -1;
    }
  }
  ~DustIndicator() {
    if (channel >= 0)
      close(channel);
  }
};
int run(int argc, char **argv) {
  const auto start = Clock::now();
  const auto bin = fs::canonical("/proc/self/exe").parent_path();
#ifdef LULABYE_PACKAGE
  const auto root = bin.parent_path() / "share/lulabye";
  const auto helpers = bin.parent_path() / "lib/lulabye";
#else
  const auto root = bin;
  const auto helpers = bin;
#endif
  string cmd = argc > 1 ? argv[1] : "", device = "CTC", path;
  const bool adapter = omarchy_adapter(argv[0]);
  bool type = adapter, raw = false;
  if (adapter &&
      (argc != 2 || (cmd != "start" && cmd != "stop" && cmd != "toggle")))
    throw runtime_error("Expected start, stop or toggle");
  if (cmd == "--help" || cmd.empty()) {
#ifdef LULABYE_BLOOD
    cout << fs::path(argv[0]).filename().string() << " file AUDIO [--device CTC] [--raw]\n";
#elif defined(LULABYE_PACKAGE)
    cout << "lulabye setup | doctor | toggle | file AUDIO [--device "
            "CTC] [--type] [--raw]\n"
            "lulabye prepare-ctc NPU\n";
#else
    cout << "lulabye doctor | toggle | hold | file AUDIO [--device "
            "NPU|CTC] "
            "[--type] [--raw] (default CTC on NPU)\n";
#endif
    return 0;
  }
#ifdef LULABYE_BLOOD
  if (cmd != "file" || adapter)
    throw runtime_error("Blood prototype supports file only");
#endif
#ifdef LULABYE_PACKAGE
  if (cmd == "setup" && argc == 2) {
    execl((bin / "omarchy-install-dictation-lulabye").c_str(),
          "omarchy-install-dictation-lulabye", nullptr);
    throw system_error(errno, generic_category(), "Cannot launch LulaBye setup");
  }
#endif
#ifndef TEST_ENGINE
  if (cmd == "prepare-ctc" && argc == 3) {
    string target = argv[2];
    if (target != "NPU")
      throw runtime_error("Expected NPU");
    check_npu();
    auto cache = model_cache(root);
    fs::create_directories(cache);
    Lock lock(cache / (target + ".lock"));
    if (!lock.acquired)
      throw runtime_error("Model compilation already in progress");
    ctc::prepare(root / "ctc", target, cache);
    return 0;
  }
#endif
  bool hold = cmd == "hold";
  bool recording = cmd == "toggle" || hold || adapter;
  if (cmd != "doctor" && !recording && cmd != "file")
    throw runtime_error("Unknown command");
  for (int i = 2; i < argc; i++) {
    string arg = argv[i];
    if (arg == "--device" && i + 1 < argc)
      device = argv[++i];
    else if (arg == "--type")
      type = true;
    else if (arg == "--raw")
      raw = true;
    else if (cmd == "file" && path.empty())
      path = arg;
    else
      throw runtime_error("Invalid argument " + arg);
  }
#ifdef LULABYE_BLOOD
  if (type || path.empty())
    throw runtime_error("Expected audio file without --type");
#endif
#if defined(LULABYE_PACKAGE) || defined(LULABYE_BLOOD)
  if (device != "CTC")
    throw runtime_error("Expected CTC");
#else
  if (device != "NPU" &&
      device != "CTC")
    throw runtime_error("Expected NPU or CTC");
#endif
  unique_ptr<Engine> engine;
  auto load = [&] {
#ifndef TEST_ENGINE
    check_npu();
#endif
#if !defined(LULABYE_PACKAGE) && !defined(LULABYE_BLOOD)
    fs::create_directories(root / "cache" / device);
#endif
    engine = make_unique<Engine>(root, device);
    cerr << device
         << (device == "NPU" || device.starts_with("CTC") ? " ready "
                                                          : " encoder ready ")
         << elapsed(start) << " s\n";
  };
  Audio audio;
  unique_ptr<DustIndicator> indicator;
  unique_ptr<Lock> busy;
  if (recording) {
    auto runtime = getenv("XDG_RUNTIME_DIR");
    if (!runtime)
      throw runtime_error("Missing XDG_RUNTIME_DIR");
    fs::path dir(runtime), stop = dir / "lulabye.stop",
                           held = dir / "lulabye.held";
    if (hold && !fs::exists(held))
      return 0;
    Lock active(dir / "lulabye.lock");
    if (!active.acquired) {
      if (hold || cmd == "start")
        return 0;
      int fd = open(stop.c_str(), O_CREAT | O_WRONLY | O_CLOEXEC, 0600);
      if (fd < 0)
        throw runtime_error("Cannot signal stop");
      close(fd);
      return 0;
    }
    if (cmd == "stop")
      return 0;
    busy = make_unique<Lock>(dir / "lulabye.busy");
    if (!busy->acquired)
      throw runtime_error("Still decoding");
    fs::remove(stop);
    if (adapter) {
      // Omarchy serializes backend commands. Return after acquiring the locks
      // so a release can signal the worker even while its model is loading.
      pid_t child = fork();
      if (child < 0)
        throw runtime_error("Cannot start dictation worker");
      if (child > 0)
        return 0;
      if (setsid() < 0)
        throw runtime_error("Cannot detach dictation worker");
      int nullfd = open("/dev/null", O_RDWR);
      if (nullfd < 0)
        throw runtime_error("Cannot open /dev/null");
      for (int fd : {STDIN_FILENO, STDOUT_FILENO, STDERR_FILENO})
        if (dup2(nullfd, fd) < 0)
          throw runtime_error("Cannot detach terminal");
      if (nullfd > STDERR_FILENO)
        close(nullfd);
    }
    Recorder mic;
    indicator = make_unique<DustIndicator>(helpers);
    cerr << (hold ? "Recording. Release to finish.\n"
                  : "Recording. Toggle again to finish.\n");
    // Stop capture even when the first NPU compilation is still running.
    jthread watcher([&](stop_token token) {
      auto deadline = Clock::now() + 120s;
      while (!token.stop_requested() && Clock::now() < deadline &&
             access(stop.c_str(), F_OK) != 0 &&
             (!hold || access(held.c_str(), F_OK) == 0)) {
        if (waitpid(mic.pid, nullptr, WNOHANG) == mic.pid) {
          mic.pid = -1;
          return;
        }
        indicator->meter(mic.fd);
        this_thread::sleep_for(20ms);
      }
      mic.stop();
    });
    load();
    watcher.join();
    fs::remove(stop);
    mic.map_into(audio);
  } else {
    if (cmd == "file")
      audio.owned = read_file(path);
    load();
    if (cmd == "doctor")
      return 0;
  }
  auto samples = audio.samples();
  if (samples.size() < rate / 4 ||
      all_of(samples.begin(), samples.end(), [](float v) { return v == 0; }))
    throw runtime_error("Silent or short recording");
  auto infer = Clock::now();
  auto text = engine->decode(audio);
  cerr << "Audio " << audio.samples().size() / double(rate) << " s, inference "
       << elapsed(infer) << " s\n";
  audio = Audio{};
  engine.reset();
  auto first = text.find_first_not_of(" \t\n\r");
  if (first == string::npos)
    throw runtime_error("No speech recognized");
  text = text.substr(first, text.find_last_not_of(" \t\n\r") - first + 1);
  if (!raw) {
#ifdef LULABYE_BLOOD
    text = BloodKernels::format(text, cleanup::load(cleanup::config(root)));
#else
    text = cleanup::format(text, cleanup::config(root));
#endif
  }
  // Show the result even if clipboard delivery fails. Avoid logging dictation
  // when a desktop shortcut starts LulaBye without an interactive terminal.
  const bool preview = recording && !type && isatty(STDOUT_FILENO);
  if (preview)
    cout << "\nTranscript: " << text << endl;
  if (type || recording) {
    deliver(text, type);
    if (preview)
      cerr << "Copied to clipboard.\n";
  } else
    cout << text << '\n';
  return 0;
}

int main(int argc, char **argv) {
#ifndef TEST_ENGINE
  // Return free pages between models and limit fragmentation across worker
  // threads.
  mallopt(M_ARENA_MAX, 2);
  mallopt(M_TRIM_THRESHOLD, 65536);
#endif
  try {
    int result = run(argc, argv);
    if (omarchy_adapter(argv[0]))
      return result;
    rusage usage{};
    getrusage(RUSAGE_SELF, &usage);
    const long bytes = usage.ru_maxrss * 1024L;
    const bool preparing = argc > 1 && string_view(argv[1]) == "prepare-ctc";
    cerr << (preparing ? "One-time compilation peak RSS " : "Peak RSS ")
         << bytes / 1e6 << " MB (" << bytes / 1048576.0 << " MiB)\n";
    if (!preparing && bytes > 200000000) {
      cerr << "Over 200 MB worker budget\n";
      if (getenv("LULABYE_CHECK_BUDGET"))
        return 2;
    }
    return result;
  } catch (const exception &e) {
    cerr << "lulabye: " << e.what() << '\n';
    if ((omarchy_adapter(argv[0]) ||
         (argc > 1 && string_view(argv[1]) == "hold")) &&
        getenv("DBUS_SESSION_BUS_ADDRESS")) [[maybe_unused]]
      int notified =
          system("timeout 2 notify-send -a LulaBye -e -t 3000 LulaBye 'Dictation "
                 "failed. Check lulabye doctor.'");
    return 1;
  }
}
