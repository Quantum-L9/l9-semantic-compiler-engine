# Lane W4-COG — LANE SPEC (verbatim from the CTO brief)

Lane W4-COG — COG-SEMANTIC-REBIRTH-01 build test: pin, native compile, factory probe (campaign sce-realization-fidelity-w4).

## SPEC
- docs/evidence/cog-rebirth-01/LANE-SPEC.md (write this brief's SPEC and NON-GOALS into it verbatim as your first commit)
- docs/evidence/cog-rebirth-01/pack-v0.4/ holds the verified pack, byte-identical; `sha256sum -c SHA256SUMS.txt` passes inside it.
- docs/evidence/cog-rebirth-01/W0-PINS.md records, with their SHAs:
  - compiler origin/main;
  - .github main and its admitted release;
  - l9-repo-template main and its semantic-compiler.pin.json;
  - the current state of l9-conformance#10 (G1).
- docs/evidence/cog-rebirth-01/W2-NATIVE-COMPILE.md records the real `product-lock` and `product-build`, run on a scratch copy of the three roots with the compiler installed from current origin/main in an isolated venv, against the exact admitted .github authority git object store. It contains:
  - the exact commands;
  - exit codes;
  - stdout and stderr preserved byte for byte, with lock and outputs stored beside them;
  - a second run of the same inputs, diffed, showing identical output or the observed difference;
  - a per-obligation coverage matrix (generated, externally bound, product-owned residual, or unresolved), with source pointer, digest and owner for each;
  - every refusal classified as compiler-owned defect, local spec gap, global meaning gap, binding gap, or conformance gap.
- docs/evidence/cog-rebirth-01/W3-FACTORY-PROBE.md says, read-only and citing file:line at the current l9-repo-template revision, whether each is still open or already fixed:
  - the factory pin mismatch;
  - the NODE_TARGET_BINDING activation conflict (G08).
- Any compiler-owned defect is recorded as a minimal red witness, with command and output, and is not fixed in this PR.
- No test or CI glob picks up YAML under docs/evidence/cog-rebirth-01: check tests/test_ci_selection_guard.py and Repo.mk, and show the check in the PR body. The existing targeted tests touched by placement still pass. The full suite is CI's; report it as "full suite NOT RUN (gate)".

## NON-GOALS
- No Node, no Gate, no make birth, no workflow dispatch and no repository creation. Remote birth (runbook §6) waits for the CTO to confirm that W1-W5 and the publication authorizations are in place.
- No hand-authored lock, manifest or binding.
- No node-build and no python-gate-node.
- No edits to the semantic roots.
- No pin override, CI waiver or topology hiding.
- No writes to .github, l9-repo-template, l9-conformance, l9-cognitive-runtime or any other repository than this lane's.
- No Memory writes (decision D3).
- Do not touch the files of other active lanes:
  - src/l9_semantic_compiler/**/birth_closure*, src/l9_semantic_compiler/**/driver_factory* (G1-C);
  - tools/rehearse_product.py (T2);
  - tools/build_specimen.py (T1);
  - tools/suite_baseline.py (T3).

## WRITE PATHS
- docs/evidence/cog-rebirth-01/**
