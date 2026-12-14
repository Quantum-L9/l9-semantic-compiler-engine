# SCE-02: qualification of the newly admitted realization capabilities

- **Campaign:** CONSTELLATION-ADVANCE
- **Lane:** SCE
- **Package:** SCE-02
- **Compiler main:** `238928504fb2fe3951a0249ed59807801435089a`. It includes #171 (`5f90e2a`), #175 (`396684a`), #167 (`fa047fa`), #186 (`b7f9061`) and the self-host oracle correction #194 (`2389285`).
- **Authority checkout:** `Quantum-L9/.github`, non-shallow, HEAD = origin/main `56e0bb2570e32f45c9df3828348212e1e48f4dcd`.
- **Spec:** the lane spec is `docs/campaigns/CONSTELLATION-ADVANCE/SCE.md`. It is carried by #195. The SCE-02 section will point here once #195 merges.

## Authority bindings and exact schema bytes

Each vendored schema was compared against the upstream blob at its pinned revision with `git show <rev>:<path> | sha256sum`. All of them match. No authority bytes were regenerated or altered.

| Vendored file (`src/l9_semantic_compiler/resources/conformance/`) | Binding | Upstream revision (release) | sha256 | git blob | Upstream |
|---|---|---|---|---|---|
| `fixture_ir.schema.yaml` | conformance-closure@1 (`BINDING.yaml`) | `41df652bdbe6071feed06e8c21fdf1f4230bf38e` (v3.40.0) | `8d9443ba1222171c06464af7279081e19f79be5e0ce2e172e22c08e18dff4a14` | `742fc013fb59279aff31c19c6bb5b071af0f04db` | MATCH |
| `conformance_ir.schema.yaml` | conformance-closure@1 | `41df652b…` (v3.40.0) | `d944cd322867327198671abc6ff302d132929d2f9fde56f21fe49816b207a8d6` | `4d57380e20fdc418467770c56dfb432eea22de58` | MATCH |
| `harness_surface.schema.yaml` | conformance-closure@1 | `41df652b…` (v3.40.0) | `e7182acefd2d28b25bf057b70a3c034c3be5bff22c86bc0ca919d5737a0efe7b` | `b3a468b415c1bb5838b4fac968638d331b25da6f` | MATCH |
| `harness_surface_v2.schema.yaml` | `HARNESS_SURFACE_V2.yaml` | `88f6f96c2c1d7b61d7be3ede05df603f2174110b` (v3.55.0) | `7d9cf953db203507eac51fd4af47baae570ba89727f56a9de37e7e2e3b3b5750` | `fc818239b55e4a354a271eddc30f7c1186ca98e1` | MATCH |
| `fixture_ir_v2.schema.yaml` | conformance-closure@2 (`FIXTURE_IR_V2.yaml`) | `f2e8d0a54562749d16c6aec70a062b09616b8951` (v3.57.0, admitted, #391) | `e513d69947877ac90c1d533f080ec80ecf87ec6ddf901ffd7e4d733ef5e3550f` | `dd42f11e07bb12a8c1d3f8a2e064b90fa61491c9` | MATCH |
| implementation-ir@2 (`semantics/implementation_ir_v2.schema.yaml`, test-carried) | v3.58.0 consumer_owned root (`passes/implementation.py:82`) | `c40374846c35772be570371b50f52d6f4f61417b` (v3.58.0) | `0c0120c7c3c8a0297ac9824072da1354b611cc69aaebb7a0d132f52c79c26584` | `61588fa8d7122ffcd7a188a8bbdbdc07e4dc9862` | MATCH |

Two further checks:

- The v3.57.0 release `HASHES.sha256` at `f2e8d0a5` has sha256 `5040f341eb066e3a5171efc39b506de99428ea77850760ef9fab263e24dc7dd6`. That equals the `release_hashes.sha256` value in `FIXTURE_IR_V2.yaml`.
- Both admission commits, `f2e8d0a5` (v3.57.0) and `c4037484` (v3.58.0), are ancestors of `.github` origin/main.

These are the binding records' own digests on main:

| Record | sha256 |
|---|---|
| `BINDING.yaml` | `269777cef2a884d14ba6e335d0cdc3c45c5e99d02be938d838eb027713c31761` |
| `FIXTURE_IR_V2.yaml` | `232c074b87f9ee915b00b2112f4f0f538b9cb5c2f41b848808de5054078b30c1` |
| `HARNESS_SURFACE_V2.yaml` | `125cbf0c680fd9efab8ab0c5c03749e4e99909627596acb90435e1689486ccfd` |

## Negative controls

Each control names the tests that hold it. All of them pass on main `23892850`, and each asserts the refusal or unresolved outcome itself.

1. **Unadmitted semantics stay refused or unresolved.** Covered on main. Before the admitting schema, a consumer-lifecycle root keeps the typed Unknown (`CONSUMER_LIFECYCLE_ROOT_REASON`). Without the gate, product-authored provenance is inactive, and an unknown gate is `InvalidRequest`.
   - Tests in `tests/test_composition_root_consumer_lifecycle.py`:
     - `test_the_same_product_before_v358_keeps_the_typed_unknown`
     - `test_consumer_lifecycle_binding_is_unresolved_with_a_typed_owned_reason`
     - `test_only_the_v358_schema_admits_consumer_owned`
   - Tests in `tests/test_product_authored_source.py`:
     - `test_pending_without_the_gate_is_inactive_and_an_unknown_gate_is_refused`
     - `test_pending_without_the_gate_a_hand_authored_product_is_still_unprovenanced`
     - `test_admission_is_the_one_switch`
   - Source: `passes/implementation.py` `composition_root_classification`, `ImplementationAuthority.admits_consumer_owned_root`, and `passes/product_authored_source.py` `product_authored_active`.
2. **Modified or untracked source cannot pass as provenanced committed source.** Covered on main. `product_authored_records` provenances a path only when its working bytes equal the committed blob.
   - Tests in `tests/test_product_authored_source.py`:
     - `test_an_untracked_file_still_fails`
     - `test_a_digest_mismatch_still_fails`, which covers modified bytes
     - `test_a_compiler_attested_path_is_never_product_authored`
     - `test_a_directory_that_is_not_a_git_repository_decides_nothing`
     - `test_an_unbound_topology_decides_nothing`
     - `test_a_file_in_two_roles_is_unprovenanced`
     - `test_a_repository_authored_claim_provenances_nothing`
3. **A dependency product gets no fabricated composition root.** Covered on main. Only a mapped binding is `generable`. Validation refuses three cases: a consumer_owned root under a binding that maps a root ("would emit a composition root"), a generable root without a map, and a root that carries a reason off consumer_owned.
   - Tests in `tests/test_composition_root_consumer_lifecycle.py`:
     - `test_the_compilers_own_dependency_root_is_consumer_owned_at_v358`
     - `test_the_lifecycle_rule_under_an_admitting_schema_is_consumer_owned`
     - `test_a_mapped_root_wins_over_the_lifecycle_rule`
     - `test_the_v358_root_rules`, parametrized over the bad roots
4. **Fixture idempotency context survives realization.** Covered on main. The declared key is carried verbatim through v2 lowering into the rendered pytest cases that are handed to the driver.
   - Tests in `tests/test_fixture_ir_v2.py`:
     - `test_v2_lowering_carries_the_key_verbatim_and_validates`
     - `test_the_rendered_suite_hands_the_key_to_the_driver_unchanged`
     - `test_v2_lowering_differs_from_v1_only_in_its_schema_and_the_declared_key`
     - `test_p2_v2_with_and_without_the_key_passes_every_rule`
5. **Unsupported schema or authority combinations fail truthfully.** Partly covered on main, and **added here**.
   - Already on main, in `tests/test_fixture_ir_v2.py`:
     - `test_an_unknown_declared_schema_is_a_typed_refusal`
     - `test_n4_a_v1_document_against_v2_is_a_const_refusal`
     - `test_sets_of_different_effective_schemas_are_refused`
   - No test reached the `fixture_ir_schema_unbound` refusal (`product/rehearsal.py`) or the schema-digest refusals (`product/birth_closure.py` `bound_schemas`, `bound_fixture_ir_v2`, `bound_harness_surface_v2`). `tests/test_sce02_negative_controls.py` adds them:
     - A v2 fixture document whose v2 schema is not bound: `birth-closure` exits non-zero with `UNSATISFIED_PRECONDITION` and exactly `{fixture_ir_schema_unbound}`, and no `fixture-ir.json` is emitted. The v1 schema is never used as a fallback.
     - Each of the five vendored schemas with tampered bytes (on a temporary copy) is `UnsatisfiedPrecondition`, with observed ≠ expected.
     - A positive control: the shipped bytes verify.
   - Mutation check, done by the builder and not committed: replacing the unbound refusal with a v1 fallback makes `test_a_v2_fixture_ir_with_no_v2_schema_bound_is_refused_not_downgraded` fail. Main needed no repair: every refusal already behaves truthfully.

## Disposition

- **Compiler defects:** none found.
- **Authority gaps:** none. Every pin is byte-exact upstream.
- **Test-coverage gaps:** two (control 5), closed by this package.
- **Repairs to `src/`:** none required.
