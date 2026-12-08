# W3 — factory probe, read-only (lane W4-COG, COG-SEMANTIC-REBIRTH-01)

**Result:** both obstacles are **still open** at `Quantum-L9/l9-repo-template@f621f95be567c3dc2f8966006c8472450a717d66`, which is main as of 2026-12-04 21:10 EST. No open factory PR addresses either one. The open PRs are #75 (governance drift) and #54/#55/#56/#57 (dependabot). Nothing was run against the factory, nothing was dispatched, and no file in l9-repo-template was written.

Method: local read of a `--depth 1` clone at `f621f95`, with file:line citations at that revision. The engine side was read at the factory pin `f3883cbb` and at compiler main `61236699`, and exercised once by the W2 `birth-closure` probe (RW-1).

## 1. Factory pin mismatch — **OPEN**

| Fact | Citation |
|---|---|
| Factory admits exactly one engine: `revision` `f3883cbbb4f4e982f96bfac0b3eca08ad7e711a6`, `version` `0.17.0`, `authority_revision` `dcd9d0092740756c19ac681d399bd438409bdc52` | `scripts/birth-runner/semantic-compiler.pin.json:5-13` |
| The pin is loaded and a checkout at exactly that revision is proved, any other is refused | `scripts/birth-runner/product_resolution.py:178` (`load_pin`), `:300` (`prove_engine_checkout`) |
| The authority lock is derived against the pin's `authority_revision`, which must equal the pinned engine's `_CANONICAL_AUTHORITY_REVISION` | `scripts/birth-runner/authority_lock.py:15-20`, `:120-130` |
| Pin movement is a factory operation (`make pins-check` / `pins-update`), never an operator flag | `Repo.mk:202-206` |
| Compiler main is `612366993fb2…` (0.18.0) with `_CANONICAL_AUTHORITY_REVISION = 95015fcb…` (admitted v3.47.0) | W0-PINS.md; engine `src/l9_semantic_compiler/product/compiler.py:134` |

The factory would refuse an engine at `61236699` and would derive the authority lock at `dcd9d009`, not at admitted v3.47.0 `95015fcb`. The W2 lock (`W2/run1/out/semantics.lock.yaml`) was derived at `95015fcb` by engine `61236699`, so the factory PREPARE step cannot reproduce it as pinned. Reconciling this belongs to the factory owner through its own pin path. This lane does not override the pin.

## 2. `NODE_TARGET_BINDING` activation conflict (G08) — **OPEN**

| Step | Citation at `f621f95` |
|---|---|
| Activation is declared whenever the sealed root carries `product-topology.yaml`, regardless of any `NODE` input | `.github/workflows/repo-birth-dispatch.yml:983-991` |
| The declared activation runs `birth_activation.py` with `--semantic-compiler-src` | `.github/workflows/repo-birth-dispatch.yml:1121-1133` |
| Conformance is "a standing stage of every birth"; activation always compiles the birth closure | `scripts/birth-runner/birth_activation.py:457-474` |
| The closure call hardwires the Node target: `"--target-binding", NODE_TARGET_BINDING` | `scripts/birth-runner/product_resolution.py:765-766` |
| `NODE_TARGET_BINDING = "l9.binding/python-gate-node@1"`, commented "Every factory node birth compiles a Python Gate Node" | `scripts/birth-runner/product_resolution.py:142-144` |
| A closure refusal is a birth failure (`ActivationError("conformance: …")`) | `scripts/birth-runner/birth_activation.py:475-476` |
| The Gate-registration step is guarded by `kind == node` with public actions; that guard comes later and does not protect the closure | `.github/workflows/repo-birth-dispatch.yml:1174-1175` |

Engine side:

- Pinned engine `f3883cbb`, `src/l9_semantic_compiler/product/birth_closure.py:266-311`: the required closure always runs `compile_implementation(..., target_binding=…)` then `compile_node(...)`, and raises with `"stage": "node"` when no node artifact results.
- Engine main `61236699` keeps the same coupling, at `birth_closure.py:302-328`.
- With no target binding passed, engine main refuses a `dependency` with `UNRESOLVED_REFERENCE`, "the pinned binding catalog declares no target binding for this product kind". It requires `python` / `gate-sdk` (W2 RW-1, `passes/binding_selection.py:22-23,63-75`).
- The admitted catalog at `95015fcb` has six `class: target` entries. Only `:154` `l9.binding/python-gate-node@1` carries an `applies_to.product_kind` (`node`).
- The engine-side coupling described above (RW-1) is **closed at `4bd4a711`** (DEP-C #107: kind-aware selection, Dependency closure without the Node stage). The factory-side hardwiring (#83) and the missing dependency binding (`.github#305`) are unchanged.

So for Cog (`kind: dependency`, `final_conformance_required: true`), the factory's activation would pass `python-gate-node@1` for a non-Node product. If the engine refuses the kind mismatch, activation fails. If it does not, it lowers a Gate Node. Neither outcome is a lawful dependency birth.

I did not run the factory activation path. The pack's runbook calls for a local reproduction (`make new-repo NO_REMOTE=1` and an activation probe), but that would need a sealed payload. A sealed payload needs a resolved manifest, and W2 shows the manifest is unresolved. The **positive witness** (a dependency traverses PREPARE/seal + activation without Node lowering) is therefore **BLOCKED** upstream of the factory, not refuted. The **negative witnesses** are **NOT_RUN**: Node/Gate-inconsistent input rejected, stale pin refused, existing destination refused (`scripts/birth-runner/new_repo_legacy.py:1026-1035` refuses an existing target by source), unresolved conformance cannot pass.

## Additional observation

`scripts/birth-runner/activation.pin.json` pins `l9_conformance` at `b9d8153797f053712443e96b328cd49babe4f856`, while l9-conformance main is `af00129c…` (W0). l9-conformance#10 (G1) is open, so this pin is relevant to the W5 independent run. The owner is the factory, and it is out of this lane's scope.

## Routing (no fix in this PR)

| Gap | Owner | Minimal correction to request |
|---|---|---|
| Pin mismatch | l9-repo-template | move `semantic-compiler.pin.json` to a released engine whose `_CANONICAL_AUTHORITY_REVISION` is admitted v3.47.0, through `make pins-update` and review |
| Hardwired `NODE_TARGET_BINDING` in activation | l9-repo-template | select the closure target from the product's kind and catalog instead of a constant; regression probes: dependency topology, node topology, topology without conformance |
| No dependency lowering in birth closure | compiler CTO + .github binding owner | RW-1: compiler part **closed at `4bd4a711`** (DEP-C #107). The admitted dependency binding remains open at `.github#305`. |
