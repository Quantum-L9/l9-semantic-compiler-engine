# B03a: runtime qualification carried as separate evidence

Lane B03a of sce-realization-gap-w3. Base: main
`95ff14e39c7210009af9a93168aae0fcee667498` (B02a, #87, merged).

This lane extends the single provider compatibility evaluator
(`src/l9_semantic_compiler/passes/provider_compatibility.py`) so that its runtime qualification is
reported as **separate evidence**. **No result changes.** Every token result, rule, aggregate and
outcome is what B02a computed. All 32 canonical fixtures and every existing test stay green, and
the test module is append-only against main. The evaluator is not wired into any ProductManifest
or Stage 14, so the new fields are explanation only.

## What was added

`evaluate(...)` returns a new top-level `runtime_evidence` block with one entry per required
token. It is kept apart from `tokens[...]` so the result dicts stay exactly as they were.

| `status` | Meaning | Carries |
|---|---|---|
| `qualified` | The token is `runtime_qualified` (D2-EVAL-08) | `receipt`: the newest qualifying receipt's family, every admitted bound coordinate (`provider_binding_id`, `provider_binding_digest_sha256`, `token`, `probe_id`, `deployment_profile`, `provider_server_version`, `verdict`, `executed_at`, `executor_identity`) and the parsed `executed_at_instant`. Also `rejected` and `currentness_basis` |
| `gap` | D2-EVAL-08 ran and the token is not runtime-qualified | `gap`: `no_receipt`, `all_receipts_rejected` or `newest_qualifying_verdict_negative` (with the deciding negative `receipt`), plus `rejected` and `currentness_basis` |
| `not_reached` | A rule before D2-EVAL-08 decided the token (for example D2-EVAL-02 for n17's query-filter time), so no receipt was considered | `decided_by` |

`rejected` lists every receipt for the token that D2-EVAL-09 ignored, with its `executed_at` and
the first coordinate it failed:

- `family`
- `missing:<coordinate>`
- `deployment_unknown`, `deployment_not_declared`
- `executor_identity`, `executed_at`
- `non_live_subject`
- `server_version`, `server_version_outside_range`
- `provider_binding_id`, `provider_binding_digest_sha256`
- `token`, `probe_id`, `deployment_profile`

The checks run in the same order as B02a's, and `qualifies()` is now
`rejection(...) is None`, so the qualification decision itself is unchanged.

## Acceptance

| Accept item | Evidence |
|---|---|
| "semantically compatible" and "runtime qualified" are distinguishable | `test_runtime_evidence_is_separate_and_agrees_with_the_result` (all 32 fixtures): `status == "qualified"` exactly when the result is `runtime_qualified`; `rejected` agrees with `receipts_ignored` |
| Fake, wrong-version, wrong-digest, wrong-deployment, absent receipts rejected | `test_the_proof_gap_names_why_a_token_is_not_runtime_qualified`: n10 `non_live_subject`, n21 `server_version`, n22 `missing:provider_server_version`, n09 `provider_binding_digest_sha256`, n11 `deployment_profile`, p01 `no_receipt`; also n23 `family`, n24 `missing:executor_identity`, n25 `executed_at` |
| Stale receipts rejected | Only the binding-identity form is admitted and checked: a receipt bound to another binding digest (n09). `currentness_basis` is `[provider_binding_id, provider_binding_digest_sha256]`, see `test_currentness_is_binding_identity_only_and_no_expiry_is_invented`. The family's subject and fixture-closure staleness is not checkable (BLK-4, below), and no time-based expiry is admitted or invented |
| A later qualifying failure supersedes an older pass | n12 and n26 give `gap: newest_qualifying_verdict_negative`, binding the negative receipt; `test_a_newer_qualifying_failure_does_supersede_an_older_pass` |
| A newer non-qualifying receipt is distinguished from a newer qualifying negative verdict | `test_a_newer_nonqualifying_receipt_does_not_supersede_an_older_pass` (new; no canonical fixture covered it): a newer in-memory fail after an older live pass stays `runtime_qualified`, the evidence binds the older pass and lists the newer one as `rejected: non_live_subject`. Its mirror, `test_a_newer_qualifying_failure_does_supersede_an_older_pass`, differs only in `subject_kind` and gives `newest_qualifying_verdict_negative` |
| The exact external proof gap is retained | Per token, `gap` plus `rejected` reasons; `not_reached` names the deciding rule (`test_a_token_decided_before_d2_eval_08_considers_no_receipt`); the routed external gaps are listed below |
| Exact family, token, probe, binding digest, deployment, server version, time and executor are bound | `test_the_qualifying_receipt_is_bound_by_every_coordinate` (p06): every bound field equals the receipt's, and the digest equals the evaluated binding's |
| Phase B is not a pre-build requirement | `test_no_receipt_never_blocks_the_build`: p05 with zero receipts resolves, and every token's gap is `no_receipt` |
| No result changes | The B02a parity suite (`test_every_canonical_fixture_holds`, 32 fixtures) and every existing test are unchanged and green; the test module is append-only against main |

**Checks run:**

- At `8472fbb`: `tests/test_provider_compatibility.py` 113 passed; `make test-fast` 1440 passed,
  2 skipped; ruff check, ruff format --check and mypy clean.
- `fcc5ddb` added `test_a_repeated_required_token_is_reported_once`. At `fcc5ddb` and at the merge
  head `30fb216`, `python -m pytest tests/test_provider_compatibility.py`: 114 passed (re-run by
  the W4-REC lane, `docs/evidence/realization-fidelity-w4/REC/RECONCILIATION.md`). `make test-fast`
  was not re-run at those heads; CI is the record for the full suite.

## B03b: blocked

B03b means consuming owner-verified receipts, checking their currentness, and carrying runtime
evidence into the ProductManifest and later stages. It is blocked:

| Id | What | Owner |
|---|---|---|
| BLK-1 | No admitted product-side source for required tokens, deployment profile and deployed server version, so runtime evidence has no ProductManifest field to carry it (from B02) | Quantum-L9/.github (schema); the l9-state product owner (declaration) |
| BLK-3 | No admitted source or channel of owner-verified `l9.receipt/conformance@1` instances into the compiler. The family is registered at `Quantum-L9/.github@95015fcb` `semantics/receipt_catalog.yaml` (`receipts.conformance`, `semantic_owner: l9-conformance`), but no instance schema or receipt store feeds the compiler. The only receipts it evaluates are the ones handed to `evaluate(...)` | l9-conformance (family semantic owner) with Quantum-L9/.github |
| BLK-4 | The D2 consumption shape (`technology_capabilities.yaml#capability_definitions.runtime_receipt.additional_bound_coordinates`) is not the receipt kernel plus family required semantics. Missing are `receipt_digest`, `verification_basis`, `producer_identity`, `exact_subject_ref`, `claim`, `implementation_or_repository_revision`, `semantic_source_digests`, `resolved_profile_refs_and_digests` and `fixture_or_case_closure_digest`. So the family's currentness rule (`changed_subject_or_fixture_closure_requires_currentness_re_evaluation`; `stale_receipt_as_current_evidence` forbidden) cannot be evaluated, and this lane cannot claim a receipt is "owner-verified" | Quantum-L9/.github (`technology_capabilities.yaml`, `receipt_catalog.yaml`) with l9-conformance |
| GAP-Q | State's `server_authoritative_time_in_query_filters` is `status: unknown` in `l9.binding/provider/mongodb@1`; n17 stays `incompatible_until_resolved` (`not_reached`, decided by D2-EVAL-02). Routed, not weakened | Quantum-L9/.github (binding_catalog vendor citation), via the provider/semantic owner |
| GAP-V | State's actual deployed MongoDB server version is unknown; unknown or outside `[9.0, 9.1)` is `incompatible_until_resolved` (D2-EVAL-10) | the l9-state product and deployment owner |

## Scope disjointness with A04c (#88)

- Both lanes were cut from main: B03a from `95ff14e39c7210009af9a93168aae0fcee667498`.
- B03a writes exactly three files:
  - `src/l9_semantic_compiler/passes/provider_compatibility.py`
  - `tests/test_provider_compatibility.py`
  - `docs/evidence/realization-gap-2026-12/B03-runtime-qualification.md`
- A04c (#88, head `78b91b3f84` when checked) changes these 16 files:
  - `Repo.mk`
  - `docs/evidence/realization-gap-2026-12/A04c-pin-move.md`
  - `semantics.lock.yaml`
  - `src/l9_semantic_compiler/engine/registry.py`
  - `src/l9_semantic_compiler/product/compiler.py`
  - `tests/specimens/content-to-record/{PROVENANCE.md, compiled/product-manifest.yaml, compiled/semantics.lock.yaml}`
  - `tests/test_acceptance_l9_state.py`, `tests/test_authority_pin_move.py`, `tests/test_authority_pin_move_v3_47.py`
  - `tests/test_content_to_record_specimen.py`, `tests/test_implementation.py`, `tests/test_product.py`
  - `tests/test_rehearse_product.py`, `tests/test_seeds.py`
- Intersection: **empty**.
- Read dependency only: `tests/test_provider_compatibility.py` (B02a's
  `test_the_read_catalogs_are_identical_at_the_pin_and_at_v3_47_0`) reads `semantics.lock.yaml`,
  which A04c rewrites. It stays green as long as the two catalogs' blobs are unchanged, and A04c's
  pin move to v3.47.0 changes no pinned catalog.
