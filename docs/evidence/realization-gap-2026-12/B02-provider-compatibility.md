# B02a: one admitted provider compatibility evaluator

Lane B02a of sce-realization-gap-w3. Base: main
`fd4c3981c1ded27c5760e25c6435c23a0ba58484`. It builds the half of B02 that is lawful today: the
single evaluator of `RequiredCapabilities ⊆ ProviderCapabilities`, proven on the canonical
fixture set. B02b, which binds the result into the ProductManifest and Stage 14, is blocked
(BLK-1, below). **Nothing in this lane changes a ProductManifest result or Stage 14.** A product
with a bound provider keeps its current semantics:

- `provider_bindings_admissible` keeps its exact meaning (`product/compiler.py`);
- provider-name admission is unchanged;
- no new manifest check exists.

## Problem

B01 records that the compiler checks provider independence (a self-declared boolean) and provider
name membership, and never evaluates the admitted per-token relation. Since v3.41.0/v3.44.0
(ADR-038, ADR-041) that relation is fully mechanical in the pinned
`technology_capabilities.yaml#binding_rules.provider_compatibility_tiers`:

- token rules D2-EVAL-01..10 in a fixed `rule_order`;
- the `overall` aggregate;
- `empty_required_capabilities`;
- `technology_binding_outcomes`, mapping results onto the resolution algebra.

The facts it reads are the vendor-cited ones in `binding_catalog.yaml#bindings[class=provider]`.

## What was built

`src/l9_semantic_compiler/passes/provider_compatibility.py`, the one evaluator:

- `admitted_semantics(technology_capabilities, admission=...)` reads every input from the
  admitted catalog: the definitions (with `runtime_probe.probe_id`), the aliases, `rule_order`,
  `overall`, `empty_required_capabilities`, `technology_binding_outcomes` and
  `capability_definitions.runtime_receipt.family`. It refuses (`UnresolvedReference`) any of the
  following:
  - a rule it does not implement, or a missing rule;
  - a `rule_order` that does not end in D2-EVAL-07;
  - an aggregate it does not implement;
  - an outcome that maps outside the resolution algebra;
  - an empty-set result that is not a result.
- `evaluate(required, semantics=, binding=, binding_admission=, deployment_profile=,
  server_version=, receipts=)` returns:
  - the binding id;
  - the binding digest (`engine.canonical.digest`, the "canonical binding entry exactly as
    registered"; it reproduces the receipt digest `sha256:02e256c0…` in fixture p06);
  - per token: the canonical token, the result, the rule that decided it, and how many receipts
    D2-EVAL-09 ignored;
  - the aggregate and its `outcome` in the resolution algebra.
- The outcome algebra is the existing one. `UNRESOLVED_RESULTS` is imported from
  `passes/implementation.py`; no second algebra exists.
- It takes no provider-independence input, and it has no product, provider or State literal.

## Fixtures (test inputs, not lock entries)

The 32 files under `tests/fixtures/datastore-capability-compatibility/` are byte copies of
`Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598`
`ops/fixtures/datastore-capability-compatibility/`: 26 negative and 6 positive cases. Each was
written from `git show` output and checked by git blob SHA; all 32 are identical. They are cited
at that revision as test inputs, and nothing in `semantics.lock.yaml` names them.

The fixture convention (`'@ledger'`, `'@ledger:<id>'`, case `admission`, the `'@binding'`
digest placeholder) is resolved in the test harness, not in the evaluator.

## Acceptance

| # | Criterion | Evidence |
|---|---|---|
| 1 | Known-bad n17 refuses the aggregate with six compatible tokens and no independence input | `test_known_bad_n17_refuses_the_aggregate_with_six_compatible_tokens`: six tokens `semantically_compatible` (D2-EVAL-07), `server_authoritative_time_in_query_filters` `incompatible_until_resolved` (D2-EVAL-02), overall `incompatible_until_resolved`, outcome `unresolved`. `test_independence_is_not_an_input_and_never_compatibility_evidence` |
| 2 | Known-good resolves | `test_known_good_p05_resolves`: p05 `semantically_compatible`, outcome `resolved` |
| 3 | Unsupported version, standalone, missing facts, empty set and unadmitted provider fail closed | `test_fails_closed[...]`: n14, n15, n19 (version), n07, n18 (standalone), n03 (missing fact), n13 (empty set), n16 (candidate provider) |
| 4 | Parity (iii) | `test_every_canonical_fixture_holds` runs all 32: the expected overall, every expected token result, the outcome, and that the evaluation shows each `falsifies` rule at work. `test_the_fixture_set_falsifies_every_rule` checks D2-EVAL-01..10 plus `empty_required_capabilities` are all covered. |
| 5 | Vendored set equals the canonical set (iii) | `test_the_vendored_set_is_the_canonical_set`: same 32 paths and same git blobs as the recorded listing at 95015fcb. `test_the_recorded_canonical_set_matches_the_authority_revision` re-reads that listing and the two catalog blobs live from a `.github` checkout holding 95015fcb; it skips, naming `L9_AUTHORITY_ROOT`, when no checkout is present (in CI), and the recorded listing is still enforced. |
| 6 | Read catalogs are byte-identical at the pin and at v3.47.0 (ii) | `test_the_read_catalogs_are_identical_at_the_pin_and_at_v3_47_0`: the lock's `blob_sha` for `technology_capabilities.yaml` (`153ae7e7…`) and `binding_catalog.yaml` (`55ba048e…`) equals their blobs at 95015fcb, and each vendored file hashes to its lock blob. If A04c changes either catalog, this goes red. |
| 7 | Exactly one evaluator, no State-only branch (iv) | `test_there_is_exactly_one_provider_compatibility_evaluator` (no other module under `src/` names the tiers, `D2-EVAL-` or `capability_definitions`); `test_the_evaluator_has_no_product_or_provider_branch` |
| 8 | The existing algebra (iv) | `test_outcomes_use_the_existing_unresolved_algebra` (identity with `implementation.UNRESOLVED_RESULTS`) |
| 9 | Unimplemented admitted semantics are refused, never guessed | `test_unimplemented_admitted_semantics_are_refused` (6 mutations) |
| 10 | Existing substitution tests stay green | `tests/test_port_substitution.py` is unchanged and in the fast selection; `make test-fast` is green |

**Mutation check** (run once in memory, not committed):

- making receipts version-blind fails n21 and n22;
- dropping D2-EVAL-05 fails n07 and n18.

The parity suite therefore catches both.

## B02b: blocked and routed (BLK-1)

The manifest half needs three product-side inputs per provider-realized port: the
`required_capabilities` tokens, the `deployment_profile` and the deployed `server_version`. None
has an admitted source today:

- The pinned `product_topology.schema.yaml` has no field for them. `ports` is
  `port_binding_list`, `providers` holds `allowed`, `prohibited`, `substitution_contract_refs`
  and `provider_independence_required`, and `capabilities.requires` holds semantic capability
  refs, not datastore tokens.
- The canonical flow derives requirements from `l9.port-ir/v1` and produces
  `l9.provider-binding-ir/v1` (`.github` `semantics/ir_catalog.yaml`). The engine has no Port IR
  stage.
- No State specimen declares the tokens. StateStorePort carries only `contract_refs`.

Owners: Quantum-L9/.github for an admitted typed source (a ProductTopology successor, or a Port
IR stage plus a deployment-fact source), and the l9-state product owner for declaring State's
tokens, deployment profile and server version under it. This has been routed to the master CTO
and the .github and l9-state seam. Until it lands, a product with a bound provider keeps its
current manifest semantics, and this lane changes none.

## Scope disjointness with A04c

Both lanes were cut from main `fd4c3981c1ded27c5760e25c6435c23a0ba58484` and run in parallel.

- B02a writes exactly these paths:
  - `src/l9_semantic_compiler/passes/provider_compatibility.py`
  - `tests/test_provider_compatibility.py`
  - `tests/fixtures/datastore-capability-compatibility/negative/n01..n26_*.yaml` (26 files)
  - `tests/fixtures/datastore-capability-compatibility/positive/p01..p06_*.yaml` (6 files)
  - `Repo.mk` (one fast-list entry)
  - `docs/evidence/realization-gap-2026-12/B02-provider-compatibility.md`
- A04c (the pin move to v3.47.0 `95015fcb`), as stated by the CTO: its scope intersects this
  lane only on `Repo.mk`. A04c's own path list is not visible to this lane, so it is not expanded
  here.
- Intersection: `{Repo.mk}`. If A04c merges first, main is merged into this branch and the fast
  line is reconciled.
- Read dependency, not a write overlap: B02a reads `semantics.lock.yaml` and
  `authority/admitted/.github/{technology_capabilities,binding_catalog}.yaml`, which A04c may
  rewrite. Acceptance item 6 turns red if A04c changes either catalog's bytes. A change to their
  `source_revision` alone (`acbd296b` to `95015fcb`) leaves it green, as intended.

## Residual (routed, not done)

Whether a single evaluator here duplicates `.github`'s `scripts/datastore_capability_compatibility.py`
(validation tooling) is with the master. The CTO's proposal is one evaluator here, with parity
proven on the 32 canonical fixtures, and a shared package owned by Quantum-L9/.github as a routed
residual. This lane imports nothing from `.github` and shares only the fixture bytes.
