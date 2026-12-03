# E02 lane spec — generated-suite baseline checker (PR #78)

Lane: `sce-realization-gap-w3-e02`, branch `campaign/sce-realization-gap-w3-e02`,
base `main` at `42b06ca`.

Write paths: `tools/suite_baseline.py`, `tests/test_suite_baseline.py`,
`docs/evidence/realization-gap-2026-12/E02-generated-suite-baseline.md`,
`docs/evidence/realization-gap-2026-12/E02/**`.

Non-goals: this lane does not run `tools/build_rehearsal_venv.py`,
`tools/rehearse_product.py` or `tools/run_conformance_suite.py`, and does not
fetch Gate_SDK or l9-conformance. Running the rehearsal for an observed baseline
is an owner decision, so the committed record stays `status: blocked`.

## Acceptance

1. A `baseline_observed` record whose `suite_digest` or `closure_digest` is
   absent, empty or not well-formed (`sha256:` + 64 hex) is refused, and so is
   one whose digests cannot be bound from, or do not match, the evidence of the
   executed suite (Codex thread 4790558282: `None == None` used to pass). The
   evidence is the compiler-emitted fixture IR of the rendered suite
   (`conformance/fixture-ir.json`, `l9.fixture-ir/v1`), which the record names
   as `suite_ir`: `closure_digest` is its `subject.closure_digest` (the consumed
   ProductManifest closure digest, equal to its `provenance.closure_digest`)
   and `suite_digest` is its semantic digest. The checker refuses a record that
   names no suite IR, and a suite IR that is absent, unreadable, of another
   schema, carries a malformed closure digest, or whose provenance disagrees
   with its subject. The venv receipt binds only the installed commits.
   Reason (CTO decision at the cede6c2 audit): `tools/build_rehearsal_venv.py`
   emits no `suite_digest` or `closure_digest`, so requiring them on the venv
   receipt would make every real observed run fail; the digests belong to the
   evidence that records the executed suite and closure.
2. A `baseline_observed` record whose `executed_cases` is inconsistent with the
   classified total is refused, under one documented counting rule that states
   explicitly how `skip` is treated (Codex thread 4790558293: `executed_cases: 1`,
   `case_total: 0`, all counts zero used to pass).
3. Wrong pins are refused: a record (observed or blocked) whose declared
   `pins.gate_sdk` is not `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` or whose
   `pins.l9_conformance` is not `b9d8153797f053712443e96b328cd49babe4f856` is
   refused, even when the receipt agrees with the wrong pins.
4. Each refusal above, plus the existing ones (zero executed cases, receipt
   commit differing from the pin, counts not summing to `case_total`, stale
   receipt digest), is proven by its own test in `tests/test_suite_baseline.py`;
   the committed blocked record still evaluates to `BLOCKED` (exit 0, never
   `PASS`).
5. Specimen attribution stays as committed:
   `tests/specimens/l9-state-711da68/SPECIMEN.yaml` records provenance
   `source_repository: Quantum-L9/l9-wip`, `source_pull_request: l9-wip#39`,
   `source_revision: 711da68` (an l9-state product snapshot carried from
   l9-wip). The E02 doc states this provenance explicitly where `711da68` is
   named, citing `SPECIMEN.yaml`.
6. The scope-disjointness record `E02/scope-disjointness-a04b-e02.json` is
   re-checked against base `42b06ca`: both scopes' globs are expanded against
   that tree, the lists and the empty intersection are confirmed, and the record
   is corrected if not.
7. Targeted tests only: `python -m pytest tests/test_suite_baseline.py` green;
   `ruff check` and `ruff format --check` clean on the changed `.py` files.

## Lane decisions

- Counting rule: `executed_cases == case_total - skip`. A skip is collected but
  never executed; all six other classes count as executed. Chosen over
  `executed_cases == case_total` because it makes an all-skip run a zero-executed
  run, which the checker already refuses.
- The contract pins are constants in `tools/suite_baseline.py`
  (`EXPECTED_PINS`) and are checked before any status-specific rule, so a
  `blocked` record with wrong or missing pins is refused too.
- Boolean `executed_cases` / counts are rejected as non-integers.
- Audit at cede6c2 (auditor tests in 6fd2868): a receipt listing one
  distribution twice after PEP 503 name normalisation is refused as conflicting
  evidence, and a count under any class outside the seven is refused, naming
  the class.
- `suite_digest` is recomputed by the stdlib checker with the same canonical
  JSON as `engine/canonical.py` (`sort_keys`, `(",", ":")` separators,
  `ensure_ascii=False`, UTF-8), so the checker stays stdlib-only and imports no
  compiler code.
