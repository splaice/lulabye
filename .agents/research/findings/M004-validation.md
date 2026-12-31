---
id: M004-validation
date: 2026-12-30
mandate: M004
status: complete
---

# M004 · Release-gap validation review

Local prepared runtime: `.build/research/h2-runtime` (current source drivers/workers;
release-66 models).

- **P003 local evidence:** `npu/test_cli.py --desktop` passed direct NPU loader/cache
  and corruption checks. `LD_DEBUG` on prepared accurate file mode showed `2`
  workers loading `libze_intel_npu`, `0` loading OpenVINO, correct transcript, and
  no leftover processes. Full 1,182-clip matched G002/G003 matrix and production
  idle-cleanup measurement remain open.
- **P005 closed:** `quality/offline_prepared.py` exercises real prepared file and
  capture dictation with socket creation denied; passed. Recipe
  `test-offline-prepared` registered; no refresh mechanism exists in this runtime.
- **P008 closed:** M001–M004 recorded in `.agents/research/mandates/`,
  `.agents/research/consent-audit.md` maps approvals to actual actions, and
  `check-consent` is registered alongside `check-mandates`.
- **G004 closed locally:** private Sway/foot test with prepared runtime passed real
  typing, clipboard and verbatim replay (`Spoken words preserved without Return or
  clipboard changes` / `Private Sway typing and clipboard passed`); recipe
  `test-delivery-desktop` registered.
- **G006 partial:** corrupt fastconformer asset failed closed; microphone loss
  failed closed with no output; privacy capture left no audio/transcript files
  beyond explicit output; racing hold cancelled with no duplicate output. Full
  failure-injection matrix (memory pressure, unavailable NPU, interrupted
  capture/upgrade, upgrade preservation) remains open.

Enforcement state after review: `P001`, `P005`, `P008` verified; `P003` unverified;
`G004` verified via local recipes; `G006` still has an evidence gap.

## Follow-up evidence created 2026-12-30

- Full paired resource matrix (`1,182` short clips + `10` long pairs, Accurate
  replay, `.build/research/captures-candidate.jsonl` and
  `long-candidate.jsonl`): all metrics passed except short CPU median
  `283.37 ms > 275 ms` (no-stream control `286.10 ms`); long CPU `436.72 ms`
  (limit 450), long wall `1,143.6 ms` (limit 1500), short wall median
  `231.1 ms` (limit 300), peak/anon/preload PSS and P95 all passed.
- Failure checks added locally: unavailable NPU (`bwrap` with no `/dev/accel`)
  failed closed; memory pressure (`ulimit -v 100000`) failed closed; SIGTERM
  during capture previously left an orphan `pw-record` and was fixed by
  installing a SIGTERM handler in `runtime/lulabye_launcher.py` (retest: exit 1, no
  leftovers); user upgrade/rollback config preservation passed with custom
  `[context]` config unchanged.
- Remaining G006 evidence: repeated-session success/recovery denominator run
  and real package install/upgrade test.

## Final closure 2026-12-30

- CPU lead reduced below `G002`: removed per-run `pathlib`/lazy `tomllib`
  imports, precompiled the driver as an importable module behind a tiny wrapper,
  and pinned the process tree to the target hybrid CPU's highest-capacity cores.
  Full final paired matrix (`1,182` short + `10` long, accurate replay):
  peak PSS `139.64 MB ≤150`, anonymous `16.18 ≤25`, preload `18.94 ≤25`,
  CPU `171.31 ms ≤275`, median wall `177.86 ms ≤300`, P95 `301.53 ≤500`,
  long peak PSS `176.5 ≤200`, long CPU `276.74 ≤450`, long wall
  `1082.29 ≤1500`. `quality/budgets.py` reports all nine metrics within limits.
- G006 closure evidence:
  - repeated capture sessions: `1000/1000` success, observed `100%`, Wilson
    95% lower `99.617%` (limit ≥99.5%);
  - recoverable failure recovery: `400/400`, observed `100%`, Wilson 95% lower
    `99.049%` (limit ≥99%);
  - local failure checks passed (corrupt asset, mic loss, unavailable NPU,
    memory pressure, SIGTERM interrupted capture cleanup, racing hold,
    no persistence);
  - user upgrade/rollback config preservation and real pacman package
    install `0.1.0-65` → upgrade/reinstall `0.1.0-66` → rollback `0.1.0-65`
    passed with `Qk` clean and config/prepared data unchanged;
  - recorded summary in `.agents/research/evidence/release-evidence.json`
    validated by `just check-release-evidence`.

Final scorecard: `Verified 4/4 invariants`, `Fixture violations 0`,
`Local: PASS`, `Release: READY`; `just verify` and `just release-gates` both
exit zero.
