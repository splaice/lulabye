# Isolated CPU kernel work

### linear-five
Optimize operators/linear.blood for rows=200. Add a five-row register tile using the same 16-column packed layout, f32x8.fma, preserve exact accumulation order and retain four-row fallback for other supported counts. No allocations. Must pass tests, check, lint.
### linear-six
Optimize operators/linear.blood for rows=200. Add a six-row register tile using the same 16-column packed layout, f32x8.fma, use four-row tile for remainder 8 and keep four-row fallback for other counts. Preserve exact accumulation order. No allocations. Must pass tests, check, lint.

### wav
Phase 24. Implement the missing width == 2 path in operators/wav.blood. Specialize the PCM16 loop after validation with branchless exact f32 conversion and no per-sample f64. Keep all validation, all other formats and signatures unchanged.

### functions
Phase 25. Implement in operators/functions.blood. All functions public namespace operators no export, no allocations, return u64 status 1 success or 0 invalid, require exact shapes before writing. softmax(mut x: [f32]) stable in-place for 1..1025 finite values subtract max. activate(mut x: [f32]) in-place SiLU x*sigmoid(x), nonempty. residual(mut x: [f32], y: [f32], scale: f32) adds scale*y to x same nonempty length. depthwise(x: [f32], w: [f32], bias: [f32], mut out: [f32]) time-major rows of 176 channels, 1..200 rows, same output shape. Channel-major 176*31 weights, symmetric 15 zeros on both ends, bias length 176. Use std.f32.exp or std.f64.exp.

### attention
Phase 26. Implement operators/attention.blood, namespace operators. pub fn attention(q: [f32], k: [f32], v: [f32], pos: [f32], u: [f32], b: [f32], valid: u64, mut out: [f32]) -> u64. Reject lengths before writes. q,k,v,out are 200 rows * 176, pos is 399 rows * 176, u and b are each 176, valid 1..200. Return 0 invalid else 1. For each valid query row i and head h 0..4, 44-channel slice, scores for valid keys j = (dot(q[i]+u,k[j])+dot(q[i]+b,pos[199-i+j]))/6.6332498 within that head. Stable softmax over valid j. Output weighted sum of v[j] within head. Zero rows i>=valid. No heap, stack scratch, std.f64.exp or std.f32.exp.

### patches
Phase 27. Implement operators/patches.blood namespace operators. pub fn patches(x: [f32], channels: u64, start: u64, mut out: [f32]) -> u64. Extract 20 consecutive row-major output pixels' 3x3 input patches for stride 2 pad 1 CNN. Input HWC layout either height 800 width 80 channels 1 or height 400 width 40 channels 176. start is flattened output pixel index multiple of 20, require 20 available, out exact length 20*9*channels, order pixel, kernel y, kernel x, channel. Zero outside image. No allocation. Return 0 invalid before writing else 1.
