#!/usr/bin/env bash
# W2-8 measurement runs. Args: <compiler checkout> <authority root> <inputs dir> <out dir> <python>
set -u
ENG=$1; A=$2; IN=$3; OUT=$4; PY=$5
REV=95015fcb19fa5125073d38b1f706088676853598
CAND=26b0ba5cae3176c6dfb90df15ad9bf1f9596ba33
GATE=l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1
C() { (cd "$ENG" && "$PY" -m l9_semantic_compiler "$@"); }
for r in r1 r2; do
  W=$OUT/$r; mkdir -p "$W/root"
  cp "$IN/product-topology.yaml" "$IN/repository-spec.yaml" "$IN/workflow-spec.yaml" "$W/root/"
  R=$W/root
  run() { name=$1; shift; C "$@" >"$W/$name.stdout" 2>"$W/$name.stderr"; echo $? >"$W/$name.exit"; }
  run 1-product-lock product-lock --topology "$R/product-topology.yaml" --repository-spec "$R/repository-spec.yaml" --workflow-spec "$R/workflow-spec.yaml" --authority-root "$A" --authority-revision $REV --output "$R/semantics.lock.yaml"
  COMMON=(--topology "$R/product-topology.yaml" --repository-spec "$R/repository-spec.yaml" --workflow-spec "$R/workflow-spec.yaml" --authority-lock "$R/semantics.lock.yaml" --authority-root "$A")
  run 2-product-build product-build "${COMMON[@]}" --output-dir "$W/build"
  run 3a-implementation-build-v1-gate-node implementation-build "${COMMON[@]}" --output-dir "$W/impl-v1-node" --target-binding l9.binding/python-gate-node@1
  run 3b-implementation-build-v1-dependency implementation-build "${COMMON[@]}" --output-dir "$W/impl-v1-dep" --target-binding l9.binding/python-dependency-package@1
  run 4-implementation-build-v2-candidate implementation-build "${COMMON[@]}" --output-dir "$W/impl-v2" --target-binding l9.binding/python-dependency-package@1 --pending-admission-gate $GATE --candidate-authority-root "$A" --candidate-authority-revision $CAND
  run 5-repo-contracts repo-contracts "${COMMON[@]}" --output-dir "$W/contracts"
  run 6-birth-closure birth-closure "${COMMON[@]}" --output-dir "$W/closure" --source-revision 50621935a3b745c52313f443fd802212b6a5daa9
done
