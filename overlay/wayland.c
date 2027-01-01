// Wayland and Hyprland geometry. Blood composites the strips and text masks.
#define _GNU_SOURCE
#include "layer.h"
#include "render.h"
#include "text.h"
#include <errno.h>
#include <fcntl.h>
#include <json-c/json.h>
#include <math.h>
#include <poll.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

static int min(int a, int b) { return a < b ? a : b; }
static int max(int a, int b) { return a > b ? a : b; }
static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct zwlr_layer_shell_v1 *shell;
static struct wl_output *output;
static char monitor[256];
static int left, top, dim[6];
static uint32_t palette[3] = {0xe278a6, 0xf8c080, 0x9cd2fc}, seed;
struct buffer {
  struct wl_buffer *handle;
  bool busy;
};
struct strip {
  int x, y, w, h, offset;
  struct wl_surface *surface;
  struct buffer buf[2];
  bool ready, closed;
};
static struct strip strips[4];
static int pixels;
static void layout(int w, int h, int s) {
  int b = min(40, min(w / 3, h / 3)) * s;
  int base = h * s - (dim[5] ? max(b, h / 10 * s) : b);
  dim[0] = w *= s;
  dim[1] = h *= s;
  dim[2] = b;
  dim[3] = base;
  dim[4] = s;
  strips[0] = (struct strip){.w = w, .h = b};
  strips[1] = (struct strip){.w = w, .h = h - base, .y = base};
  strips[2] = (struct strip){.w = b, .h = base - b, .y = b};
  strips[3] = (struct strip){.w = b, .h = base - b, .y = b, .x = w - b};
  for (int i = 0; i < 4; i++) {
    strips[i].offset = pixels;
    pixels += strips[i].w * strips[i].h;
  }
}
static FILE *setting(const char *env, const char *fallback, const char *path) {
  char file[4096];
  const char *base = getenv(env), *home = getenv("HOME");
  int n;
  if (base && *base)
    n = snprintf(file, sizeof file, "%s/%s", base, path);
  else if (home)
    n = snprintf(file, sizeof file, "%s/%s/%s", home, fallback, path);
  else
    return NULL;
  return n > 0 && n < (int)sizeof file ? fopen(file, "r") : NULL;
}
static void settings(void) {
  char line[512];
  const char *style = getenv("LULABYE_ANIMATION");
  if (!style) {
    FILE *f = setting("XDG_CONFIG_HOME", ".config", "lulabye/animation");
    if (f) {
      if (fgets(line, sizeof line, f)) {
        line[strcspn(line, "\r\n")] = 0;
        style = line;
      }
      fclose(f);
    }
  }
  dim[5] = style && !strcmp(style, "blood");
  seed = arc4random();
  FILE *f = setting("XDG_STATE_HOME", ".local/state",
                    "omarchy/current/theme/colors.toml");
  if (!f)
    return;
  const char *keys[] = {"accent ", "bright_yellow ", "bright_cyan "};
  while (fgets(line, sizeof line, f)) {
    char *p = strchr(line, '#');
    if (!p)
      continue;
    for (int i = 0; i < 3; i++)
      if (!strncmp(line, keys[i], strlen(keys[i]))) {
        unsigned rgb;
        if (sscanf(p + 1, "%6x", &rgb) == 1)
          palette[i] = rgb;
      }
  }
  fclose(f);
}
static json_object *query(const char *cmd) {
  FILE *pipe = popen(cmd, "r");
  if (!pipe)
    return NULL;
  json_object *o = json_object_from_fd(fileno(pipe));
  if (pclose(pipe)) {
    json_object_put(o);
    return NULL;
  }
  return o;
}
#define field(o, k) json_object_object_get(o, k)
#define num(o, k) json_object_get_int(field(o, k))
#define coord(o, i) json_object_get_int64(json_object_array_get_idx(o, i))
static bool locate(void) {
  json_object *win = query("hyprctl -j activewindow");
  json_object *list = query("hyprctl -j monitors");
  bool ok = false;
  if (!win || !json_object_is_type(list, json_type_array))
    goto done;
  for (size_t i = 0; i < json_object_array_length(list); i++) {
    json_object *m = json_object_array_get_idx(list, i);
    if (field(win, "monitor") ? num(m, "id") != num(win, "monitor")
                              : !json_object_get_boolean(field(m, "focused")))
      continue;
    double scale = json_object_get_double(field(m, "scale"));
    const char *name = json_object_get_string(field(m, "name"));
    if (!name || strlen(name) >= sizeof monitor ||
        !(scale >= 0.25 && scale <= 16))
      break;
    strcpy(monitor, name);
    int w = round(num(m, "width") / scale), h = round(num(m, "height") / scale);
    if (num(m, "transform") & 1) {
      int t = w;
      w = h;
      h = t;
    }
    if (w < 48 || h < 48 || w > 16384 || h > 16384)
      break;
    json_object *at = field(win, "at"), *size = field(win, "size");
    if (at && size) {
      if (!json_object_is_type(at, json_type_array) ||
          !json_object_is_type(size, json_type_array))
        break;
      double x = (double)coord(at, 0) - num(m, "x"),
             y = (double)coord(at, 1) - num(m, "y");
      double r = fmin(w, x + coord(size, 0)), b = fmin(h, y + coord(size, 1));
      if (r - fmax(0, x) < 48 || b - fmax(0, y) < 48)
        break;
      left = fmax(0, x);
      top = fmax(0, y);
      w = r - left;
      h = b - top;
    }
    layout(w, h, scale > 1 ? 2 : 1);
    ok = true;
    break;
  }
done:
  json_object_put(win);
  json_object_put(list);
  return ok;
}
static void output_name(void *d, struct wl_output *o, const char *name) {
  if (!strcmp(name, monitor))
    output = o;
}
static void geometry(void *d, struct wl_output *o, int32_t a, int32_t b,
                     int32_t c, int32_t e, int32_t f, const char *g,
                     const char *h, int32_t i) {}
static void mode(void *d, struct wl_output *o, uint32_t a, int32_t b, int32_t c,
                 int32_t e) {}
static void done(void *d, struct wl_output *o) {}
static void scale(void *d, struct wl_output *o, int32_t s) {}
static void desc(void *d, struct wl_output *o, const char *s) {}
static const struct wl_output_listener events = {geometry, mode,        done,
                                                 scale,    output_name, desc};
static void add(void *d, struct wl_registry *r, uint32_t id, const char *name,
                uint32_t ver) {
  if (!strcmp(name, "wl_compositor") && ver >= 4)
    compositor = wl_registry_bind(r, id, &wl_compositor_interface, 4);
  if (!strcmp(name, "wl_shm"))
    shm = wl_registry_bind(r, id, &wl_shm_interface, 1);
  if (!strcmp(name, "zwlr_layer_shell_v1"))
    shell = wl_registry_bind(r, id, &zwlr_layer_shell_v1_interface, 1);
  if (!strcmp(name, "wl_output") && ver >= 4)
    wl_output_add_listener(wl_registry_bind(r, id, &wl_output_interface, 4),
                           &events, NULL);
}
static void removed(void *d, struct wl_registry *r, uint32_t id) {}
static const struct wl_registry_listener registry_events = {add, removed};
static void release(void *d, struct wl_buffer *b) {
  ((struct buffer *)d)->busy = false;
}
static const struct wl_buffer_listener release_event = {release};
static void configure(void *d, struct zwlr_layer_surface_v1 *l, uint32_t serial,
                      uint32_t w, uint32_t h) {
  zwlr_layer_surface_v1_ack_configure(l, serial);
  ((struct strip *)d)->ready = true;
}
static void closed(void *d, struct zwlr_layer_surface_v1 *l) {
  ((struct strip *)d)->closed = true;
}
static const struct zwlr_layer_surface_v1_listener layer_events = {configure,
                                                                   closed};

static float demo(float t) {
  float p = 0.5f + 0.5f * sinf(10 * t + 1.4f * sinf(6 * t));
  return p * p;
}
static Caption *new_caption(void) {
  return caption_new(strips[1].w, strips[1].h, dim[4], dim[5]);
}
static int frames(const char *demo_text) {
  layout(800, 440, 1);
  uint32_t *buf = calloc(pixels, 4), *frame = calloc(800 * 440, 4);
  if (!buf || !frame)
    return 1;
  Caption *caption = demo_text ? new_caption() : NULL;
  if (demo_text && !caption)
    return 1;
  for (int i = 0; i < 150; i++) {
    float t = i / 30.f;
    if (!lb_paint(buf, pixels, dim, 6, palette, 3, seed, t, demo(t),
                  fminf(1, fmaxf(0, (t - 4.55f) / .4f))))
      return 1;
    if (t < 4.55f)
      caption_draw(caption, buf + strips[1].offset, demo_text, t);
    for (int j = 0; j < 800 * 440; j++)
      frame[j] = 0xff161618;
    for (int k = 0; k < 4; k++) {
      struct strip q = strips[k];
      for (int y = 0; y < q.h; y++)
        for (int x = 0; x < q.w; x++) {
          unsigned p = buf[q.offset + y * q.w + x], a = 255 - (p >> 24);
          frame[(q.y + y) * 800 + x + q.x] =
              0xff000000 |
              ((p & 0xffffff) + 22 * a / 255 * 0x10100 + 24 * a / 255);
        }
    }
    if (fwrite(frame, 4, 800 * 440, stdout) != 800 * 440)
      return 1;
  }
  caption_free(caption);
  free(frame);
  free(buf);
  return 0;
}
static double now(void) {
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return t.tv_sec + t.tv_nsec / 1e9;
}
static int show(bool demo_mode, const char *demo_text) {
  if (!locate())
    return 1;
  struct wl_display *display = wl_display_connect(NULL);
  if (!display)
    return 1;
  wl_registry_add_listener(wl_display_get_registry(display), &registry_events,
                           NULL);
  if (wl_display_roundtrip(display) < 0 || wl_display_roundtrip(display) < 0 ||
      !output || !compositor || !shm || !shell)
    return 1;
  int bytes = 8 * pixels, fd = memfd_create("lulabye-dust", MFD_CLOEXEC);
  if (fd < 0 || ftruncate(fd, bytes))
    return 1;
  uint32_t *mem = mmap(NULL, bytes, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
  if (mem == MAP_FAILED)
    return 1;
  struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, bytes);
  close(fd);
  int s = dim[4];
  struct wl_region *empty = wl_compositor_create_region(compositor);
  for (int i = 0; i < 4; i++) {
    struct strip *q = strips + i;
    q->surface = wl_compositor_create_surface(compositor);
    wl_surface_set_input_region(q->surface, empty);
    wl_surface_set_buffer_scale(q->surface, s);
    struct zwlr_layer_surface_v1 *layer = zwlr_layer_shell_v1_get_layer_surface(
        shell, q->surface, output, 3, "lulabye-dust");
    zwlr_layer_surface_v1_add_listener(layer, &layer_events, q);
    zwlr_layer_surface_v1_set_size(layer, q->w / s, q->h / s);
    zwlr_layer_surface_v1_set_anchor(layer, 5);
    zwlr_layer_surface_v1_set_margin(layer, top + q->y / s, 0, 0,
                                     left + q->x / s);
    zwlr_layer_surface_v1_set_exclusive_zone(layer, -1);
    zwlr_layer_surface_v1_set_keyboard_interactivity(layer, 0);
    wl_surface_commit(q->surface);
    for (int j = 0; j < 2; j++) {
      struct buffer *b = &q->buf[j];
      b->handle =
          wl_shm_pool_create_buffer(pool, 4 * (q->offset + j * pixels), q->w,
                                    q->h, q->w * 4, WL_SHM_FORMAT_ARGB8888);
      wl_buffer_add_listener(b->handle, &release_event, b);
    }
  }
  wl_region_destroy(empty);
  wl_shm_pool_destroy(pool);
  if (wl_display_roundtrip(display) < 0)
    return 1;
  if (!demo_mode && fcntl(0, F_SETFL, O_NONBLOCK) < 0)
    return 1;
  double start = now(), next = start;
  float voice = 0, level = 0, stop = -1;
  int index = 0;
  Partial partial;
  partial_init(&partial);
  Caption *caption = new_caption();
  if (demo_text) {
    size_t n = strlen(demo_text);
    if (n >= sizeof partial.text)
      demo_text += n - (sizeof partial.text - 1);
    strcpy(partial.text, demo_text);
  }
  for (;;) {
    double current = now();
    float t = current - start;
    if (demo_mode) {
      level = demo(t);
      if (t > 5 && stop < 0)
        stop = t;
    } else if (stop < 0) {
      unsigned char v[512];
      ssize_t n = read(0, v, sizeof v);
      if (n > 0) {
        partial_feed(&partial, v, (size_t)n);
        level = partial.level;
      } else if (!n || (errno != EAGAIN && errno != EINTR))
        stop = t;
    }
    if (t > 125 || (stop >= 0 && t - stop > .34f))
      break;
    voice += (level - voice) * (level > voice ? .25f : .09f);
    bool ready = true;
    for (int i = 0; i < 4; i++) {
      if (strips[i].closed)
        goto finish;
      ready = ready && strips[i].ready && !strips[i].buf[index].busy;
    }
    if (ready && current >= next) {
      if (!lb_paint(mem + index * pixels, pixels, dim, 6, palette, 3, seed, t,
                    voice, stop < 0 ? 0 : (t - stop) / .34f))
        return 1;
      if (stop < 0)
        caption_draw(caption, mem + index * pixels + strips[1].offset,
                     partial.text, t);
      for (int i = 0; i < 4; i++) {
        struct strip *q = strips + i;
        q->buf[index].busy = true;
        wl_surface_attach(q->surface, q->buf[index].handle, 0, 0);
        wl_surface_damage_buffer(q->surface, 0, 0, INT32_MAX, INT32_MAX);
        wl_surface_commit(q->surface);
      }
      index ^= 1;
      next = current + .022;
    }
    wl_display_flush(display);
    struct pollfd p = {wl_display_get_fd(display), POLLIN, 0};
    int timeout =
        ready ? max(1, min(22, (int)((next - now()) * 1000 + 1))) : 10;
    if (poll(&p, 1, timeout) > 0 && wl_display_dispatch(display) < 0)
      break;
  }
finish:
  caption_free(caption);
  wl_display_disconnect(display);
  munmap(mem, bytes);
  return 0;
}
int main(int argc, char **argv) {
  settings();
  const char *arg = argc > 1 ? argv[1] : "";
  if (!strcmp(arg, "--style")) {
    puts(dim[5] ? "blood" : "dust");
    return 0;
  }
  bool demo_mode = false, frames_mode = false;
  const char *text = NULL;
  for (int i = 1; i < argc; i++) {
    if (!strcmp(argv[i], "--demo")) demo_mode = true;
    else if (!strcmp(argv[i], "--frames")) frames_mode = true;
    else if (!strcmp(argv[i], "--text") && i + 1 < argc) text = argv[++i];
  }
  if (frames_mode)
    return frames(text);
  return show(demo_mode, text);
}
