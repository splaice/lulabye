// Offline experiment only. Input is fixed-shape IR, never an ONNX file.
#include "device.h"

static bool compile_ir(Request *r) {
  ze_device_graph_properties_t props = {
      .stype = ZE_STRUCTURE_TYPE_DEVICE_GRAPH_PROPERTIES};
  CHECK(r->api->pfnDeviceGetGraphProperties(r->device, &props));
  fprintf(stderr, "Graph format %u, compiler %u.%u, maximum opset %u\n",
          props.graphFormatsSupported, props.compilerVersion.major,
          props.compilerVersion.minor, props.maxOVOpsetVersionSupported);
  if (!(props.graphFormatsSupported & ZE_GRAPH_FORMAT_NGRAPH_LITE))
    return false;
  const size_t ir_limit = 192u * 1024 * 1024;
  uint8_t *data = malloc(ir_limit);
  if (!data)
    return false;
  size_t n = fread(data + 4, 1, ir_limit - 4, stdin);
  if (n < 20 || !feof(stdin) || ferror(stdin)) {
    free(data);
    return false;
  }
  memcpy(data, &props.compilerVersion, 4);
  ze_graph_desc_2_t d = {.stype = ZE_STRUCTURE_TYPE_GRAPH_DESC_2,
                         .flags = ZE_GRAPH_FLAG_DISABLE_CACHING,
                         .format = ZE_GRAPH_FORMAT_NGRAPH_LITE,
                         .inputSize = n + 4,
                         .pInput = data,
                         .pBuildFlags = ""};
  ze_graph_build_log_handle_t log = NULL;
  ze_result_t rc =
      r->api->pfnCreate3(r->context, r->device, &d, &r->graph, &log);
  if (log) {
    uint32_t sz = 0;
    if (rc && !r->api->pfnBuildLogGetString2(log, &sz, NULL) && sz &&
        sz <= 65536) {
      char msg[65537] = {0};
      if (!r->api->pfnBuildLogGetString2(log, &sz, msg))
        fprintf(stderr, "%s\n", msg);
    }
    r->api->pfnBuildLogDestroy(log);
  }
  free(data);
  CHECK(rc);
  size_t bytes = 0;
  const uint8_t *native = NULL;
  CHECK(r->api->pfnGetNativeBinary2(r->graph, &bytes, &native));
  fprintf(stderr, "Native graph bytes %zu (maximum %u)\n", bytes, 134217728u - 13);
  if (!native || bytes < 200 || bytes > 134217728 - 13 ||
      memcmp(native, "\177ELF", 4))
    return false;
  uint64_t length = bytes;
  return fwrite(native, 1, bytes, stdout) == bytes &&
         fwrite(&length, sizeof length, 1, stdout) == 1 &&
         fwrite("LBNPU", 1, 5, stdout) == 5 && !fflush(stdout);
}

int main(void) {
  Request r = {0};
  bool ok = connect_device(&r) && compile_ir(&r);
  if (r.graph)
    r.api->pfnDestroy(r.graph);
  if (r.context)
    zeContextDestroy(r.context);
  return !ok;
}
