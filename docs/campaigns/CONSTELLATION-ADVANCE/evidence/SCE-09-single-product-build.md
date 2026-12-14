# SCE-09 P1: one product build per birth-closure attempt

- **Package:** SCE-09 P1 (CONSTELLATION-ADVANCE; plan CA-PLAN-SCE-09, approved by CA-ANS-SCE-11 / master MC-A53). P2 is deferred and recorded in [SCE.md](../SCE.md) § SCE-09.
- **Base:** `origin/main@28ef3846729e7b1e637f45708836ce21e5c70669`.
- **Constraints:** no State coupling, no new Foundation primitive, no change to the authority pin (`compiler.py` `_CANONICAL_AUTHORITY_REVISION` untouched), and no release.
- **Status:** implemented, with tests. Not released.

**Compiler capability gained:** a State birth-closure compiles its product once instead of twice and builds its target-contract index once instead of three times. It is 43% faster (median of 5: 2.937 s → 1.670 s) and its closure is byte-identical to main.

## The change

| File | Function | Change |
|---|---|---|
| [`product/birth_closure.py`](../../../../src/l9_semantic_compiler/product/birth_closure.py) | `compile_birth_closure` | `compile_product` runs once, at the point where `rehearse` used to compile it first. Its result goes to `rehearse(product=…)`, to the node branch (which used to compile it again inside its `try`) and to `_lower_without_node`. A failure propagates exactly as it did from inside `rehearse`. |
| same | `_lower_without_node` | Takes the attempt's `built_product` instead of compiling it again. |
| [`product/rehearsal.py`](../../../../src/l9_semantic_compiler/product/rehearsal.py) | `rehearse` | New optional `product=`. Without it, the rehearsal compiles the product itself, as before (any other caller). |
| same | `_target_contracts` (new, private) | Reuses the index the build carries, handed on as a copy; otherwise builds it, as before. |
| [`product/compiler.py`](../../../../src/l9_semantic_compiler/product/compiler.py) | `ProductBuild`, `compile_product` | `ProductBuild` carries the target-contract index that `compile_product` already computed (`_target_contract_index(r, repo_root)`), plus a flag saying whether it was filled. Both fields are excluded from equality. |

**Why the reused index is the same index:**
- `compile_product` builds it over `r = load_document(repository_path).document` and `repo_root = Path(repository_path).resolve().parent`.
- `rehearse` built it over `yaml.safe_load(repository_path)` and the same `repo_root`.
- The engine loader parses with `yaml.safe_load`, so both see the same document.
- The witnesses below confirm it with byte-identical closures.

## Witnesses

### Against unmodified main

**Method:**
- The State specimen `l9-state-711da68` was prepared by `tests/test_birth_closure.py` `_state`, identically for both trees.
- "main" imports the `src/` of a clean checkout of `28ef3846`; "P1" imports this branch.
- Each run makes one warm-up, then one counted attempt, then 5 timed runs.
- Environment: this container (4 CPUs), Python 3.13.18.

| | main `28ef3846` | P1 (this branch) |
|---|---|---|
| `compile_product` calls per attempt | **2** | **1** |
| `_target_contract_index` builds per attempt | **3** | **1** |
| Wall time, 5 runs (s) | 2.9368, 2.9519, 2.9355, 2.8854, 2.9445 | 1.6607, 1.6563, 1.7281, 1.6696, 1.6847 |
| **Median (s)** | **2.9368** | **1.6696** (−43%) |
| Closure files written | 42 | 42 |
| Closure bytes | | **identical: all 42 files have the same sha256 as main** |

### In the suite ([`tests/test_sce09_single_product_build.py`](../../../../tests/test_sce09_single_product_build.py), 7 tests)

The "recompute path" patches the flow back to main's data flow, with the rehearsal compiling and indexing the product itself. A guard test proves it does: it gives main's counts of 2 and 3.

| Witness | Result |
|---|---|
| `test_one_product_build_and_one_index_per_attempt` | `compile_product` = 1, `_target_contract_index` = 1 |
| `test_the_recompute_path_really_does_the_pre_p1_work` | the guard: 2 and 3, as on main |
| `test_the_single_build_closure_is_byte_identical_to_the_recompute_path` | all files byte-identical |
| `test_refusal_records_and_their_order_are_unchanged` (3 scenarios: driver not declared, source revision missing, node unbuildable) | the refusal lists are equal, in order, on both paths, and each scenario really refuses |
| `test_a_product_compile_failure_still_propagates_unchanged` | a missing declaration input still raises `UnsatisfiedPrecondition` directly, not a closure refusal |

**Local runs:**
- the 7 witnesses pass (24.7 s);
- the existing product-path suites pass, 172 tests: `test_birth_closure`, `test_birth_ready`, `test_harness_data_files`, `test_fixture_ir_v2`, `test_rehearse_product`, `test_rehearse_product_gate`, `test_missing_node_inputs`, `test_generated_suite_traceability`, `test_dependency_realization_seam`, `test_sce02_negative_controls`, `test_sce_a3_continuation_witness`, `test_content_to_record_specimen`;
- the full suite was not run locally (the gate refuses it); CI runs it.

The module is registered in `REPO_TEST_SLOW` with its expense.

## Non-State effect

`content-to-record` `product-build` has no rehearsal and no node branch, so P1 does not change it: 0.381 s, one `compile_product`. That is reported as is. The change applies to any product that goes through `birth-closure`, State or not. The specimen fixtures hold no non-State product with a full birth-closure, because `content-to-record` has no implementation sources yet.

## Limitations

| # | Limitation |
|---|---|
| L1 | Wall times come from one container, median of 5. The call counts and byte-identity are the deterministic witnesses. |
| L2 | The suite's byte-identity witness compares against the recompute path, not against main itself. Main itself is compared above, as measured evidence. |
| L3 | Cross-attempt reuse (P2) is deferred. Its boundaries, witnesses, recorder conditions and revisit trigger are in [SCE.md](../SCE.md) § SCE-09. |
