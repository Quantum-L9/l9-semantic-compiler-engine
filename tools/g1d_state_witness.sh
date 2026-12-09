#!/usr/bin/env bash
# G1-D witness: State's v2 harness surface carries its data files to the independent runner.
#
# Reads committed git objects only (git archive), so neither source repository is written:
#   $1  l9-state checkout       $2  State revision (commit-ish)
#   $3  compiler checkout       $4  compiler revision (commit-ish)
#   $5  output directory (must not exist or be empty)
#   $6  python with l9-conformance installed and State's runtime dependencies
#
# Steps:
# 1. Archive State at $2 into <out>/product-src. Pin its authority to the compiler's admitted
#    catalogs, as tests/test_witness_state_unmodified.py does.
# 2. birth-closure with the compiler archived at $4 (PYTHONPATH=<compiler>/src) into <out>/bc.
# 3. Lay out the runner work dir: <out>/work/closure = <out>/bc/conformance,
#    <out>/work/product = the State copy.
# 4. Run l9-conformance-run in <out>/work; the receipt is <out>/work/receipt.json.
set -euo pipefail
state_repo=$1 state_rev=$2 compiler_repo=$3 compiler_rev=$4 out=$5 py=$6
mkdir -p "$out"
if [ -n "$(ls -A "$out")" ]; then echo "output directory is not empty: $out" >&2; exit 2; fi
mkdir "$out/product-src" "$out/compiler"
git -C "$state_repo" archive "$state_rev" | tar -x -C "$out/product-src"
git -C "$compiler_repo" archive "$compiler_rev" | tar -x -C "$out/compiler"
state_sha=$(git -C "$state_repo" rev-parse "$state_rev^{commit}")
compiler_sha=$(git -C "$compiler_repo" rev-parse "$compiler_rev^{commit}")
cp -R "$out/compiler/authority/admitted/.github" "$out/product-src/authority-admitted-github"
mkdir -p "$out/product-src/authority/admitted"
mv "$out/product-src/authority-admitted-github" "$out/product-src/authority/admitted/.github"
"$py" - "$out/compiler/semantics.lock.yaml" "$out/product-src/semantics.lock.yaml" <<'PY'
import sys
import yaml
lock = yaml.safe_load(open(sys.argv[1]).read())
authority = {k: lock["authority"][k] for k in ("repository", "baseline_revision", "current_global_sources")}
(revision,) = {s["source_revision"] for s in authority["current_global_sources"].values() if s.get("source_revision")}
authority["effective_revision"] = f"Quantum-L9/.github@{revision}"
open(sys.argv[2], "w").write(yaml.safe_dump({"schema": lock["schema"], "authority": authority}, sort_keys=False))
PY
set +e
PYTHONPATH="$out/compiler/src" "$py" -m l9_semantic_compiler birth-closure \
  --output-dir "$out/bc" --source-root "$out/product-src" --source-revision "$state_sha" \
  >"$out/birth-closure.stdout" 2>"$out/birth-closure.stderr"
bc=$?
set -e
echo "$bc" >"$out/birth-closure.exit"
if [ "$bc" -ne 0 ]; then echo "birth-closure exit $bc" >&2; exit "$bc"; fi
mkdir -p "$out/work"
cp -R "$out/bc/conformance" "$out/work/closure"
cp -R "$out/product-src" "$out/work/product"
set +e
(cd "$out/work" && "$(dirname "$py")/l9-conformance-run" --timeout 60) \
  >"$out/conformance-run.stdout" 2>"$out/conformance-run.stderr"
run=$?
set -e
echo "$run" >"$out/conformance-run.exit"
printf 'state=%s\ncompiler=%s\nbirth_closure_exit=%s\nconformance_run_exit=%s\n' \
  "$state_sha" "$compiler_sha" "$bc" "$run" >"$out/provenance.txt"
cat "$out/provenance.txt"
