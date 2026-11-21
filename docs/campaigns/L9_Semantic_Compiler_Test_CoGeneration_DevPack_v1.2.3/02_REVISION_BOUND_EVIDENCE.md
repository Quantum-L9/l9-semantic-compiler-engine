# 02 · Revision-bound evidence

Every fact in this pack was read at the revisions below. A fact without a revision is an opinion; a revision without a command is a rumour. Both are supplied.

## 2.1 Pins

| Surface | Revision | Role |
|---|---|---|
| `Quantum-L9/l9-semantic-compiler-engine` | `bfdb6bb66300a75942c949f18096d7b426cc063a` | only writable target; equals observed HEAD |
| `Quantum-L9/.github` | `08b2d072651083011a708c1ffd07497fc0d0e6b3` | semantic law, projections, schemas; read-only |
| `Quantum-L9/l9-conformance` | `b9d8153797f053712443e96b328cd49babe4f856` | independent runner (`run_closure`) and receipt verifier (`verify_receipt`); read-only; installed by commit into the rehearsal venv (DEC-10) |
| `Quantum-L9/Gate_SDK` | `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` | subject's runtime dependency, pinned by commit in the rehearsal venv (EVID-011); read-only |
| `Quantum-L9/l9-harness` | `7222dd8a6c27a9d70abda63eccd7c6ad8178fddc` | local replay mechanics; read-only |
| `Quantum-L9/l9-ci-core` | `acb734630f4da1e56ac7d7f4e54a437b6de4ae75` | required CI; read-only |
| `Quantum-L9/l9-repo-template` | `470363abc56cd27912024c40d2d15cd041963c1f` | repository baseline; read-only |

Re-verify with `git ls-remote <url> HEAD refs/heads/main`. If any pin has moved, this pack is stale and the delta must be re-read before execution; the campaign does not chase HEAD.

## 2.2 Verified at the pin

**Topology.** `product-topology.yaml` declares 16 `requirements.hard_constraints` as inline prose, `requirements.invariant_refs` `SC-001`…`SC-028`, `conformance.final_conformance_required: true`, `conformance.profile_refs` and `required_classes`. It declares no `fixture_case_refs`, no `harness_surface_ref` and no `law_index`. Its own conformance status resolves to `none_declared`.

**Fixture lowering.** `passes/fixture_lowering.py` requires the product document to carry `fixture_cases` and `unresolved` (refusal `fixture_document_block_missing`) and to declare `law_index` (refusal `law_index_source_not_declared`). Each law entry is `{law_ref, law_kind, statement, verification_class, source{artifact, revision, digest}}`.

**Birth.** `product/birth_closure.py:331` calls `verify_birth_ready(node, topology=…, product_manifest=…)` before any write; `write_birth_closure` writes files and never re-reads them. `passes/birth_ready.py` verifies unresolved entries, blocking birth unknowns, `SERVER_ENTRYPOINT_OBLIGATION` and the ASGI factory. Neither file mentions a suite, a closure or a birth gate. No coverage artifact exists anywhere in `product/`.

**Gate contract.** `l9-conformance/README.md` defines `observation_or_outcome.birth_gate` (CTO ruling `L9-NODE-PIPELINE-01`), with `birth_passable` true only when no obligation is `fail`/`error` and every `unresolved` is governed solely by `static_inspection` or `external_runtime_evidence`; an unresolved `fixture_replay` is not passable. Verdicts are `pass`, `fail`, `error`, `unresolved`; only `fixture_replay` is executable in v3.40.0.

**Authority.** `semantics.lock.yaml` is `mode: assumed_admitted_bundle`, `assumption_basis: explicit_user_instruction`, catalogs at `dcd9d009…` (v3.36.0), `baseline_revision: 31b4f4f6…`. `resources/conformance/BINDING.yaml` binds v3.40.0 at `41df652b…` with `authority_status: candidate_not_admitted`.

**Coordinate gap.** `repository-spec.yaml` authoritative entries carry `path`, `semantic_role`, `authority_source`, and no `coordinate`. `passes/declared_sources.py` resolves a coordinate to exactly one entry whose `coordinate` equals it. A `conformance.fixture_case_refs` entry is a `{ref, digest}` pair, and the ref is a URN.

**Subject.** `tests/specimens/l9-state-711da68` (executable subject; `202a630` carries byte-identical fixtures) carries `product-topology.yaml` with one `fixture_case_refs` entry and one `harness_surface_ref`, `invariants.yaml`, `repository-spec.yaml`, `source.tar.gz` and `fixtures/conformance/STATE_FIXTURE_CASES.yaml`. Its `law_index` holds 31 laws: 27 `fixture_replay`, 3 `static_inspection`, 1 `external_runtime_evidence`. Its 74 cases are 73 `executable` and 1 `unresolved`. All 27 executable laws are cited by cases; 22 carry at least one assertion. `tests/test_rehearsal_state.py` records that for the State specimen Stages 8 and 12 pass and the suite is rendered, with execution pending.

**Compiler size.** 71 test modules, 1,081 `def test_` functions, 31,252 lines under `tests/`. This is the hand-written baseline the campaign must not disturb.

**PR #61.** Merged: `bfdb6bb` is its squash merge (`test(specimen): reconcile content-to-record compiled evidence with the merged compiler (#61)`). Its pre-squash head `3c640bf054540c95c8d4b5bd726fa6adebd9f12e` is not an ancestor of `bfdb6bb` and must not be built on.

## 2.3 Facts that are deliberately absent

PR #61's merged state is established from the pinned main history (EVID-006); `UNK-009` is resolved. Required checks and review status of the campaign's own future PR are not verified here.

## 2.4 Commands used

```bash
git -C compiler rev-parse HEAD
git -C compiler ls-remote origin 'refs/pull/*/head'
grep -rn "birth_gate\|birth_passable" --include=*.py compiler/src
python - <<'PY'   # law/case/assertion counts from STATE_FIXTURE_CASES.yaml
PY
```

The counting script is reproduced in `13_VERIFICATION_PLAN.md` §13.4 so that any reviewer can recompute the baseline without trusting this document.
