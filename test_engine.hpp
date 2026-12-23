// Linked only into the test executable.
struct Engine {
  Engine(const fs::path &, const string &device) {
    if (getenv("FAIL_LOAD"))
      throw runtime_error("Test load failure");
    if (device == "NPU")
      this_thread::sleep_for(80ms);
  }
  string decode(const Audio &audio) {
    auto samples = audio.samples();
    if (const char *text = getenv("TEST_TRANSCRIPT")) return text;
    if (samples.size() != 8000 || samples.front() != 0.5f)
      throw runtime_error("Unexpected PCM data");
    return " hello world ";
  }
};
