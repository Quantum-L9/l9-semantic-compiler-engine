# W4-STATE — fresh read-only realization of Quantum-L9/l9-state@354a177

Subject: `Quantum-L9/l9-state` main `354a177e0fa7e3e50d7954df00ea9b5f796fccf7` (ADR-015, l9-state#3), carried as
[`tests/specimens/l9-state-354a177/`](../../../../tests/specimens/l9-state-354a177/SPECIMEN.yaml). Compiler:
this repository at lane base `11bc428681a0abe1200ce1e0d85389b4a0d20e90`, installed as `l9-semantic-compiler 0.18.0`
(RECORD `sha256:7064e3bbedcc6bdb1ff524075bc4479682ea5dda49ca377bdb6dd2c59b74a903`,
[`compiler-install.json`](rehearsal-354a177/compiler-install.json)). Pins: Gate_SDK `bc1c74c0`, l9-conformance
`af00129c` (0.2.0, wheel `sha256:51615f85…737a`, the same as E02). All evidence is under
[`rehearsal-354a177/`](rehearsal-354a177/); [`run-record.json`](rehearsal-354a177/run-record.json) binds every
file in that directory by sha256.

## Outcome

- **Both historical E02 refusals are cleared at 354a177.** `birth-closure` exits 0 with `closure_compiled`. At
  711da68 it exited 2 with exactly these two refusals.
- **The independent conformance runner executes, but every case errors.** `l9-conformance-run` exits 1. Receipt
  `sha256:c362eb93…a17a` reports `overall_verdict=error`, `birth_passable=false` and grade
  `candidate_authority_rehearsal`. All 70 collected cases (131 case runs) error in fixture setup: the product
  driver cannot find `product-topology.yaml`, because the runner's closure route lays out only the harness root
  and the closure carries no data files. Independently verified behaviors: **0**.
- **The compiler's own runner** (`tools/rehearse_product.py`, from the full product copy, so not independent)
  reports 73 cases pass and 1 is unresolved. 24 obligations pass and 7 are unresolved. The status is
  `rehearsal_failed`, because any unresolved obligation fails a rehearsal (`src/l9_semantic_compiler/product/rehearsal.py:3-5`).
- **The suite baseline** ([`baseline.json`](rehearsal-354a177/baseline.json)) evaluates to exit 0, `PASS`, exactly
  as observed. That PASS attests only to a well-formed, pin-bound, digest-bound observed record. Its counts are 70
  `fixture_setup_error` and 0 `valid_pass` (see gap G6).

## 1. Historical E02 refusals at 354a177

| E02 refusal (711da68) | Declaration at 354a177 | Result at 354a177 | Evidence |
|---|---|---|---|
| `conformance_driver_not_declared` (`repository_structure.conformance_driver`) | `repository-spec.yaml:130` `conformance_driver: l9_state_conformance_harness.driver:create_driver` | **cleared** | [`birth-closure.log`](rehearsal-354a177/birth-closure.log) (exit 0); [`closure/closure.json`](rehearsal-354a177/closure/closure.json) `driver_factory` (digest `sha256:efa18eeb…662c`) |
| `l9.semantic-compiler.error/UNRESOLVED_REFERENCE` (path-only Gate `implementation_ref`) | `product-topology.yaml:348` `implementation_ref: src/l9_state/bindings/gate.py::bind_handlers` | **cleared** | no node-stage refusal; node artifact built ([`closure/node-evidence/compilation-receipt.yaml`](rehearsal-354a177/closure/node-evidence/compilation-receipt.yaml), manifest `sha256:7448f26d…b246`) |

For comparison, E02's `rehearsal-af00129c/birth-closure.log` records exit 2 with both refusals (unchanged; see
`docs/evidence/realization-gap-2026-12/E02/rehearsal-af00129c/run-record.json`).

## 2. Fixture cases and obligations

Denominators are those of the compiled fixture IR and conformance IR
([`closure/fixture-ir.json`](rehearsal-354a177/closure/fixture-ir.json),
[`closure/conformance-ir.json`](rehearsal-354a177/closure/conformance-ir.json)). They equal E02's 74 cases and 31
obligations.

| Denominator | Total | By class |
|---|---|---|
| Fixture cases | 74 | 73 `executable`, 1 `unresolved` (`state.create.transport_idempotency_key_must_match_operation`, blocked by `urn:l9:state:unknown:FixtureContextTransportIdempotencyKey`) |
| Laws / obligations | 31 | 27 `fixture_replay`, 3 `static_inspection`, 1 `external_runtime_evidence` |
| Obligation dispositions (IR) | 31 | 24 executable, 7 unresolved (3 static_inspection, 1 external_runtime_evidence, 3 fixture_replay: STATE-IDEMP-001, STATE-GATE-001 and STATE-PROBLEM-001, each with a witness on the unresolved case) |

| Run | Cases pass / fail / error / unresolved | Obligations pass / fail / error / unresolved | Source |
|---|---|---|---|
| **Independent: `l9-conformance-run` (of record)** | 0 / 0 / 70 / 4 not executed¹ | 0 / 0 / 24 / 7 | [`conformance-receipt.json`](rehearsal-354a177/conformance-receipt.json) |
| Compiler: `tools/rehearse_product.py` | 73 / 0 / 0 / 1 | 24 / 0 / 0 / 7 | [`rehearse-product/rehearsal_record.json`](rehearsal-354a177/rehearse-product/rehearsal_record.json), [`pytest.log`](rehearsal-354a177/rehearse-product/pytest.log) |

¹ The runner collects only cases named by executable obligations' execution plans. It skipped the unresolved
case and 3 executable cases witnessed only by unresolved obligations: `state.create.operation_collision_has_no_effect`,
`state.get.missing_object_is_problem` and `state.history.missing_object_is_problem`.

**Conformance receipt verdict:** `overall_verdict: error`, `birth_passable: false`, evidence grade
`candidate_authority_rehearsal`, receipt digest
`sha256:c362eb931a4a5738ab385d064c7bc95b8953887ffc66c9dcedf4b2d2e1c7a17a`. Open evidence obligations in the birth
gate: STATE-DOMAIN-001, STATE-PROVIDER-001, STATE-BIRTH-001 and STATE-BUDGET-002.

**Cause of the 70 errors (diagnosed, not of record).** The runner deletes its case directories, so the run was
repeated over a copy, with `subprocess.run` wrapped to keep each pytest output
([`runner-diagnostic/summary.json`](rehearsal-354a177/runner-diagnostic/summary.json),
[`case-000-pytest-output.txt`](rehearsal-354a177/runner-diagnostic/case-000-pytest-output.txt)). All 131 runs end in
one error: `FileNotFoundError: '<case-dir>/harness/product-topology.yaml'`, raised from the product driver
(`src/l9_state_conformance_harness/driver.py:56-59,170`). The driver resolves `product-topology.yaml`,
`contracts/STATE_HARNESS_SURFACE.yaml` and `contracts/STATE_HARNESS_CONTRACTS.yaml` from `Path(__file__).parents[2]`.
The runner (`l9_conformance/harness.py:12-16`, `lay_out` at `:159-171`) supports declared harness `data_files` for
exactly this State pattern. But its closure route builds the `HarnessRequest` without them
(`l9_conformance/closure.py:369-375` at af00129c), and `l9.conformance-closure/v1` `driver_factory` has no field to
carry them (`closure/closure.json`; `l9_conformance/closure.py:140-152`).

## 3. Authority

- **Rehearsal copy.** The compiler's `semantics.lock.yaml` is applied by `tools/rehearse_product.py` `_product_copy`
  (unchanged). Its `current_global_sources` are byte-exact from `Quantum-L9/.github` `95015fcb` (v3.47.0).
  `_product_copy` writes `effective_revision: Quantum-L9/.github@<baseline_revision>`, and the lock's
  `baseline_revision` is `31b4f4f6`, so the closure and conformance IR record
  `authority_revision: Quantum-L9/.github@31b4f4f699becb1437b4804c308650bbad60c00e`
  (`tools/rehearse_product.py:122-124`; gap G7).
- **l9-state's own lock (dcd9d009), run once.** This was a direct `birth-closure` over a `git archive` of 354a177,
  without editing l9-state. It exits 0 with `closure_compiled`
  ([`own-lock-birth-closure.log`](rehearsal-354a177/own-lock-birth-closure.log),
  [`own-lock/closure.json`](rehearsal-354a177/own-lock/closure.json)), and the closure records
  `Quantum-L9/.github@dcd9d0092740756c19ac681d399bd438409bdc52`. Its conformance IR differs from the rehearsal
  copy's only in `authority`, `provenance` and `subject`. The obligations and dispositions are identical, and the
  driver factory digest is identical (`sha256:efa18eeb…662c`).

## 4. Gap table

| # | Gap | Taxonomy class | Owner repository | Evidence |
|---|---|---|---|---|
| G1 | Harness data files never reach the independent runner. `l9.conformance-closure/v1` `driver_factory` has no `data_files` field, and the l9-conformance@af00129c closure route (`closure.harness_request`) builds the `HarnessRequest` without them, although its harness API supports them for this State pattern. So all 70 collected cases error in setup. Minimal witness: §4.1. | external dependency limitation | Quantum-L9/l9-conformance, plus the closure contract's semantic owner (routed by the CTO, W4-STATE-A1 item 4; not patched here) | `g1-witness/g1-witness-output.json`; `l9_conformance/closure.py:360-375`, `harness.py:12-16,159-171` (installed wheel); `closure/closure.json`; `conformance-receipt.json` |
| G2 | Merged into G1 (W4-STATE-A1 reclassified the runner and contract halves as one external dependency limitation). | — | — | — |
| G3 | One fixture case is not expressible: `state.create.transport_idempotency_key_must_match_operation` is blocked by `urn:l9:state:unknown:FixtureContextTransportIdempotencyKey`. That leaves STATE-IDEMP-001, STATE-GATE-001 and STATE-PROBLEM-001 unresolved. *Inference:* the fixture-IR has no fixture-context term for a transport idempotency key. | unresolved shared semantics | Quantum-L9/.github (`l9.fixture-ir/v1`; closure `schema_binding.source`) | `tests/specimens/l9-state-354a177/fixtures/conformance/STATE_FIXTURE_CASES.yaml:1276`; `rehearse-product/pytest.log` |
| G4 | Static-inspection laws STATE-DOMAIN-001, STATE-PROVIDER-001 and STATE-BIRTH-001 have no independent qualifier. The runner lists them as open evidence obligations. | independent qualification gap | Quantum-L9/l9-conformance | `conformance-receipt.json` `birth_gate.open_evidence_obligations` |
| G5 | External-runtime-evidence law STATE-BUDGET-002 has no independent qualifier and no evidence input. | independent qualification gap | Quantum-L9/l9-conformance | `conformance-receipt.json` `birth_gate.open_evidence_obligations` |
| G6 | `tools/suite_baseline.py` prints `PASS` for a `baseline_observed` record whose counts are all `fixture_setup_error`, with 0 `valid_pass`. It checks record form, pins and digests, never outcomes. Fixed separately in W4-STATE-A1 PR-2; this record predates the fix. | compiler defect | Quantum-L9/l9-semantic-compiler-engine | `tools/suite_baseline.py:326-353`; `suite-baseline.log`; `baseline.json` |
| G7 | The rehearsal copy's closure records `authority_revision` `31b4f4f6` (lock `baseline_revision`), while the authority bytes it resolved are from `95015fcb`. Fixed separately in W4-STATE-A1 PR-3; this closure predates the fix. | compiler defect | Quantum-L9/l9-semantic-compiler-engine | `tools/rehearse_product.py:122-124`; `closure/closure.json` `authority_revision`; `semantics.lock.yaml:4,17` |
| G8 | The product declares no fixture profile (`unk.fixture-profile`), and closure `profile_refs` is empty. The 4 admission candidates are unclaimed, which caps the grade at `candidate_authority_rehearsal`. | missing product declaration | Quantum-L9/l9-state | `closure/conformance-ir.json` `unknowns`; `closure/birth-requirements.json` `admission_candidates` |
| G9 | Core's pip-audit job (`Organization CI (Core)`, l9-ci-core `.github/workflows/org-ci.yml@a52254e4`) treats this PR's immutable specimen manifest `tests/specimens/l9-state-354a177/pyproject.toml` as a changed dependency manifest (trigger regex at line 781). It then audits the repository root, which has no `uv.lock`, `requirements.txt` or `requirements/*.lock`, and fails "audit incomplete" (line 855). The check is not required on this repository. Ruled by the CTO (W4-STATE, answer on #98): recorded here and routed to Core; no root lock is added and Core is not changed. | external dependency limitation | Quantum-L9/l9-ci-core (Core workflow) | engine#98 run 47449925002, job 145448796791; https://github.com/Quantum-L9/l9-semantic-compiler-engine/pull/98#issuecomment-7427567133 |

Routing:
- **G1** goes to l9-conformance and to the closure contract's semantic owner, routed by the CTO.
- **G3** goes to the `.github` fixture-IR owner.
- **G4/G5** go to l9-conformance.
- **G8** goes to l9-state.
- **G9** goes to Quantum-L9/l9-ci-core. The routing issue is drafted; filing it awaits permission in this session.
- **G6 and G7** are fixed in their own compiler PRs (W4-STATE-A1 PR-2 and PR-3), separate from this evidence.
  The closure and baseline recorded here predate those fixes and are left as recorded. Until G7 lands, the
  `authority_revision` in `rehearsal-354a177/closure/closure.json` is the pre-fix `31b4f4f6` value.

No local stand-in fills any gap. The diagnostic re-run and the G1 witness only observe; neither is counted.

### 4.1 G1 minimal witness

[`g1-witness/g1_witness.py`](g1-witness/g1_witness.py) reproduces G1 with one driver construction. That is the
step every case's `l9_run` fixture performs. It uses only the runner's own public functions, exactly as
`run_case` does (`closure.load`, `node_artifact.load`/`python_path`, `closure.harness_request`, `harness.bind`,
`harness.lay_out`). Nothing is patched. It was run with
`<venv>/bin/python -I -B g1_witness.py <scratch>/run` over the run directory of record. Its output,
[`g1-witness/g1-witness-output.json`](g1-witness/g1-witness-output.json), shows:

- `request_data_files` and `binding_data_files` are both `[]`;
- the laid-out tree holds only the four files of `src/l9_state_conformance_harness/`, and
  `product_topology_in_layout` is `false`;
- `create_driver()` exits 1 with `FileNotFoundError: '<tmp>/harness/product-topology.yaml'`. That is the same
  error the 131 case runs end in (`runner-diagnostic/summary.json`).

### 4.2 Secret-scan triage (W4-STATE-A1)

`make pr`'s gitleaks step flagged `generic-api-key` at two places:

- **`tests/specimens/l9-state-354a177/contracts/STATE_HARNESS_CONTRACTS.yaml:142`** (`cursor_secret`). This is the
  conformance harness's fixture environment value, which the harness driver feeds to its cursor codec (l9-state
  `src/l9_state_conformance_harness/driver.py:217`).
- **`tests/specimens/l9-state-354a177/fixtures/CURSOR_VECTORS.json:4`** (`secret_utf8`). This is the HMAC key of
  the published cursor test vectors.

Production reads its secret from `L9_STATE_CURSOR_SECRET` (`repository-spec.yaml` `node_runtime`), so neither is
a credential. Both values are byte-identical to those in the 711da68 specimen already on main. The CTO triaged
them; I verified the claim independently.

They are recorded in `.gitleaksignore` by exact fingerprint, in both forms: `commit:file:rule:line` for CI git
mode and `file:rule:line` for the changed-files dir scan. No rule or path is disabled. The local gate applies a
workspace `.gitleaksignore` only with the Cursor-Governance fix in Quantum-L9/Cursor-Governance#1513 (W4-STATE-A1
PR-4).

## 5. Suite baseline

[`baseline.json`](rehearsal-354a177/baseline.json) is a `l9.suite-baseline/candidate-1` record with status
`baseline_observed`, subject `tests/specimens/l9-state-354a177`, and pins equal to the tool's `EXPECTED_PINS`. Its
`case_total` 70 equals `executed_cases` 70, all `fixture_setup_error`. `suite_digest` and `closure_digest` are bound
from `closure/fixture-ir.json`. `python3 tools/suite_baseline.py docs/evidence/realization-fidelity-w4/STATE/rehearsal-354a177/baseline.json`
gave **exit 0, stdout `PASS`** ([`suite-baseline.log`](rehearsal-354a177/suite-baseline.log)). The tool accepted the
new specimen without a code change, because it has no subject check. The PASS is recorded as observed and is
**not** a conformance pass (G6).

## 6. Metrics

| Metric | Value |
|---|---|
| Installable | **yes**: the compiler (0.18.0) and the rehearsal venv (Gate_SDK 1.3.2 @bc1c74c0, l9-conformance 0.2.0 @af00129c, pytest 9.1.1) |
| Executable | **yes**: the closure compiles and the independent runner executes 70 cases; every case errors in setup (G1/G2) |
| Independently verified behaviors (runner receipt) | **0**: 0 cases pass and 0 obligations pass in `conformance-receipt.json` |
| Compiler-run behaviors (not independent) | 73 cases pass, 24 obligations pass |

Wall time per step ([`steps.jsonl`](rehearsal-354a177/steps.jsonl)):

| Step | Exit | Wall (s) |
|---|---|---|
| compiler-install (fresh venv, `--no-cache-dir`) | 0 | 3.48 |
| rehearsal-venv (`tools/build_rehearsal_venv.py`) | 0 | 11.06 |
| prepare (`_product_copy`) | 0 | 0.08 |
| birth-closure (`--source-revision` 354a177…) | 0 | 3.32 |
| conformance-run (`l9-conformance-run --timeout 60`) | 1 | 185.45 |
| rehearse-product (`tools/rehearse_product.py`) | 0 | 6.11 |
| own-lock-birth-closure (dcd9d009) | 0 | 3.33 |
| suite-baseline | 0 | 0.06 |

Manual engineering steps required:

1. Build the specimen from l9-state git objects: plain files, a deterministic `source.tar.gz` and `SPECIMEN.yaml`
   with git blob sha1s. No tool exists. The archive builder was first checked by reproducing the 711da68 archive
   byte for byte.
2. Call `tools/rehearse_product.py` `_product_copy` (a private function) through a hand-written shim, to prepare
   the specimen copy. There is no CLI for it.
3. Lay out the runner work directory by hand: `closure/` from `<bc-out>/conformance` and `product/` from the
   prepared copy.
4. Choose `--schemas` (`tests/specimens/github-semantics-f1-v3.40.0/semantics`) and `--authority-revision`
   (`Quantum-L9/.github@95015fcb…`) for `rehearse_product.py` by hand.
5. Diagnose the runner errors with a `subprocess.run` wrapper, because the receipt carries no case output and
   case directories are deleted.
6. Transcribe the baseline counts from the receipt into `baseline.json` by hand.
7. Make a `git archive` copy of l9-state for the own-lock run, so the source repository is never written.

## 7. Notes

- **Stale pin.** `docs/evidence/realization-gap-2026-12/E02/LANE-SPEC.md` still names l9-conformance `b9d8153`
  (`b9d8153797f053712443e96b328cd49babe4f856`, line 39). That pin was superseded by `af00129c` under DEC-10 OPT-10B.
  It is noted here and left unedited.
- **Byte-unchanged paths.** `tests/specimens/l9-state-711da68/**` and `docs/evidence/realization-gap-2026-12/E02/**`
  are unchanged against the base.
- **Read-only.** Nothing was written to Quantum-L9/l9-state, l9-conformance or Gate_SDK. No memory writes were made
  (D3).

## Lessons

- *[unresolved shared semantics]* Clearing a product's closure declarations moves the realization boundary to the
  closure contract. A harness that reads product files needs a declared, digest-bound data-file set carried from
  RepositorySpec through the closure to the runner. The compiler's own runner hides this gap, because it runs from
  the whole product copy.
- *[independent qualification gap]* Only the independent receipt counts as verification. The same suite that
  passes 73/74 under the compiler's runner scores 0 under the independent runner, so the compiler's rehearsal
  status must never stand in for a receipt.
- *[compiler defect]* A baseline checker that judges record form but not outcomes can print `PASS` over an
  all-error run. Readers need the receipt verdict next to it.
- *[compiler defect]* The `authority_revision` a rehearsal records must name the revision the authority bytes came
  from. Otherwise the evidence binds the wrong authority coordinate.
- *[external dependency limitation]* Runner diagnostics are not observable from the receipt, because case output is
  discarded. A failed independent run currently needs ad-hoc instrumentation to classify.
