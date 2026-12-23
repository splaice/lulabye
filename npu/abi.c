#include <stdbool.h>

#include "ze_graph_ext.h"
#include <stddef.h>
#include <stdio.h>
#define P(v) printf(#v " %zu\n", (size_t)(v))
#define O(t, f) P(offsetof(ze_##t##_t, f))
#define S(t) P(sizeof(ze_##t##_t))
#define F(f) P(offsetof(ze_graph_dditable_ext_t, pfn##f) / 8)
int main() {
  S(init_driver_type_desc);
  O(init_driver_type_desc, flags);
  P(ZE_INIT_DRIVER_TYPE_FLAG_NPU);
  P(ZE_STRUCTURE_TYPE_INIT_DRIVER_TYPE_DESC);
  S(driver_extension_properties);
  O(driver_extension_properties, version);
  S(context_desc);
  P(ZE_STRUCTURE_TYPE_CONTEXT_DESC);
  S(graph_desc_2);
  O(graph_desc_2, inputSize);
  O(graph_desc_2, flags);
  P(ZE_STRUCTURE_TYPE_GRAPH_DESC_2);
  S(graph_properties_2);
  O(graph_properties_2, numGraphArgs);
  P(ZE_STRUCTURE_TYPE_GRAPH_PROPERTIES_2);
  S(graph_argument_properties);
  O(graph_argument_properties, type);
  O(graph_argument_properties, dims);
  O(graph_argument_properties, devicePrecision);
  O(graph_argument_properties, deviceLayout);
  S(host_mem_alloc_desc);
  P(ZE_STRUCTURE_TYPE_HOST_MEM_ALLOC_DESC);
  S(command_queue_group_properties);
  P(ZE_STRUCTURE_TYPE_COMMAND_QUEUE_GROUP_PROPERTIES);
  S(command_queue_desc);
  O(command_queue_desc, mode);
  P(ZE_STRUCTURE_TYPE_COMMAND_QUEUE_DESC);
  P(ZE_COMMAND_QUEUE_MODE_SYNCHRONOUS);
  S(command_list_desc);
  P(ZE_STRUCTURE_TYPE_COMMAND_LIST_DESC);
  F(Create2);
  F(Destroy);
  F(GetProperties2);
  F(GetArgumentProperties);
  F(GraphInitialize);
  F(SetArgumentValue);
  F(AppendGraphExecute);
}
