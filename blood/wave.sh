#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
part=${1:?choose collapse, cut, window, assemble, cleanup, normalize, filterbank, mel, mel8, window8, fft8, fused, wav or best}
case $part in collapse|cut|window|assemble|cleanup|normalize|filterbank|mel|mel8|window8|fft8|fused|wav|best) ;; *) exit 2;; esac
export PATH="$PWD/.build/blood-sdk:$PATH"
blood --version | grep '^blood 0\.0\.19 '
mkdir -p .blood-trials
repo=$(mktemp -d "$PWD/.blood-trials/trial-XXXXXX")
echo "Review in $repo"
mkdir "$repo/blood"
cp SPEC.md "$repo/"
cp blood/*.blood "$repo/blood/"
cd "$repo"
# Replay from a stub while keeping the other reviewed examples in scope.
target="blood/$part.blood"
# For shared kernels preserve the ABI wrapper, stubbing the actual implementation.
case $part in
  window8|mel8|fft8)
    sed -n "1,/^fn run_$part(/p" "$target" > stub.tmp
    mv stub.tmp "$target" ;;
  *)
    header=$(grep '^pub fn ' "$target")
    printf 'namespace lulabye\n\n@export("lb_%s")\n%s\n' "$part" "$header" >"$target" ;;
esac
if [[ $part != window ]]; then echo '    0' >>"$target"; fi
echo '}' >>"$target"
printf 'blood/.blood/\n.pi-waves/\n' >.gitignore
git init -q
git add SPEC.md blood .gitignore
git -c user.name=LulaBye -c user.email=local@localhost commit -qm baseline
cat >wave.json <<EOF
{
  "name":"blood-$part", "language":"custom", "spec_file":"SPEC.md",
  "model":"tinybox/deepseek-v4.1-flash-1214-flare", "thinking":"low",
  "max_concurrency":1, "timeout_secs":240, "max_turns":18,
  "gate_max_retries":3, "auto_commit":false,
  "workers":[{
    "id":"$part", "allowed_paths":["blood/$part.blood"],
    "spec_section":"### \u0060blood/$part.blood\u0060",
    "prompt":"Implement the stub using the passing examples in blood/. Read the prewritten tests and SPEC.md in this worktree. Stay inside this worktree for all source reads and searches. Never inspect parent directories, other trials or build artifacts. Use blood show for library signatures. Run cd blood && blood test --release. Do not edit tests or other files.",
    "gate_cmd":"cd blood && blood test --release && blood check && blood lint"
  }]
}
EOF
pi-wave run wave.json --no-telemetry
pi-wave review ".pi-waves/blood-$part/out/results.json"
worktree=".pi-waves/blood-$part/worktrees/$part"
git -C "$worktree" diff HEAD -- "$target"
(cd "$worktree/blood" && blood test --release && blood check && blood lint)
# Benchmark only after review of generated source. The scratch build never
# replaces the checkout library or worker.
echo "After review, run just blood-trial $repo/$worktree"
