#include "flow.hpp"
#include "layer.h"
#include <chrono>
#include <cstdio>
#include <cstring>
#include <deque>
#include <fcntl.h>
#include <nlohmann/json.hpp>
#include <poll.h>
#include <sys/mman.h>
#include <type_traits>
#include <unistd.h>

using namespace std;
using namespace dust;
using Clock = chrono::steady_clock;
using Json = nlohmann::json;

struct Target {
  string output;
  int x, y, w, h, scale;
};
Json query(const char *command) {
  FILE *p = popen(command, "r");
  if (!p)
    throw runtime_error("hyprctl unavailable");
  string result;
  char buf[1024];
  while (fgets(buf, sizeof(buf), p))
    result += buf;
  if (pclose(p))
    throw runtime_error("Cannot query Hyprland");
  return Json::parse(result);
}
Target locate(const Json &window, const Json &monitors) {
  for (const auto &m : monitors) {
    if (window.contains("monitor") ? m.at("id") != window["monitor"]
                                   : !m.at("focused").get<bool>())
      continue;
    double ratio = m.at("scale");
    int w = round(m.at("width").get<int>() / ratio),
        h = round(m.at("height").get<int>() / ratio);
    if (m.value("transform", 0) % 2)
      swap(w, h);
    int x = 0, y = 0, r = w, b = h;
    if (window.contains("at") && window.contains("size")) {
      x = window["at"][0].get<int>() - m["x"].get<int>();
      y = window["at"][1].get<int>() - m["y"].get<int>();
      r = min(w, x + window["size"][0].get<int>());
      b = min(h, y + window["size"][1].get<int>());
      x = max(x, 0);
      y = max(y, 0);
    }
    if (r - x < 48 || b - y < 48)
      throw runtime_error("No visible target");
    return {m.at("name"), x, y, r - x, b - y, ratio > 1 ? 2 : 1};
  }
  throw runtime_error("No focused monitor");
}

struct Output {
  wl_output *handle;
  string name;
};
struct Globals {
  wl_compositor *compositor = nullptr;
  wl_shm *shm = nullptr;
  zwlr_layer_shell_v1 *layers = nullptr;
  deque<Output> outputs;
};
static const wl_output_listener monitor_events = {
    [](void *, wl_output *, int32_t, int32_t, int32_t, int32_t, int32_t,
       const char *, const char *, int32_t) {},
    [](void *, wl_output *, uint32_t, int32_t, int32_t, int32_t) {},
    [](void *, wl_output *) {},
    [](void *, wl_output *, int32_t) {},
    [](void *data, wl_output *, const char *name) {
      static_cast<Output *>(data)->name = name;
    },
    [](void *, wl_output *, const char *) {}};
static const wl_registry_listener registry_events = {
    [](void *data, wl_registry *registry, uint32_t id, const char *name,
       uint32_t ver) {
      auto &g = *static_cast<Globals *>(data);
      auto bind = [&](const wl_interface &iface, int v) {
        return wl_registry_bind(registry, id, &iface, v);
      };
      if (!strcmp(name, "wl_compositor") && ver >= 4)
        g.compositor = (wl_compositor *)bind(wl_compositor_interface, 4);
      if (!strcmp(name, "wl_shm"))
        g.shm = (wl_shm *)bind(wl_shm_interface, 1);
      if (!strcmp(name, "zwlr_layer_shell_v1"))
        g.layers =
            (zwlr_layer_shell_v1 *)bind(zwlr_layer_shell_v1_interface, 1);
      if (!strcmp(name, "wl_output") && ver >= 4) {
        auto handle = (wl_output *)bind(wl_output_interface, 4);
        g.outputs.push_back({handle, {}});
        wl_output_add_listener(handle, &monitor_events, &g.outputs.back());
      }
    },
    [](void *, wl_registry *, uint32_t) {}};
struct Buffer {
  wl_buffer *handle;
  uint32_t *pixels;
  bool busy = false;
};
struct Strip {
  wl_surface *surface;
  zwlr_layer_surface_v1 *layer;
  bool ready = false, closed = false;
  array<Buffer, 2> buffers;
};
const wl_buffer_listener release_event = {
    [](void *b, wl_buffer *) { static_cast<Buffer *>(b)->busy = false; }};
const zwlr_layer_surface_v1_listener layer_events = {
    [](void *p, zwlr_layer_surface_v1 *l, uint32_t serial, uint32_t, uint32_t) {
      zwlr_layer_surface_v1_ack_configure(l, serial);
      static_cast<Strip *>(p)->ready = true;
    },
    [](void *p, zwlr_layer_surface_v1 *) {
      static_cast<Strip *>(p)->closed = true;
    }};

float demo_level(float t) {
  return powf(.5f + .5f * sinf(10 * t + 1.4f * sinf(6 * t)), 2.f);
}

// The same renderer can output an offline animation for visual regression
// checks.
template <class Effect> void render_frames() {
  Canvas c(800, 440, 1, is_same_v<Effect, Flow>);
  Effect field(800, 440, 1);
  array<vector<uint32_t>, 4> strips;
  for (int i = 0; i < 4; i++) {
    strips[i].resize(c.rect[i].w * c.rect[i].h);
    c.buf[i] = strips[i].data();
  }
  vector<uint32_t> frame(c.w * c.h);
  for (int i = 0; i < 150; i++) {
    float t = i / 30.f;
    field.paint(c, t, demo_level(t), clamp((t - 4.55f) / .4f, 0.f, 1.f));
    fill(frame.begin(), frame.end(), 0xff161618);
    for (int k = 0; k < 4; k++) {
      auto q = c.rect[k];
      for (int y = 0; y < q.h; y++)
        for (int x = 0; x < q.w; x++) {
          auto p = c.buf[k][y * q.w + x];
          auto a = 255 - (p >> 24);
          frame[(q.y + y) * c.w + x + q.x] =
              0xff000000 |
              ((p & 0xffffff) + ((22 * a / 255) * 0x10100 + 24 * a / 255));
        }
    }
    if (fwrite(frame.data(), 4, frame.size(), stdout) != frame.size())
      break;
  }
}

template <class Effect> int show(Target target, bool demo) {
  auto display = wl_display_connect(nullptr);
  if (!display)
    throw runtime_error("Wayland display unavailable");
  Globals g;
  auto registry = wl_display_get_registry(display);
  wl_registry_add_listener(registry, &registry_events, &g);
  auto sync = [&] {
    if (wl_display_roundtrip(display) < 0)
      throw runtime_error("Wayland disconnected");
  };
  sync();
  sync();
  wl_output *output = nullptr;
  for (auto &o : g.outputs)
    if (o.name == target.output)
      output = o.handle;
  if (!output || !g.compositor || !g.shm || !g.layers)
    throw runtime_error("Missing Wayland output or layer shell");
  int s = target.scale;
  Canvas canvas(target.w, target.h, s, is_same_v<Effect, Flow>);
  Effect field(target.w, target.h, s);
  array<Strip, 4> strips{};
  auto empty = wl_compositor_create_region(g.compositor);
  for (int i = 0; i < 4; i++) {
    auto &strip = strips[i];
    auto q = canvas.rect[i];
    auto surface = strip.surface = wl_compositor_create_surface(g.compositor);
    wl_surface_set_input_region(surface, empty);
    wl_surface_set_buffer_scale(surface, s);
    auto layer = strip.layer = zwlr_layer_shell_v1_get_layer_surface(
        g.layers, surface, output, 3, "lulabye-dust");
    zwlr_layer_surface_v1_add_listener(layer, &layer_events, &strip);
    zwlr_layer_surface_v1_set_size(layer, q.w / s, q.h / s);
    zwlr_layer_surface_v1_set_anchor(layer, 1 | 4); // top left
    zwlr_layer_surface_v1_set_margin(layer, target.y + q.y / s, 0, 0,
                                     target.x + q.x / s);
    zwlr_layer_surface_v1_set_exclusive_zone(layer, -1);
    zwlr_layer_surface_v1_set_keyboard_interactivity(layer, 0);
    wl_surface_commit(surface);
    int size = q.w * q.h * 4;
    int fd = memfd_create("lulabye-dust", MFD_CLOEXEC);
    if (fd < 0 || ftruncate(fd, 2 * size))
      throw runtime_error("Cannot allocate dust buffers");
    auto *ptr = (uint32_t *)mmap(nullptr, 2 * size, PROT_READ | PROT_WRITE,
                                 MAP_SHARED, fd, 0);
    if (ptr == MAP_FAILED)
      throw runtime_error("Cannot map dust buffers");
    auto pool = wl_shm_create_pool(g.shm, fd, 2 * size);
    for (int n = 0; n < 2; n++) {
      auto &b = strip.buffers[n];
      b.handle = wl_shm_pool_create_buffer(pool, n * size, q.w, q.h, q.w * 4,
                                           WL_SHM_FORMAT_ARGB8888);
      b.pixels = ptr + n * q.w * q.h;
      wl_buffer_add_listener(b.handle, &release_event, &b);
    }
    wl_shm_pool_destroy(pool);
    close(fd);
  }
  wl_region_destroy(empty);
  sync();
  if (!demo)
    fcntl(STDIN_FILENO, F_SETFL, O_NONBLOCK);
  auto start = Clock::now(), next = start;
  float voice = 0, level = 0, stop = -1;
  int index = 0;
  while (true) {
    auto now = Clock::now();
    float t = chrono::duration<float>(now - start).count();
    if (demo) {
      level = demo_level(t);
      if (t > 5 && stop < 0)
        stop = t;
    } else if (stop < 0) {
      unsigned char levels[128];
      ssize_t n = read(STDIN_FILENO, levels, sizeof(levels));
      if (n > 0)
        level = levels[n - 1] / 255.f;
      else if (n == 0 || (errno != EAGAIN && errno != EINTR))
        stop = t;
    }
    if (t > 125 || (stop >= 0 && t - stop > .34f))
      break;
    voice += (level - voice) * (level > voice ? .25f : .09f);
    bool ready = true;
    for (int i = 0; i < 4; i++) {
      auto &strip = strips[i];
      if (strip.closed)
        return 0;
      auto &buf = strip.buffers[index];
      ready &= strip.ready && !buf.busy;
      canvas.buf[i] = buf.pixels;
    }
    if (ready && now >= next) {
      field.paint(canvas, t, voice, stop < 0 ? 0.f : (t - stop) / .34f);
      for (auto &strip : strips) {
        auto &b = strip.buffers[index];
        b.busy = true;
        wl_surface_attach(strip.surface, b.handle, 0, 0);
        wl_surface_damage_buffer(strip.surface, 0, 0, INT32_MAX, INT32_MAX);
        wl_surface_commit(strip.surface);
      }
      index ^= 1;
      next = now + chrono::milliseconds(22);
    }
    wl_display_flush(display);
    pollfd p{wl_display_get_fd(display), POLLIN, 0};
    int timeout = clamp(
        int(chrono::duration<double, milli>(next - Clock::now()).count() + 1),
        1, 22);
    if (poll(&p, 1, ready ? timeout : 10) > 0 &&
        wl_display_dispatch(display) < 0)
      break;
  }
  wl_display_disconnect(display);
  return 0;
}
bool blood_selected() {
  if (auto value = getenv("LULABYE_ANIMATION"))
    return string(value) == "blood";
  auto dir = getenv("XDG_CONFIG_HOME");
  auto home = getenv("HOME");
  if ((!dir || !*dir) && !home)
    return false;
  string base = dir && *dir ? dir : string(home) + "/.config";
  ifstream setting(base + "/lulabye/animation");
  string value;
  return getline(setting, value) && value == "blood";
}

int main(int argc, char **argv) {
  try {
    string mode = argc > 1 ? argv[1] : "";
    bool blood = blood_selected();
    if (mode == "--style") {
      puts(blood ? "blood" : "dust");
      return 0;
    }
    if (mode == "--frames") {
      blood ? render_frames<Flow>() : render_frames<Field>();
      return 0;
    }
    auto window = query("hyprctl -j activewindow");
    auto monitors = query("hyprctl -j monitors");
    auto target = locate(window, monitors);
    return blood ? show<Flow>(target, mode == "--preview")
                 : show<Field>(target, mode == "--preview");
  } catch (const exception &e) {
    fprintf(stderr, "LulaBye dust: %s\n", e.what());
    return 1;
  }
}
