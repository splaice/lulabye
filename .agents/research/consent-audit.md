# Consent and coverage audit — 2026-12-30

Reviewed actual experimental/prototyping actions against recorded user
approvals and mandates. No private audio, cloud transmission or model training
was performed.

| Mandate | Approval reference | Actual actions covered | Outcome |
|---|---|---|---|
| M001 | User: "approved" (H1 TinyASR adaptation screen, 2026-12-30) | Public TinyASR source/docs review; saved public-fixture H1 context-bias prototype on 100 clips; mandate/finding records | Covered; one bounded pass, refine |
| M002 | User: "Swarm up to 5 sub-agents to explore all items worth exploring. If needed have them prototype to evaluate." | Five isolated sub-agent sweeps of public source/fixtures; synthetic/analysis prototypes under `.build/research/`; no production changes | Covered; consolidated findings |
| M003 | User: "approved execute on phases 1-4" | Phase 1 formatting/guard/tests; isolated H2 prototype; synthetic context-guard fixture; packaging manifest; decisions D002 | Covered; implementation done |
| M004 | User: "continue" and "Create a plan for all of these and just them all until they are done." | H2 production streaming recorder/warm workers/driver; paced/resource validation; prepared offline and desktop receipt checks; local failure/privacy probes on public fixture | Covered; validation evidence recorded, release gaps reviewed |
| M005 | User: "1. approve M005 2. B can do C later if needed. 3. No 4. Agree with proposal" (2026-12-31) | Public pinned technical corpus and existing public fixtures; one 0.2.0 same-audio baseline/hotword pass; repository evidence and docs update | Covered; one bounded pass, evidence published |

All mandate files carry approval references and stop conditions; all findings
are linked in `.agents/research/index.md`. Remaining release gaps are listed in
`.agents/enforcement.yaml` and are not waived by this audit.
