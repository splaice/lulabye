#define _GNU_SOURCE
// Isolated Wayland peer. No display, microphone or user configuration needed.
#include "layer-server.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>
#include <wayland-server.h>

static int blood, scale;
static int layers, inputs, frames, lit, positions, captions;
static struct wl_resource *make(struct wl_client *, const struct wl_interface *,
                                int, uint32_t);
static int dispatch(const void *impl, void *obj, uint32_t opcode,
                    const struct wl_message *msg, union wl_argument *a) {
  (void)impl;
  (void)opcode;
  struct wl_client *client = wl_resource_get_client(obj);
  const char *name = msg->name;
  if (!strcmp(name, "create_surface"))
    make(client, &wl_surface_interface, 4, a[0].n);
  else if (!strcmp(name, "create_region"))
    make(client, &wl_region_interface, 1, a[0].n);
  else if (!strcmp(name, "destroy"))
    wl_resource_destroy(obj);
  else if (!strcmp(name, "set_input_region")) {
    assert(a[0].o);
    inputs++;
  } else if (!strcmp(name, "get_layer_surface")) {
    assert(a[3].u == 3 && !strcmp(a[4].s, "lulabye-dust"));
    struct wl_resource *layer =
        make(client, &zwlr_layer_surface_v1_interface, 1, a[0].n);
    wl_resource_set_user_data((struct wl_resource *)a[1].o, layer);
    layers++;
  } else if (!strcmp(name, "set_keyboard_interactivity"))
    assert(a[0].u == 0);
  else if (!strcmp(name, "set_buffer_scale"))
    assert(a[0].i == scale);
  else if (!strcmp(name, "set_exclusive_zone"))
    assert(a[0].i == -1);
  else if (!strcmp(name, "set_margin")) {
    int x = a[3].i, y = a[0].i;
    if (x == 100 && y == 60)
      positions |= 1;
    if (x == 100 && y == (blood ? 1302 : 1400))
      positions |= 2;
    if (x == 100 && y == 100)
      positions |= 4;
    if (x == 2360 && y == 100)
      positions |= 8;
  } else if (!strcmp(name, "commit")) {
    struct wl_resource *layer = wl_resource_get_user_data(obj);
    if (layer) {
      zwlr_layer_surface_v1_send_configure(layer, 1, 0, 0);
      wl_resource_set_user_data(obj, NULL);
    }
  } else if (!strcmp(name, "attach")) {
    struct wl_resource *res = (struct wl_resource *)a[0].o;
    struct wl_shm_buffer *buf = wl_shm_buffer_get(res);
    assert(buf);
    int w = wl_shm_buffer_get_width(buf), h = wl_shm_buffer_get_height(buf);
    assert((w == 40 * scale && h == (blood ? 1202 : 1300) * scale) ||
           ((h == 40 * scale || (blood && h == 138 * scale)) &&
            w == 2300 * scale));
    wl_shm_buffer_begin_access(buf);
    uint32_t *pixels = wl_shm_buffer_get_data(buf);
    // The second strip carries the caption. Count opaque cream glyph interiors,
    // independently of the red liquid and translucent edge particles.
    if (frames % 4 == 1) {
      int ink = 0;
      for (int y = 0; y < h; y++)
        for (int x = w / 2 - 100 * scale; x < w / 2 + 100 * scale; x++)
          ink += pixels[y * w + x] == 0xfffff8e9;
      if (ink > 30 * scale * scale)
        captions++;
      if (frames > 48)
        assert(!ink);
    }
    for (int i = 0; i < w * h; i++)
      if (pixels[i] >> 24) {
        lit++;
        break;
      }
    wl_shm_buffer_end_access(buf);
    wl_buffer_send_release(res);
    frames++;
  }
  return 0;
}
static struct wl_resource *make(struct wl_client *client,
                                const struct wl_interface *iface, int version,
                                uint32_t id) {
  struct wl_resource *obj = wl_resource_create(client, iface, version, id);
  wl_resource_set_dispatcher(obj, dispatch, iface, NULL, NULL);
  return obj;
}
static void bind_global(struct wl_client *client, void *data, uint32_t version,
                        uint32_t id) {
  struct wl_resource *obj = make(client, data, version, id);
  if (data == &wl_output_interface) {
    wl_output_send_name(obj, "DP-2");
    wl_output_send_done(obj);
  }
}
int main(void) {
  scale = getenv("TEST_SCALE") && !strcmp(getenv("TEST_SCALE"), "1") ? 1 : 2;
  blood = getenv("LULABYE_ANIMATION") &&
          !strcmp(getenv("LULABYE_ANIMATION"), "blood");
  int sockets[2], levels[2];
  assert(socketpair(AF_UNIX, SOCK_STREAM, 0, sockets) == 0);
  assert(pipe(levels) == 0);
  struct ucred peer;
  socklen_t len = sizeof(peer);
  if (getsockopt(sockets[0], SOL_SOCKET, SO_PEERCRED, &peer, &len) < 0 &&
      errno == EPERM) {
    puts("Skipping compositor integration: sandbox denies socket peer "
         "credentials");
    return 0;
  }
  pid_t pid = fork();
  assert(pid >= 0);
  if (!pid) {
    close(sockets[0]);
    close(levels[1]);
    dup2(levels[0], 0);
    close(levels[0]);
    char fd[24];
    snprintf(fd, sizeof fd, "%d", sockets[1]);
    setenv("WAYLAND_SOCKET", fd, 1);
    execl("./lulabye-dust", "lulabye-dust", NULL);
    _exit(126);
  }
  close(sockets[1]);
  close(levels[0]);
  struct wl_display *server = wl_display_create();
  assert(server);
  assert(wl_display_init_shm(server) == 0);
  wl_global_create(server, &wl_compositor_interface, 4,
                   (void *)&wl_compositor_interface, bind_global);
  wl_global_create(server, &wl_output_interface, 4,
                   (void *)&wl_output_interface, bind_global);
  wl_global_create(server, &zwlr_layer_shell_v1_interface, 1,
                   (void *)&zwlr_layer_shell_v1_interface, bind_global);
  assert(wl_client_create(server, sockets[0]));
  int status;
  struct rusage usage;
  alarm(8);
  static const char packet[] = "\340\xff\x01\x0a\x00"
                               "Light test";
  assert(write(levels[1], packet, sizeof packet - 1) == sizeof packet - 1);
  while (wait4(pid, &status, WNOHANG, &usage) == 0) {
    wl_event_loop_dispatch(wl_display_get_event_loop(server), 10);
    wl_display_flush_clients(server);
    if (frames >= 40 && levels[1] >= 0) {
      close(levels[1]);
      levels[1] = -1;
    }
  }
  assert(WIFEXITED(status) && !WEXITSTATUS(status));
  assert(layers == 4 && inputs == 4 && positions == 15 && frames > 40 &&
         lit > 20 && captions >= 8);
  printf("%dx: 4 click-through strips, %d/%d frames with text, %.1f MB helper "
         "peak RSS\n",
         scale, captions, frames / 4, usage.ru_maxrss * 1024. / 1e6);
  wl_display_destroy_clients(server);
  wl_display_destroy(server);
}
