#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.build/blood-sdk:$PATH"
mkdir -p .blood-trials
repo=$(mktemp -d "$PWD/.blood-trials/operator-XXXXXX")
echo "$repo"
mkdir "$repo/operators"
cp operators/{linear,mvn,tests}.blood "$repo/operators/"
echo 'Package { name: "operators" }' > "$repo/operators/package.blood"
case "$1" in
  linear-five|linear-six)
    sed -i '/^    let rows = x.len()/,/^    }$/d; /^\/\/ Five input rows/,/^\/\/ Convert the constant/{ /^\/\/ Convert the constant/!d; }' "$repo/operators/linear.blood";;
  wav)
    sed 's/namespace lulabye/namespace operators/; /^@export/d; /^    if width == 2 {$/,/^    } else {$/c\    if width == 2 { return 0 } else {' blood/wav.blood > "$repo/operators/wav.blood"
    sed 's/namespace lulabye/namespace operators/' blood/wav_tests.blood > "$repo/operators/wav_tests.blood";;
  functions|attention|patches)
    echo "namespace operators" >"$repo/operators/$1.blood"
    cp "operators/trials/$1.blood.in" "$repo/operators/$1_tests.blood";;
  *) echo "Unknown operator ticket" >&2; exit 2;;
esac
cp operators/PLAN.md "$repo/SPEC.md"
cd "$repo"
printf 'operators/.blood/\n.pi-waves/\n' >.gitignore
git init -q
git add operators SPEC.md .gitignore
git -c user.name=LulaBye -c user.email=local@localhost commit -qm base
python3 - "$@" <<'PY'
import sys,json
workers=[]
for name in sys.argv[1:]:
    target=name.split('-')[0]
    workers.append(dict(id=name,allowed_paths=[f"operators/{target}.blood"],spec_section=f"### {name}",
        prompt="Follow your section of SPEC.md. Read only this isolated worktree. Never inspect parent directories. Use blood guide language or blood show. Edit only your assigned file. Run your gate. No dependencies, unsafe or test edits.",
        gate_cmd="cd operators && blood test --release && blood check && blood lint"))
json.dump(dict(name="cpu",language="custom",spec_file="SPEC.md",model="tinybox/deepseek-v4.1-flash-1214-flare",thinking="low",max_concurrency=4,timeout_secs=360,max_turns=24,gate_max_retries=3,auto_commit=False,workers=workers),open('wave.json','w'))
PY
pi-wave run wave.json --no-telemetry
pi-wave review .pi-waves/cpu/out/results.json
