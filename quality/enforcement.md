# Local verification

Run from the checkout. Requires `just`, Linux with `libseccomp.so.2`, Python
3.11+ and `uv`. Prepare the pinned YAML reader once if the uv cache is empty:

```sh
uv run --no-project --with pyyaml==6.0.5 python -c 'import yaml'
```

Most recipes use the offline cache and fixed/fixture outputs. The prepared
offline and private-Sway delivery checks start real NPU inference and type only
into an isolated compositor, never the user's desktop or microphone. Packaging
is separate: `just package` alone makes no readiness claim.

| Command | Meaning |
|---|---|
| `just verify` | Validate mappings and run each distinct local recipe once. A local pass permits development to continue. |
| `just coverage` | Show the last matching local results and open gaps without running tests. No release certification from cache. |
| `just release-gates` | Run local verification and exit nonzero for outstanding invariant or release evidence. |
| `just check-governance` | Check IDs, mappings, recipe names and recorded mandate metadata. |
| `just test-verbatim`, `just test-delivery` | Recognised wording, raw output and bytes sent to stand-in desktop tools. |
| `just test-workers`, `just lint-runtime` | Worker lifecycle, error paths, voting shortcuts and selected runtime imports. |
| `just test-offline` | Repeat file and capture cases with socket creation denied, using fixed model output. |
| `just test-offline-prepared` | Exercise a real prepared runtime offline (file/capture, real NPU workers, sockets denied). Uses `LULABYE_TEST_CANDIDATE` when set; otherwise `.build/lulabye`. |
| `just test-delivery-desktop` | Private Sway/foot real typing, clipboard and verbatim replay with the prepared runtime. |
| `just check-consent` | Verify the consent/coverage audit lists every recorded mandate. |
| `just check-budgets ALL_LOG LONG_LOG` | Screen already collected paired Accurate capture logs against nine G002/G003 limits. |
| `just validation-status` | Inspect subsystem churn without rerunning or validating tests. |
| `just test-enforcement` | Exercise the enforcement logic itself when it changes. |

The [registry](../.agents/enforcement.yaml) names approved local recipes and
remaining release gaps. A gap stays open until a reviewed check covers it.
Replace the gap with its executable check; deleting a gap alone supplies no
evidence. Treat registry and justfile changes as code changes. Required IDs
come from [principles](../.agents/principles.md) and explicit release gates
in [goals](../.agents/goals.md). Limit static import checks to the packaged
Python paths. A flagged dependency requires review; static analysis cannot
prove absence of networking or CPU fallback.

## What the scorecard covers

- P001 ends at the driver's delivery boundary. G004 additionally requires
  verification in receiving applications. Follow [D001](../.agents/decisions/D001-focused-window-delivery.md)
  for focus changes. The tests never invoke a real `wtype` or `wl-copy`.
- P003, P005 and G006 still need evidence from the prepared runtime. The
  socket filter covers the test process and descendants. These fixtures
  cannot establish device placement, physical memory use or offline behaviour
  of real workers. Use the [replay methodology](README.md) only with applicable
  authorisation. The budget reader expects 1,182 short pairs and ten long
  pairs from `resources.py`, build 1 as candidate, and nearest-rank P95.
  Incomplete, mismatched or over-limit logs fail the screen. Establish build
  identity, fixture provenance, mode, uncertainty and workload equivalence
  separately before drawing conclusions. Logs never clear the gap by themselves.
- P008: `just check-mandates` checks `.agents/research/mandates/<id>-<topic>.md`
  and its link in `.agents/research/index.md`. YAML front matter includes
  `id`, `status`, `scope`, `updated` and optional `expires` (last valid date).
  Approved records need an `Approval reference:` line and either expiry or
  a `Stop condition:` line. Confirm the actual terms, resources, data,
  environment, deviations and stopping conditions against the user's approval
  before acting. No record authorises work by itself. Missing mandates grant
  no permissions. This checker cannot observe every experiment or authenticate
  consent. There is no automated exception bypass. Review a specific exception
  against the original approval and preserve the underlying result; experimental
  exceptions never transfer to a release.

## Revalidating checks

After completing a substantive review of a subsystem's checks, use
`just record-validation SUBSYSTEM` on the clean reviewed revision. This is a
manual record of work already done; it runs no tests and grants no approval.
Use the names from `just validation-status`. Unknown baselines stay unknown
until established. At 50% cumulative churn, review affected checks together
at the next relevant review. Git counts additions and deletions along the
first-parent history against nonblank lines in the baseline. It ignores
whitespace-only changes, blank lines and common documentation and generated
files. Review path mappings when code moves or generated sources change.

Results and baselines live in ignored `.agents/.state/`. Cached displays
require matching source fingerprints and, when mandates exist, the same date
to account for expiry. Date changes
do not schedule test revalidation. A changed check or known defect merits
immediate review regardless of churn.
