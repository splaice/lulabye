# LulaBye project goals

Build an accurate, responsive, offline voice interface for directing AI agents on an Intel Core 5 320 with 8 GB RAM. Advance efficient speech recognition through reproducible experiments.

Optimise G001 and G002 together within G003 limits. G004 and the correctness requirements of G006 gate releases. G005 supports G001; G007 guides research. See [principles](principles.md). Approval of these goals does not authorise experiments, deployment or a new order of work (P008).

**Measurement:** Historical baselines come from the [quality notes](../quality/README.md) and [shared comparison](../README.md#benchmarks). Use matched inputs and conditions, report uncertainty and practical impact, and distinguish current results from baselines. Unknown means unmeasured. Provisional figures require feasibility review. Aspirations are optional. Review material changes, newly reached targets and significant project activity, and reassess after more than 14 days away. Keep satisfied goals stable unless further work has clear user value. Changes require approval.

## G001 · Recognise agent-directed speech

Prioritise fewer misunderstood instructions. Report word error rate (WER, lower is better) separately by speech type. Historical Accurate results: 537/17,889 errors on development readings (3.00%), 89/3,272 on held-out utterances (2.72%), 27/574 in the shared comparison (4.70%). The holdout uses previously sampled readers.

| Metric | Target | Aspiration |
|---|---|---|
| Holdout WER | ≤2.5% | ≤2% |
| Technical instruction WER | Establish baseline | ≤2% |
| Technical terminology accuracy | Establish baseline | ≥99% |
| Critical instruction errors | Establish baseline | Zero observed |
| Conversational instruction WER | Establish baseline | ≤3% |

First scope: after approval, baseline 50–100 representative utterances covering commands, identifiers, paths, architecture, numbers, corrections and long instructions. Separately count consequential errors such as reversed negation, wrong environments or changed ports. Classify recurring errors and return for review before optimisation. Retain audiobook regression coverage. Firm technical targets await evidence.

## G002 · Preserve capacity for concurrent workloads

Accurate runtime 66 capture replay: 1,182 recordings, including noisy variants. Values are medians; long rows cover ten paired replays of a two-minute fixture. PSS is sampled process-tree proportional set size in decimal MB, excluding some driver allocations. CPU time sums user and kernel time. Lower is better.

| Metric | Baseline | Limit ≤ | Target ≤ | Aspiration ≤ |
|---|---:|---:|---:|---:|
| Peak PSS (MB) | 139.86 | 150 | 100 | 50 |
| Peak anonymous PSS (MB) | 17.11 | 25 | 15 | 10 |
| Preload PSS (MB) | 19.24 | 25 | 15 | 10 |
| CPU time (ms) | 254.25 | 275 | 200 | 100 |
| Long peak PSS (MB) | 176.39 | 200 | 150 | 100 |
| Long CPU time (ms) | 414.03 | 450 | 350 | 200 |
| Idle worker memory (MB) | Unknown | 0 | 0 | — |
| Idle worker CPU (%) | Unknown | 0 | 0 | — |

Verify all supported production inference runs on NPU. Assess CPU orchestration, residency, transfers, scheduling, useful throughput and energy where reliable. No utilisation quota. Profile under representative contention, identify the three largest avoidable costs and return for approval. Assess orchestration before riskier compression changes.

## G003 · Keep delivery predictable

Times in ms, lower is better. Same Accurate replay as G002; release-to-output excludes typing. Unknown baselines have provisional thresholds.

| Metric | Baseline | Limit ≤ | Target ≤ | Aspiration ≤ |
|---|---:|---:|---:|---:|
| Recording activation | Unknown | 150 | 100 | 50 |
| Median release to output | 213.42 | 300 | 200 | 100 |
| P95 release to output | 311.20 | 500 | 300 | 200 |
| Two-minute release to output (median) | 1114.64 | 1500 | 1000 | 500 |
| Median release to first typed character | Unknown | 350 | 250 | 150 |

Lose no opening speech. Baseline activation and actual desktop delivery through completed typing with controlled replay. Identify P95/P99 delays and dominant costs before considering overlapping inference or delivery changes. Prefer consistent delivery; accept modest latency tradeoffs within limits for G001/G002. Stop chasing medians once targets hold unless other outcomes improve.

## G004 · Preserve instructions (release gate)

Require zero unintended insertions, deletions, substitutions, interpreted corrections, destination-driven rewrites or command submissions. Require 100% raw-mode preservation and exact intended delivery on successful sessions. Any observed violation blocks release.

Replay synthetic transcripts across recognition → formatting → delivery → receiving application. Cover negation, corrections, hesitation, repetition, reversal, identifiers, numbers, spoken formatting and terminal safety. Destination focus follows [D001](decisions/D001-focused-window-delivery.md): a user changing focus before typing begins does not by itself constitute unintended delivery under this gate, while `P001` and `G004` still protect the wording and integrity of the text. Run `python -m unittest quality.test_verbatim` as partial coverage. Recheck on relevant changes, investigate every failure and expand tests for new failure classes. Stop once correctness is established.

## G005 · Improve recognition with local context

Baselines unknown. Compare matched terminology and ordinary speech with and without context, including confusable terms. Accuracy targets are provisional. All overhead must fit G002/G003.

| Metric | Target | Aspiration |
|---|---:|---:|
| Technical and project vocabulary accuracy (each) | ≥95% | ≥99% |
| Relative terminology error reduction | ≥25% | ≥50% |
| General speech | No demonstrated regression | No regression |
| Added median latency | ≤10 ms | ≤5 ms |
| Added active memory | ≤10 MB | ≤5 MB |
| Added idle worker memory | 0 MB | 0 MB |
| Offline availability | 100% | 100% |

Evaluate explicit vocabulary first, then authorised project extraction and context weighting. Check false substitutions, decoder feasibility and overhead before expanding sources. Seek separate approval before persistent learning from confirmed corrections. Consider external dictionaries only for optional local enrichment. Follow P001, P005 and P006.

## G006 · Operate reliably and privately

Full matrix unmeasured. Under supported conditions require ≥99.5% successful sessions (target ≥99.9%) and ≥99% successful recovery from recoverable failures (target 100%). Report sample sizes, denominators and uncertainty.

Release gates: 100% prepared offline functionality and configuration preservation during upgrades. Zero unauthorised external communications, audio or transcript persistence, orphaned processes, duplicate transcriptions, silent operational failures or unintended delivery. Block on privacy violations and data loss.

Use controlled failure injection and repeated sessions. Cover network loss, unavailable NPU, corrupt assets, microphone loss, racing shortcuts, focus changes, memory pressure, interrupted capture or upgrades and stale external sources. Fail safely, release resources, preserve working installations and explain recovery without sensitive data. Maintain coverage as failures emerge; avoid permanent monitoring and telemetry.

## G007 · Advance experimental knowledge

Each P008 mandate sets scope, intended learning, exceptions, effort and resource limits, evidence requirements, stopping conditions and triggers for renewed approval. Require authorisation and compliance with effort bounds for every experiment, reproducibility and discoverable documentation for every significant investigation, and adequate evidence for every conclusion.

Assess production impact, reproducible knowledge gained and decisions clarified separately. Track cumulative gains against original comparable baselines with methods and limitations. Record durable findings via `.agents/research/index.md`. Conclude **adopt** (subject to separate approval), **refine**, **defer**, **reject** (include reconsideration conditions) or **inconclusive** (state remaining uncertainty). No experiment or adoption quotas.
