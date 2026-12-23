#pragma once
#include <stdbool.h>

#include "ze_graph_ext.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct Request {
  ze_context_handle_t context;
  ze_device_handle_t device;
  ze_graph_dditable_ext_t *api;
  ze_graph_handle_t graph;
} Request;

#define CHECK(expr)                                                            \
  do {                                                                         \
    ze_result_t status = (expr);                                               \
    if (status) {                                                              \
      fprintf(stderr, "Level Zero line %d failed (0x%x)\n", __LINE__, status); \
      return false;                                                            \
    }                                                                          \
  } while (0)

static bool connect_device(Request *r) {
  uint32_t n = 1;
  ze_driver_handle_t driver;
  ze_init_driver_type_desc_t init = {
      .stype = ZE_STRUCTURE_TYPE_INIT_DRIVER_TYPE_DESC,
      .flags = ZE_INIT_DRIVER_TYPE_FLAG_NPU};
  CHECK(zeInitDrivers(&n, &driver, &init));
  if (!n)
    return false;
  n = 1;
  CHECK(zeDeviceGet(driver, &n, &r->device));
  if (!n)
    return false;
  ze_driver_extension_properties_t extensions[128];
  n = 128;
  CHECK(zeDriverGetExtensionProperties(driver, &n, extensions));
  bool supported = false;
  for (unsigned i = 0; i < n; i++) {
    if (!strcmp(extensions[i].name, ZE_GRAPH_EXT_NAME) &&
        ZE_MAJOR_VERSION(extensions[i].version) == 1 &&
        extensions[i].version >= ZE_GRAPH_EXT_VERSION_1_13)
      supported = true;
  }
  if (!supported)
    return false;
  CHECK(zeDriverGetExtensionFunctionAddress(driver, ZE_GRAPH_EXT_NAME,
                                            (void **)&r->api));
  ze_context_desc_t ctx = {.stype = ZE_STRUCTURE_TYPE_CONTEXT_DESC};
  CHECK(zeContextCreate(driver, &ctx, &r->context));
  return true;
}

