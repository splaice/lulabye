# LulaBye design principles

LulaBye transcribes spoken instructions primarily for agents. It also serves as a place to experiment with inference optimisations on an Intel Core 5 320 with 8 GB of RAM.

Invariants require explicit approval for exceptions. Depart from strong preferences only with evidence and a documented reason. During autonomous work, defer only unauthorised actions and continue within scope. Review adherence and deviations in conversation, with results and uncertainties. Authority changes only by explicit direction.

The checks below describe acceptance criteria. A proposed check is not evidence of a pass. P008 applies to experimental verification.

## P001 — Preserve the speaker's words · Invariant

The receiving agent interprets the instruction. Preserve recognised words, including repetitions, hesitations and corrections. Improve acoustic recognition and resolve competing hypotheses before formatting. By default, adjust only punctuation and case. Rewriting requires an explicit request; the destination application cannot opt in for the speaker.

**Example:** Keep “Friday, I mean Saturday” intact. Reducing it to “Saturday” loses information.

**Check:** Run `python -m unittest quality.test_verbatim`. Compare the default formatted output with the recognised word sequence. Fail on inserted, deleted or substituted words. Also verify that changing the destination alone never enables rewriting (`test_destination_cannot_enable_rewriting` in `just test-delivery`).

## P002 — Accuracy first · Strong preference

Misrecognised instructions can send an agent down the wrong path. Within approved resource and responsiveness budgets, prefer meaningful, reproducible recognition gains. Accept modest added latency for better accuracy. A gain confined to tuning clips is insufficient.

**Check:** Compare word error rate on identical recordings, including held-out speakers or utterances. Report technical terms, names and conversational speech separately, plus median and 95th-percentile release-to-output time. Use the [quality procedures](../quality/README.md); flag missing coverage or budgets as unverified.

## P003 — Resource efficiency and NPU-first execution · Invariant

Leave CPU and memory available for concurrent development workloads. Use the NPU for supported inference, minimise data movement and simultaneous model residency, reuse bounded buffers and release resources promptly. Avoid persistent idle workers. Prefer a smaller NPU implementation within latency limits over a faster one that requires a large resident CPU worker.

**Check:** Use `python quality/resources.py BEFORE AFTER --replay --manifest all --log NEW_LOG` for comparable builds with identical output. Compare peak and held process-tree PSS, CPU time and release latency. Separately verify device execution, idle cleanup and sustained memory under representative load; measure utilisation and energy where reliable. A budget breach requires an approved exception.

## P004 — Specialise for the target hardware · Strong preference

Focus engineering effort on the reference Intel NPU system. Use direct hardware interfaces, specialised instructions or memory management when measured benefits justify them. Avoid speculative portability layers. CPU fallback, GPU inference and other accelerators are outside current scope. A portable library that improves the reference system remains eligible.

**Check:** Review each abstraction for a current use, confirm the execution device and compare performance on the reference machine. Portability alone does not justify a regression.

## P005 — Offline operational independence · Invariant

After preparation, every core capability must work locally without a network, remote inference, authentication or licence checks. External sources may supply models, dictionaries or other local knowledge. Optional refreshes must never block dictation or impair existing capabilities. Never transmit private audio, transcripts or context without explicit authorisation.

**Check (proposed):** In an isolated prepared installation, exercise file and desktop dictation offline, then interrupt a knowledge refresh and repeat. Fail if an unavailable source causes delays, lost functionality or loss of previously prepared data.

## P006 — Local contextual intelligence · Strong preference

Use relevant on-device context to improve recognition within P001 and P003. Prefer derived terminology and confirmed corrections over raw history. Discard transient context promptly. Keep persistent knowledge bounded, inspectable and removable. Sensitive sources such as clipboard contents and private conversations require separate authorisation.

**Example:** Bias recognition toward an authorised project's identifiers. Never silently rewrite a recognised instruction to match them.

**Check (proposed):** Compare terminology errors and false substitutions with and without context on matched fixtures. Verify deletion, retention limits, offline operation and incremental CPU and memory cost.

## P007 — Experiment aggressively, ship selectively · Strong preference

Within P008, challenge architectural assumptions, try competing approaches and investigate small gains that may compound. Keep prototypes isolated. A slower kernel can yield useful evidence about a bottleneck without earning a place in production.

**Check:** Document the hypothesis, baseline, reproducible method, results, tradeoffs, conclusion and reusable findings. Preserve significant negative results and revisit conditions. Before adoption compare against production for correctness, recognition quality, latency, resources and maintainability. Require a demonstrated benefit and compliance with invariants.

## P008 — Authorised experimentation · Invariant

Obtain prior user approval for each experiment or a research mandate covering the area or topic. Within that scope, independently design, run, iterate and evaluate experiments. Approval covers only stated exceptions and limits. Expanding scope, adding an invariant exception or adopting experimental code in production requires a separate decision.

**Check before running:** Identify the approval, covered topic, resources, permitted data and exceptions. If coverage is unclear, defer that experiment and continue authorised work. For example, graph-loading approval alone does not cover an unrelated CPU recogniser trial. Opportunities and documentation may be investigated within existing permissions. Include deferred proposals in the completion review.
