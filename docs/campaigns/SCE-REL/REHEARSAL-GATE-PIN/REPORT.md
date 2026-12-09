# REHEARSAL-GATE-PIN report

Campaign SCE-REL, lane REHEARSAL-GATE-PIN (builder). Spec:
[`../REHEARSAL-GATE-PIN.spec.md`](../REHEARSAL-GATE-PIN.spec.md). Base: `origin/main` @ `83abeea`.

## What is pinned

[`tests/test_rehearse_product_gate.py`](../../../../tests/test_rehearse_product_gate.py) rehearses the
l9-state specimen `tests/test_rehearsal_state.py` uses (`_rehearse`, `SPECIMEN`). The only variation is
the resolved-manifest gate: `compile_product` inside `l9_semantic_compiler.product.rehearsal` is
wrapped so the real build carries chosen gate values, with `resolved` and `unresolved` recomputed the
way `product/compiler.py` derives them (`resolved = not failed_checks` over the same
`resolved_manifest_gate`). The rehearsal therefore only ever sees builds the compiler can emit.

| Test | Gate | Asserts |
|---|---|---|
| `test_passing_pre_build_gate_is_its_own_passed_stage` | every pre-build check passes; `repository_structure_realized` false (the specimen's own state) | raw `build.resolved` is false; `stages` begins with `product_gate`; `stages.product_gate == {"resolved": True}`; no `product_gate` refusal |
| `test_failing_pre_build_gate_is_reported_failed_first_and_apart` | the first real pre-build check (sorted, not in `POST_BUILD_GATES`) false; realization still pending | `stages.product_gate == {"resolved": False}`; it is the first stage; exactly one `product_gate` refusal, `resolved_manifest_gate_failed` naming that check (never the realization check), and it is the first refusal of the record; status `rehearsal_failed`, no `execution` stage, no conformance IR or suite |

"Before the build stage" is read as the ordering in the rehearsal record (module docstring, stage 1
"product build and the resolved-manifest gate"). The failure is reported in `stages` first, and its
refusal comes before any refusal from a later stage. "Separately" is read two ways. The pre-build
refusal is its own `product_gate` refusal. The post-build realization check (`POST_BUILD_GATES`, W2-3)
is never one of those refusals.

## Local proof (mutation check)

All runs used a local venv built from `requirements-ci.txt` and `pip install -e '.[dev]'`:
`python -m pytest -q -p no:cacheprovider tests/test_rehearse_product_gate.py`. Each mutant was a
`git archive HEAD` copy in a scratch directory with one edit to
`src/l9_semantic_compiler/product/rehearsal.py`. The lane tree's `src/` was never edited.

| Code under test | passing-direction test | failing-direction test |
|---|---|---|
| main (`83abeea`) | PASS | PASS (`2 passed in 4.24s`) |
| M1, literal 9294e4e revert: `record["stages"]["product_gate"] = {"resolved": product.resolved}` | **FAIL** `assert {'resolved': False} == {'resolved': True}` | PASS |
| M2, over-correction: `record["stages"]["product_gate"] = {"resolved": True}` (the stage stops reporting the pre-build gate) | PASS | **FAIL** `assert {'resolved': True} == {'resolved': False}` |

The failing direction cannot fail against M1 with compiler-consistent input. When a pre-build check
fails, `product.resolved` is false, and the post-fix summary is false too. The two differ only when
realization alone is false. The refusal loop's realization exclusion predates 9294e4e (it is context,
not a change, in that diff). Only a gate that contradicts its own `resolved` flag can make the
failing direction fail against M1, and the compiler never emits one.

That is what the untrusted PEC patch (Cursor-Governance PR #1758) did. It mutated the gate after
compile and left `resolved` true. As a result its "passing" test also passed against M1, contrary to
its acceptance claim. This lane did not reuse it. The failing direction is proven against M2, the
regression that would actually break it, and the gap was raised to the CTO as `[RG-1/Q1]`.

## Registration

`tests/test_rehearse_product_gate.py` joins `repo-test-fast` in `Repo.mk` in its sorted position, in
a separate commit. Two rehearsals take ~4 s, under the ~6 s fast-list bound in `Repo.mk`.

## Spec hash

The spec's first line carries the CTO's `Brief-SHA256`. The brief body below it is this builder's
transcription. Its local sha256 (`ad3c110a…`, or `f020251d…` without the final newline) does not
reproduce the CTO's digest, because the canonical byte form of the brief was not supplied. The digest
line is recorded as sent.

## Non-goals kept

No change to `src/`, `tools/` or `CHANGELOG`. No skip, xfail or weakened assertion. No merge.
