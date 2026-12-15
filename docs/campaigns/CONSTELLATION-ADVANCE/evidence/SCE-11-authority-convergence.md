# SCE-11 — authority convergence at `.github@56e0bb25` (evidence only)

Brief-SHA256: b5bb24ed8abd4bcd1bf0edf82e098b21a30e4a155f31ea563c5016b03f122b64

That is the sha256 of the CONSTELLATION-ADVANCE L8-SCE builder brief (master ASSIGN MC-A241), taken
from its heading line through its `## PUBLISH` paragraph, LF line endings, one trailing newline.

## Spec (lane L8b)

- Run `tools/authority_convergence.py --revision 56e0bb25`, the current `Quantum-L9/.github` main.
- Record the per-key delta against the pinned `88f6f96c` here and in `SCE.md`.
- Do not move the `.github@88f6f96c` pin. Evidence only.
- Not part of this lane: tags, releases, `.github` writes, and new credentials.

## Run

| | |
|---|---|
| Command | `python tools/authority_convergence.py --authority-root ~/.l9/authority/.github --revision 56e0bb2570e32f45c9df3828348212e1e48f4dcd` |
| Compiler source | `l9-semantic-compiler-engine` main `052e650b` |
| Authority checkout | non-shallow, HEAD = `origin/main` = `56e0bb2570e32f45c9df3828348212e1e48f4dcd` (2026-12-12, `.github` #407) |
| Current pin | `_CANONICAL_AUTHORITY_REVISION` = `88f6f96c2c1d7b61d7be3ede05df603f2174110b` (2026-12-10, Foundation v3.55.0 admission, `.github` #349) |
| Exit status | `0` |
| Report | `convergent: true`, `refused: []`, `admission: not_evaluated_here` |

`--authority-root` is a required argument of the tool. The brief's command omits it, and this run
supplies it.

## Per-key delta, `88f6f96c` → `56e0bb25`

| Key | Status | Current blob | Target blob | Target semantic digest |
|---|---|---|---|---|
| `authority_model.yaml` | unchanged | `b0337e89` | — | — |
| `binding_catalog.yaml` | **changed** | `454e3187` | `c1869bd33f94f11092df9aa6373c69a05868ae50` | `sha256:c127b98b525011837a2355c9f7bb27357c0fb5988f8571e2f34886890c3e2f0e` |
| `dependency_archetypes.yaml` | unchanged | `88fb55a5` | — | — |
| `implementation_ir.schema.yaml` | unchanged | `79f41ae3` | — | — |
| `node_archetypes.yaml` | unchanged | `c1d0b422` | — | — |
| `product_kinds.yaml` | unchanged | `7f68d961` | — | — |
| `product_topology.schema.yaml` | unchanged | `29021246` | — | — |
| `repository_registry.yaml` | unchanged | `5f00e521` | — | — |
| `technology_capabilities.yaml` | **changed** | `153ae7e7` | `00b60a1c9978f4d907f5b20d225f2a767d8cded0` | `sha256:aed7e8a3fd8ebef33edf488571b6b132454c3636248c6f1cb3bb8cc5e8b428c0` |

Both changed keys keep their `artifact_id` (`l9.binding-catalog/global@1`,
`l9.technology-capabilities/global@1`) and are valid canonical documents at the target.

### What changed in the source

Both changes come from one `.github` commit, `5a86419` (2026-12-12): "disambiguate gate-sdk
technology id as gate-sdk-transport (F-M161, option C)". Each file has a one-line diff:

- `semantics/technology_capabilities.yaml:86`: `- id: gate-sdk` → `- id: gate-sdk-transport`
- `semantics/binding_catalog.yaml:160`: `transport_technology: gate-sdk` → `transport_technology: gate-sdk-transport`

### Replay coordinates a future pin move would need

These come from the tool and are recorded here, not applied:

- `_HISTORICAL_REPLAY_CATALOG_PINS["88f6f96c2c1d7b61d7be3ede05df603f2174110b"]`:
  - `binding_catalog.yaml`: `("l9.binding-catalog/global@1", "454e3187b6ce46bd5669452b3f3bf844e97bf8fc", "sha256:b33c06d191ab41f752886dba5f48b8e8191be33fb4aaa90f252ff275c2ceb9da")`
  - `technology_capabilities.yaml`: `("l9.technology-capabilities/global@1", "153ae7e7af5a89965990e061e5d94180b6d3a9b6", "sha256:849867e49f8b219aa47d9421bec18fc92e25162f2099d06756ec8e30352dbb20")`
- Replay bytes `authority/admitted/.github/<file>` → `authority/replay/88f6f96c/<file>`, for both files.

## Finding: a pin move to `56e0bb25` is not catalog-only

The renamed technology id is consumed by compiler code and tests that still name `gate-sdk`:

- `src/l9_semantic_compiler/passes/python_node.py:51`: `TRANSPORT_TECHNOLOGY = "gate-sdk"`
- `tests/test_implementation.py:537`, `tests/test_dependency_realization_seam.py:208`,
  `tests/test_scu_a4_obligation_binding_satisfaction.py:321`

A move would therefore need these changes in the same change as the pin:

- rename those uses to `gate-sdk-transport`;
- add the replay override;
- move the replay bytes.

`repository_registry.yaml:418` `id: gate-sdk` is a repository id, not the technology id. Its blob
is unchanged at the target and needs no change. This is inferred from the unchanged status above,
not from a compile run at the target.

## Not established here

- Whether `56e0bb25` is an admitted Foundation release. The tool reports
  `admission: not_evaluated_here`, and the packet runtime decides admission (CA11).
- Whether the compiler compiles at `56e0bb25`. NOT RUN: no compile was run at the target, because
  that would need the pin moved.

## Pin

`src/l9_semantic_compiler/product/compiler.py` `_CANONICAL_AUTHORITY_REVISION` is unchanged at
`88f6f96c`. This PR changes documentation only.

## SCE-12 — capability-delta assessment: admitted semantics vs. compiler support

Lane L8b, widened by CTO DIRECTIVE MC-A245 (Founder steering). The stale-pin rule is CTO DIRECTIVE
MC-A252. Brief-SHA256 of the L8 brief: `b5bb24ed8abd4bcd1bf0edf82e098b21a30e4a155f31ea563c5016b03f122b64`
(above).

This is evidence only:
- No code, contract, interface or pin changes.
- `.github@88f6f96c` stays.
- `.github` #416, Conformance #26 and State #55 stay deferred.

**Labels.** Every finding is labelled **F** (fact, with a `file:line`, git object or run) or **I**
(inference). UNKNOWN marks evidence that was not found.

### Coordinates

| | |
|---|---|
| Compiler | `l9-semantic-compiler-engine` main `052e650b`. Its `src/` and `tests/` are identical to v0.22.1 (`2b50c319`): `git diff --stat 2b50c31 052e650` shows only `.github/workflows/governance.yml` (F) |
| Authority pin | `product/compiler.py:162` `_CANONICAL_AUTHORITY_REVISION = 88f6f96c` (F) |
| `.github` main | `56e0bb25` (F, authority checkout HEAD = origin/main) |
| l9-state (read-only) | main `54d9eead` (F) |
| Core (read-only) | `l9-ci-core` main `8d47161` (F) |

**Method.** Three read-only helper subagents gathered file evidence:
- admitted semantics vs. support;
- Compiler→State consumption;
- missing functionality.

I re-read every load-bearing citation below myself, and I dropped one helper claim that did not
hold: that the compiler never reads archetype `guarantees`. In fact `product/compiler.py:1368,1417`
reads `guarantees`, so per-field archetype coverage is UNKNOWN here. The helpers wrote nothing and
decided nothing.

### 1. Admitted semantic capabilities vs. implemented compiler support (at the pin `88f6f96c`)

**General shape.** Most catalog entries are consumed generically: the compiler reads whatever ids
the pinned catalog lists.
- Technology checks: `passes/implementation.py:638-649,1175-1182`. An unknown id gives
  `TARGET_CAPABILITY_INSUFFICIENT` (F).
- Binding selection: by `applies_to.product_kind`, in `passes/binding_selection.py:33-95` (F).
- Archetypes: through the kind's `archetype_catalog` and its `extends` closure, in
  `product/compiler.py:418-471` (F).

| Admitted capability (pinned catalog) | Compiler support | Label |
|---|---|---|
| product kind `node` + `l9.binding/python-gate-node@1` | Full path through Stage 15 lowering (`product/compiler.py:3616-3639` → `lower_python_node`) and node build | F |
| product kind `dependency` + `l9.binding/python-dependency-package@1` (`authority/admitted/.github/binding_catalog.yaml:188-268`, `semantic_profile: dependency_package`) | **Partial.** The binding is selected and the ImplementationIR is built (`passes/implementation.py:69-91`). Stage 15 has only the Python Gate Node lowering, which refuses any binding whose `(technology, transport_technology)` is not `("python", "gate-sdk")` with `LoweringUnavailable` (`passes/python_node.py:410-417`). So a dependency product cannot be lowered or rendered. At the pin this is also blocked by the ADR-046 composition-root gap (§5). | F (refusal, gap) / I (no other lowering exists, from grep) |
| product kind `sdk` | Refused, because it is in `unresolved_kinds` (`product/compiler.py:392-415`) | F |
| product-kind exception `memory-hosted-service@1` | Implemented (`product/compiler.py:630-790`) | F |
| `l9.binding/pytest/v2`, `json-schema-2020-12@1`, `repository-operations-{pyproject,makefile}@1` | Implemented (`passes/pytest_suite.py:61`, `passes/repository_operations.py:30-31`) | F |
| `l9.binding/pytest/v1` | Not referenced; v2 supersedes it | F |
| `provider/mongodb@1` | Satisfied generically as a provider class (`passes/obligation_binding_satisfaction.py:27,164-185`) | F |
| technologies `postgresql`, `jinja`, `graphiti-mcp`, `zep` | Reached only through the generic registry check; no lowering names them | F (grep) |
| `implementation_ir` v1 | The admitted output | F |
| `implementation_ir` v2 | Emitted only behind `l9.semantic-compiler.gate/implementation-ir-v2-pending-foundation-admission@1` (`passes/implementation.py:48-59`) | F |
| `l9.compiler/generic@1`, `l9.receipt/compilation@1`, `l9.projection/semantic-compiler-core@1`, `l9.schema/workflow-spec@1` | Implemented (`engine/registry.py:636`, `engine/receipts.py:26,76`, `passes/validate.py:272`) | F |
| `l9.contract/semantic-compiler-resumable-stage@1`, `l9.receipt/compiler-stage@1` | Implemented (`engine/stages.py:23-24`). These ids are **absent from org `semantics/`** at both `88f6f96c` and `56e0bb25`. Their authority is the compiler's own `assumed_admitted_bundle` (`authority/admitted/semantic-compiler-foundation/`). | F |

**Binding ids the compiler cites that the org never admitted** (F: absent from `.github` `semantics/`
at `56e0bb25`):
- `l9.binding/python-gate-node-image@1` (`passes/node_deploy.py:47`, labelled `candidate_not_admitted`)
- `l9.binding/node-birth-package@1` (`passes/node_docs.py:59`)
- `l9.binding/repository-agent-claude@1` (`passes/node_birth.py:823`)
- `l9.binding/conformance-closure@1`, `@2` (`passes/birth_closure.py:94`, `resources/conformance/FIXTURE_IR_V2.yaml`)

These are recorded as compiler-local or candidate authority, not as gaps in admitted support.

**Stale admission text** (I): `passes/binding_selection.py:30`
`PENDING_ADMISSION = {"dependency": "Quantum-L9/.github#305"}`. It is used at `:70` only when no
binding applies. The pinned catalog does carry the dependency binding (`binding_catalog.yaml:188`),
so the message is unreachable at the pin.

### 2. Material authority-convergence gaps (`authority_convergence.py --revision 56e0bb25`)

These are from SCE-11 above (F, exit 0, convergent):
- 7 keys are unchanged.
- `binding_catalog.yaml` and `technology_capabilities.yaml` are changed-valid. One commit,
  `.github` `5a86419`, renames `gate-sdk` to `gate-sdk-transport`.

Gaps a move would have to close in one change (F unless marked):
1. `passes/python_node.py:51` `TRANSPORT_TECHNOLOGY = "gate-sdk"` and its guard at `:410-417`.
   Without a rename, every Python Gate Node lowering would fail at `56e0bb25`. That is State's
   whole product path (I).
2. Three tests name `gate-sdk`:
   - `tests/test_implementation.py:537`
   - `tests/test_dependency_realization_seam.py:208`
   - `tests/test_scu_a4_obligation_binding_satisfaction.py:321`
3. Replay override `_HISTORICAL_REPLAY_CATALOG_PINS["88f6f96c…"]`, and replay bytes under
   `authority/replay/88f6f96c/`.
4. Outside the nine pinned catalogs, `semantics/` changes in 18 files over `88f6f96c..56e0bb25`.
   Among them:
   - `implementation_ir_v2.schema.yaml` admits `consumer_owned` (v3.58.0).
   - `fixture_ir_v2.schema.yaml` (v3.57.0).
   - `generic_compiler_manifest.yaml` adds 8 required schemas.
   - New projection, composition and domain-consumer profiles.

   The compiler pins the manifest by blob in `semantics.lock.yaml`, so a move also changes the lock
   (I). Whether each new profile projects cleanly is UNKNOWN (NOT RUN).

**Stale-pin rule (MC-A252), applied to this pin:**

| Step | Finding |
|---|---|
| (1) Governed by Core's binding-convergence engine? | **No.** The compiler has no `.l9/bindings.yaml`; its `.l9/` holds `agent-tasks`, `coding-agent-mode`, `memory`, `pr`, `release.json` and `repo-workflow.json` (F). |
| (3) Can enrollment be fixed through the owner? | **Blocked before enrollment would help.** Core resolves a binding to exactly the producer's release tag `v<version>` (`l9-ci-core/docs/CONVERGENCE.md`, resolve step) (F). `Quantum-L9/.github` publishes only the tags `v1` and `v3.1.0` (F, `git ls-remote --tags`). No tag names Foundation v3.55.0 (`88f6f96c`) or `56e0bb25`. Separately, the pin is a Python constant plus per-catalog `(artifact_id, blob, digest)` tuples and vendored bytes (`product/compiler.py:162-222`), and Core's `contract` class moves named fields of a JSON `file` (F, `CONVERGENCE.md` Classes table). So no binding class fits the pin as it is stored (I). |
| (5) Exact blocker | `.github` publishes no release tag for an admitted Foundation revision, and the pin's storage does not match any binding class. The tag is a Foundation decision and the binding class is Core's. **The pin stays at `88f6f96c`.** A manual edit needs a CTO ANSWER, which has not been given. |

The admission of `56e0bb25` is UNKNOWN (CA11 decides it).

### 3. What downstream projection and compilation actually require

**Projection** (F):
- `engine/registry.py:595-613` `CanonicalAuthority` accepts any full 40-hex revision. So projection
  is not tied to the product pin.
- Cursor-Governance bundles are locked at several authority revisions. The current one is
  `acbd296b`, at producer 0.20.0 (`5226b027`).
- Nothing projection-specific is missing for the current bundles (I).
- Projection fails closed on unknown pipelines, selectors, criteria and merge strategies
  (`passes/projection.py:515,534,579,636,741,760,1156,1919-1929`). These are correct refusals until
  the authority declares new semantics.

**Downstream compiler pins** (F, from `SCE.md` and the consumers):

| Consumer | Pins | Needs from the compiler |
|---|---|---|
| l9-state | v0.22.1 wheel `6ad99fc2…7bed`, authority `88f6f96c` (`l9-state/.github/workflows/state-conformance.yml:36-40`, `semantics.lock.yaml:2`) | Nothing for current operation (see §4). The SCE-04 table entry "0.20.0" is stale (F). |
| Cursor-Governance | 0.20.0 bundles | Bundle regeneration, owned by the consumer |
| l9-repo-template | 0.18.0, authority `95015fcb` | A consumer re-pin |
| Website-Bot | 0.19.0 | A consumer re-pin plus qualification |

SCE-04 records that none of these requires a compiler change (F, `SCE-04-release-readiness.md:57`).
v0.22.1 is not yet published (F, `docs/release/v0.22.1/RELEASE-NOTES.md:1`), and publication (CA9)
is reserved.

### 4. Compiler→State consumption (l9-state read-only at `54d9eead`)

**How State calls the compiler** (F):
- **CI** (`state-conformance.yml:60-87`): downloads the pinned v0.22.1 wheel, checks its digest,
  runs `birth-closure` at `.github@88f6f96c`, then runs the generated pytest/v2 suite in memory and
  on MongoDB.
- **Validator** (`scripts/validate_semantic_node_build.py:709-830`): runs `product-lock` →
  `product-build` → `compile` from compiler source.
- **Tests:** `tests/test_architecture.py:594-640` requires `--authority-revision` to equal the
  lock's `baseline_revision`.

**Status** (F): the latest recorded run is `STATE-S3.md:57`, at compiler `2b50c319` and authority
`88f6f96c`. Validator PASS, `birth-closure` exit 0, suite 78/78 on both backends. State is
operational on the current compiler.

**State #55 and REVISION_MISMATCH:**
- The recorded refusal was a lock at `575ed15e` against the `88f6f96c` pin. It is in
  `l9-state/docs/campaigns/state-first/OPQ/STATE-0.1.0-QUALIFICATION.md:306` (F).
- State's lock is now `88f6f96c` (F).
- The rebuild of #55 (STATE-07) locks at `88f6f96c`, and its blocker is the admission of `.github`
  #416, not the compiler (F, `l9-state/docs/campaigns/CONSTELLATION-ADVANCE/evidence/STATE-DEPS-416.md:36-60`).
- `SCE.md:199` and `SCE-A4-handoff.md:65,82` describe #55 as a compiler REVISION_MISMATCH. That
  framing is out of date (I).

**What State lacks from the compiler:**

| Gap | Evidence | Owner / class |
|---|---|---|
| Authority past `88f6f96c` (v3.57 product-authored provenance, v3.58 `consumer_owned`) | F: `SCE-03-state-witness.md` A-2 | Waits on the convergence in §2 and CA11. Necessary, but blocked. |
| Deployment profile: the compiler-emitted profile cannot express ingress none, an external MongoDB or a backup | F: `l9-state/.l9/deployment.yaml:10-17` (State hand-writes its own) | Compiler `passes/node_deploy.py`, on the unadmitted binding `python-gate-node-image@1`. Optional, because State is unblocked by owning its profile. Any fix is an interface change. |
| Path-only `src/` attestation: an uncommitted `src/` edit stays provenanced | F: `l9-state/docs/campaigns/CONSTELLATION-ADVANCE/STATE-INTB.md:48-52` (compiler ruling U-07) | Compiler. Changing it changes the attestation contract. |
| Closure is `candidate_not_admitted` (`conformance-closure@1` schemas at v3.40.0) | F: SCE-03 A-1 | Foundation |
| State's own S-1 drift (`AGENTS.md` says `make-v1`, the spec says `make-v2`) | F: `l9-state/AGENTS.md:75-77`, `repository-spec.yaml:246` | State, by regenerating `repo-contracts` |

### 5. Missing compilation functionality that blocks operational use

- **Nothing blocks the current operational path** (State node products at `88f6f96c`) (F, §4).
- **Dependency-kind realization is blocked at the pin by an admitted, unresolved semantic gap, not
  only by a missing lowering.** Corrected after the CTO approved the lowering, when I read the
  binding's rules.
  - (F) `.github` `docs/adr/ADR-046-…` at `88f6f96c`, under "Known semantic gap admitted
    unresolved", records that both Implementation IR schemas require `composition.root` with
    disposition `generable`, `bound` or `unresolved`. So every dependency IR carries an unresolved
    composition root, and "#305 cannot close on v3.55.0 alone".
  - (F) The binding's own rules forbid lowering through it:
    `unresolved_contract_port_adapter_or_implementation_ref_fails_closed` and
    `emits_no_composition_root_…` (`authority/admitted/.github/binding_catalog.yaml:188-268`).
  - (F) The fix, an IR v2 composition-root disposition `consumer_owned`, lands after the pin, in
    `.github` `f6cb86e` (#305 option A). `implementation_ir_v2.schema.yaml` at `88f6f96c` has no
    `consumer_owned`; at `56e0bb25` it does.
  - (F) The current dependency refusal shape is a frozen interface for the l9-repo-template peer
    (`tests/test_dependency_realization_seam.py:480-520`, CTO DIRECTIVE DEP-C).
  - (I) Realizing the dependency kind therefore needs the authority past the pin, or a CTO ANSWER
    on the frozen refusal shape. It is not a bounded compiler correction at `88f6f96c`. Whether any
    current consumer declares a `dependency` product is UNKNOWN.
- **`node-build` never reports `realized`.** `cli.py:930-937` says a final l9-conformance receipt is
  not modelled (F; operator decision R5). This is by decision.
- **`admitted_*` law sources are refused as unavailable.** `passes/fixture_lowering.py:28-33` (F).
  None of State's product files declares an `admitted_*` law source; the `admitted_` matches in
  `l9-state/workflow-spec.yaml` are field values, not law sources (I, grep). So it does not block
  State.
- **The Python ecosystem is never resolved** for the distribution plan.
  `passes/distribution_plan.py:25-37` (F). Foundation owns it (`.github#316`, E-135). The node path
  is unaffected.
- **Provider compatibility is not wired into an executed path.**
  `passes/provider_compatibility.py:13-15` (F, BLK-1). Foundation owns the schema.
- **No WorkflowSpec evaluator, no product-path checkpoint store (SCE-09 P2), no `--resume-profile`**
  (F, `SCE-A3-continuation-witness.md:61,66,68`; `SCE.md:225-271`). These are deferred by decision
  and are not correctness blockers.

### 6. Admitted semantics that can be realized now without reopening deferred admissions

| Candidate | Necessary or optional | Changes a contract, interface or pin? | Eligible without a CTO ANSWER? |
|---|---|---|---|
| A. Python dependency-package lowering for `l9.binding/python-dependency-package@1` | Necessary for the `dependency` product kind | Yes: new Stage 15 output, and the frozen DEP-C refusal shape changes | **Not realizable at the pin.** The binding is admitted at `88f6f96c`, but its composition-root disposition `consumer_owned` is not (ADR-046 known gap; `.github` `f6cb86e` is post-pin). It moves to "not realizable now" below. |
| B. `admitted_*` law-source verification in `fixture_lowering`, against the admitted ledger in the closure | Necessary only if a product declares one; UNKNOWN that any does | It turns a fail-closed refusal into acceptance, which is behaviour on an existing surface | No — CTO-QUESTION, low priority |
| C. Remove the stale `PENDING_ADMISSION` `#305` refusal text (`binding_selection.py:30,70`) | Optional cleanup; unreachable at the pin (I) | No | Yes, but it is optional modernization, so it is not done unasked |
| D. Correct the stale xfail reason in `tests/test_scu_p0_auditor_admission_witness.py:250-258`, which says the closure "has not landed" though `reference_closure` is admitted at `88f6f96c` (`docs/evidence/state-first/SCE-REPIN.md:143`) | Optional; the remaining gap is profile-side and Foundation-owned | No, the marker itself stays | Optional, so it is not done unasked |
| E. The `gate-sdk-transport` rename and the pin move | Necessary for convergence | Yes (pin and technology id) | **No.** It is held by MC-A252 and CA11, and the pin stays |

**Not realizable now:**
- Anything needing `.github` #416 (profile bindings, re-grade).
- Conformance #26: no reference was found in this repository (UNKNOWN).
- State #55.
- v3.57 and v3.58 semantics, which are past the pin.
- Dependency-kind realization (candidate A): it needs `consumer_owned` (`.github` `f6cb86e`, past
  the pin).
- The final conformance receipt (R5).
- The Python ecosystem (Foundation).
- Provider-compatibility wiring (BLK-1).

### Compatibility vs. modernization, summary

| Class | Items |
|---|---|
| **Necessary compatibility** | E, convergence to a newer authority (blocked: no producer tag or binding class; CA11). A, dependency realization, which depends on E because `consumer_owned` is past the pin. |
| **Conditional** | B, `admitted_*` law sources (only if a product declares one). |
| **Optional modernization** | C and D (text corrections), SCE-09 P2 checkpoint store, `--resume-profile`, deploy-profile expressiveness, digest attestation for `src/`, WorkflowSpec evaluator, `realized` status. |

No correction was made in this PR.
