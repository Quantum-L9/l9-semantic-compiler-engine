# W2-0 — Cog W2 dependency-closure census

**Result.** None of the five W2 dependencies is admitted.
- **RepositorySpec** is an open candidate (`.github` #320).
- **WorkflowSpec and the workflow calculus** are absent from `.github`. They exist only in the
  compiler's assumed-admitted bundle.
- **The dependency target binding** (`.github` #316) is an open candidate. It is in remediation
  under SF-PR-AUDIT, and its re-audit verdict is UNKNOWN.
- **The factory fixes for `l9-repo-template` #82 and #83** have merged. Both issues are still open,
  and the factory pins an engine that cannot yet resolve a dependency binding.
- **`l9-conformance` #13** could not be read.
- **No existing witness** both selects #316's binding and builds without Cog. The nearest one, the
  compiler's own Dependency topology, builds but is refused by #316's selection. That is an open
  CTO-QUESTION.

Read-only census. No admission is claimed. A merged candidate is not admitted semantics.

Spec: [`W2-0-dependency-closure.spec.md`](W2-0-dependency-closure.spec.md).

## Coordinates read (2026-12-07)

| Source | Coordinate | How it was read |
|---|---|---|
| `Quantum-L9/.github` main | `aa10386465ed4945be11b1ce4c37678c8219fd39` | authority checkout (non-shallow) |
| `.github` latest admitted release | v3.47.0. The admission record was committed at `222d158` and merged at `95015fcb19fa5125073d38b1f706088676853598` (PR #302). README: "ADMITTED ADDITIVE SUCCESSOR (ADR-044, 2026-12-03)" | same |
| `.github` open PR heads | from `git ls-remote origin 'refs/pull/*'`; each head fetched into `FETCH_HEAD` only, so no branch or ref is written | same |
| `.github` PR metadata (state, comments, reviews, CI) | **UNKNOWN**. `gh api repos/Quantum-L9/.github/...` returns HTTP 403 "GitHub access to this repository is not enabled for this session", and a dot-named repository cannot be attached | — |
| `Quantum-L9/l9-repo-template` | main `2e4fed79dc43b693513c3d896da2e1dad69d8b48` | `add_repo` (read), clone and REST |
| `Quantum-L9/l9-conformance` | main `42dcd69a109ad1d5ad44605fb225cff70a13f74c` | `add_repo` (read) answered "read_available … Nothing was attached"; anonymous git clone |
| `Quantum-L9/l9-semantic-compiler-engine` | main `40a60d0` (0.19.0) | this repository |
| Foundation campaign ledger | `Quantum-L9/Cursor-Governance` `df5ad78` `docs/campaigns/12-05-26/scu-2026-12/handoff/foundation.md` | governance SSOT checkout |

**Release status on `.github` main.** v3.47.0 is the latest admitted release. v3.48.0 and v3.49.0 are on
main as "ADDITIVE SUCCESSOR CANDIDATE (not admitted)" (their `README.md:2`). The v3.48.0 admission
record is the held PR #318, head `a896907b`, which carries "ADMITTED ADDITIVE SUCCESSOR (ADR-045)". It
is not merged, so v3.48.0 is not admitted.

## Prerequisite state table

| # | Dependency | Exact revision / head | Authority status | Acceptance evidence | Unblocking action | Owner |
|---|---|---|---|---|---|---|
| a1 | RepositorySpec schema | `.github` main and admitted v3.47.0: none. Open PR #320, head `a45724b2de3b35a329208a34d1ebbebe7180447f`, v3.52.0 `l9.schema/repository-spec@1` | **open-candidate** | In-record: RC-042 passes, 14 negatives; `make test` NOT RUN; phase 3 NOT RUN; phase 4 not claimed. No Core run and no audit (FND-W10) | Re-stack #320 on the remediated #317/#316 heads, then Core CI, independent audit, candidate merge, and the owner's admission decision in the operator's promotion order. The compiler then binds its seed check to the schema in a candidate-only run | `.github` catalog writer and Foundation CTO; compiler for the binding run |
| a2 | WorkflowSpec schema (`l9.schema/workflow-spec@1`) | Absent from `.github` main, v3.47.0 and every open PR head. Present only in the compiler bundle | **absent** in `.github`. In the compiler: `assumed_admitted_bundle` | None in `.github` | A `.github` successor that admits the existing schema with no new meaning | `.github` semantic owner, with the compiler CTO |
| a3 | Workflow calculus (`l9.workflow-calculus/global@1`) | Same as a2 | **absent** in `.github` | None | Same as a2 | Same as a2 |
| b | `.github` #316, the dependency target binding (`.github` #305) | head `77b7b3527787db71c09a9a73d8adc2c28d8e720b`, base `ad53cb10` (the v3.49.0 candidate). v3.50.0, `l9.binding/python-dependency-package@1` and `l9.schema/implementation-ir@2` | **open-candidate**. Not admitted, and it depends on v3.49.0, a merged candidate whose promotion is blocked | SF-PR-AUDIT: the auditor's FAIL at `6567e7a9` voided its PASS. Remediation commits `ebea16a`, `3e43210` and `77b7b35` followed. Re-audit verdict and Core CI at `77b7b35`: **UNKNOWN**. In-record: RC-040 (16 negatives, 11 selection witnesses); phase 3 NOT RUN | Re-audit PASS and Core CI, then candidate merge. Admission needs the phase-3 run and the owner's decision (details below) | `.github` catalog writer and auditor; compiler for the phase-3 run; operator for admission |
| c1 | `l9-repo-template` #82, engine pin | **Issue, OPEN**. Fix PR #87 merged 2026-12-05T14:45Z (`71038f5`). Pin: engine `6fa635d948d5…` (0.18.0), authority `95015fcb` | Merged factory change. The issue is not closed | `docs/evidence/factory-dependency-birth-01/PIN-QUALIFICATION.md`: `pins-check`, authority-lock replay PASS, Node requalified | Re-pin to an engine that emits implementation-ir v2 and resolves `python-dependency-package@1` once #316 is admitted (engine main is now `40a60d0`, 0.19.0), then close the issue | factory owner (`l9-repo-template`) |
| c2 | `l9-repo-template` #83, kind-aware activation | **Issue, OPEN**. Fix PR #86 merged 2026-12-05T14:46Z (`2e4fed79`, current main) | Merged factory change. The issue is not closed | `ACT-EVIDENCE.md`: 1180 unit tests passed; integration NOT RUN; synthetic fixture only; "No admission is claimed" | After #316 is admitted and the engine is re-pinned, the positive witness #83 asks for: a `dependency` through PREPARE, seal and activation | factory owner |
| c3 | Factory conformance pin | `scripts/birth-runner/activation.pin.json` `l9_conformance` = `b9d81537…` (unreleased). `l9-conformance` main `42dcd69` moved the catalog | — | `PIN-CONFORMANCE-ASSESSMENT.md`: keep `b9d8153`. Moving it alone breaks the factory and the engine catalog reads | A coordinated three-party move: conformance runner, factory catalog path, and an engine release that reads the packaged catalog | `l9-conformance`, factory and compiler |
| d | `l9-conformance` #13, core profile for dependency | **UNKNOWN**. The remote has no `refs/pull/13`, so it is probably an issue. REST: HTTP 403 "GitHub access to this repository is not enabled for this session" | UNKNOWN | Related, read on disk: `l9.fixture-profile/core@1`, `status: published`, `lifecycle_stage: resolvable`, scope `product_kind: dependency`, `archetype_ref: l9.dependency-archetype/semantic-subsystem@1`. It is at main `42dcd69` (`l9_conformance/catalog/fixture-profile-core-1.yaml:1-9`) and at the factory pin `b9d8153` (`catalog/fixture-profile-core-1.yaml`). Cog W2 has that archetype but declares `conformance.profile_refs: []` | Read #13 (CTO, or a push attach outside this lane). Cog's semantic owner declares the profile ref | `l9-conformance` owner; Cog semantic owner |
| e | Witness for #316 without Cog | No existing witness both selects the binding and builds. Candidates are below | — | — | CTO-QUESTION E-1 | CTO, then `.github` or the compiler |

## (a) RepositorySpec, WorkflowSpec and workflow calculus

- **RepositorySpec, `.github` main.** `semantics/` declares no RepositorySpec schema.
  - `semantics/product_topology.schema.yaml:547`: "The RepositorySpec schema is not owned here".
  - `templates/semantic-authoring/repository-spec.yaml:1-3`: "Candidate authoring scaffold. No admitted
    global RepositorySpec schema coordinate is assumed here. `schema: null`".
- **RepositorySpec, open candidate #320** (head `a45724b2`). It is v3.52.0, `l9.schema/repository-spec@1`
  (`semantics/repository_spec.schema.yaml`, canonical source `l9.source/repository-spec-schema@1`).
  - `README.md:2`: "ADDITIVE SUCCESSOR CANDIDATE (not admitted)".
  - Two witnesses are vendored: the engine and Cog W2 at `fea45a69`.
  - `RELEASE_VALIDATION.md`: phase 3 NOT RUN, phase 4 not claimed.
  - It is stacked on #317's earlier head `58a0088`. `git merge-base --is-ancestor` shows that #320 does
    not contain #317's current head `594e45d8`, and that #317 is not on #316's current head.
- **WorkflowSpec and the workflow calculus.**
  - `git grep` over `semantics/` at main and at every open PR head (#293–#296, #308, #316–#322) finds no
    WorkflowSpec schema and no workflow calculus. Main's only hit is `implementation_ir.schema.yaml`,
    which names `workflow_spec_digest`.
  - v3.52.0 `README.md:11`: "WorkflowSpec (`l9.workflow-spec/v1`) authority is not part of this release."
  - v3.50.0 `RELEASE_VALIDATION.md:23-24` (#316) carries the finding forward from #307: admitted
    implementation-ir@1 requires `repository_spec_digest` and `workflow_spec_digest`, which are digests
    of unadmitted schemas.
- **The compiler side.** Both schemas exist only in
  `authority/admitted/semantic-compiler-foundation/semantics/` (`workflow_spec.schema.yaml`,
  `workflow_calculus.yaml`). `semantics.lock.yaml:2-7` records `mode: assumed_admitted_bundle`,
  `assumption_basis: explicit_user_instruction`. This repeats Cog UNKNOWN U03
  (`docs/evidence/cog-rebirth-01/UNKNOWNS.md:48`). Cog W2's WorkflowSpec declares
  `calculus_ref: l9.workflow-calculus/global@1` (`W2/run1/product/workflow-spec.yaml:10`).

## (b) `.github` #316, the dependency target binding (#305)

- **#305.** The remote has no `refs/pull/305`, so it is an issue: the request the template issues
  cite. Its body is UNKNOWN (REST 403).
- **Head and content.** #316 is at head `77b7b3527787db71c09a9a73d8adc2c28d8e720b`. Its merge ref is
  present, so it is open. It adds:
  - `l9.schema/implementation-ir@2`;
  - `l9.binding/python-dependency-package@1` (`semantics/binding_catalog.yaml:188`, selection block `:203-249`);
  - three `ir_catalog` transitions;
  - RC-040;
  - the v3.50.0 record.
- **Status.** v3.50.0 `README.md:2`: "ADDITIVE SUCCESSOR CANDIDATE (not admitted)".
  `RELEASE_VALIDATION.md:27-28`: "Not admitted. Depends on v3.49.0."
- **Remediation under SF-PR-AUDIT-2026-12-06.**
  - The operator's directive (FND-D53) is to remediate #316.
  - The auditor voided its PASS and posted AUDIT FAIL at `6567e7a9`, with an auditor test of sha256
    `13f0b563…` (FND-D55; FND-W08 at `handoff/foundation.md:112`).
  - Three commits followed on 2026-12-07: `ebea16a` ("Remediation of #316 per the Foundation CTO (316
    remediation, 316-WITNESS-1 (a))"), `3e43210` and `77b7b35`. They make selection a phase-1 block,
    over the byte-exact Cog W2 relay.
  - The auditor's test file `test_ir2_audit_dependency_binding.py` is not in the tree at `77b7b35`
    (`git ls-tree`).
  - **Re-audit verdict, Core CI and mergeability at `77b7b35`: UNKNOWN** (REST 403). The ledger row
    FND-W08 still names `6567e7a9`, so it predates the remediation push.
- **What candidate merge requires** (FND-W08): the remediation, then integrated Core CI and the
  candidate merge. Before the Cog rehearsal, no operational claim.
- **What admission requires.**
  1. **The phase-3 independent verification run**, `RELEASE_VALIDATION.md:18`: "**NOT RUN.** Needs a
     candidate-only compiler run emitting implementation-ir v2 for the Cog witness and verifying exact
     preservation." `README.md:14` says the same: "stage implementation does not yet emit v2 and no
     producer run exists". The compiler request is FND-W24 (b).
  2. **Promotion order** (FND-D53): v3.48, then v3.49 closure, then v3.50. That means #318's recut and
     admission, then v3.49 promotion, which is blocked on its own witness list (FND-W06).
  3. **The owner's explicit decision** for the exact subject (`README.md:2`).
- **Is a real build witness required?**
  - **For candidate merge: no.**
  - **For admission: the record requires the phase-3 run**, an emission of implementation-ir v2 with
    exact preservation, not a package build.
  - **For any claim of realization: yes.** The binding rules require independent conformance first:
    - `selection_is_not_realization_and_no_operational_realization_is_claimed_before_independent_conformance`;
    - `final_conformance_is_required_before_generated_artifacts_count_as_realized`;
    - `installable_artifact` is realized only through `l9.binding/repository-operations-pyproject@1`, and
      only when the Python-ecosystem predicate resolves.
  - FND-W08 adds that the Cog rehearsal is needed before any operational claim.
  - Whether the owner will demand an executed build for admission is not stated in any record read:
    **UNKNOWN**.
- **As relayed, Cog W2 does not select the binding.** The result is the typed unknown
  `python_ecosystem_unresolved`, owner `Quantum-L9/l9-cognitive-runtime-next` (`README.md:17`).

## (c) `l9-repo-template` #82 and #83, factory compatibility

- **#82 and #83 are issues, not PRs.** `pulls/82` and `pulls/83` return 404. `issues/82` and
  `issues/83` are `open`, with no comments.
  - #82: "Factory semantic-compiler pin … cannot reproduce locks at admitted v3.47.0 (95015fcb)".
  - #83: "Declared-product activation hardwires python-gate-node@1: regular dependency repositories
    cannot activate".
- **PR #87** (pins) merged at `71038f5` on 2026-12-05T14:45:32Z.
  - `scripts/birth-runner/semantic-compiler.pin.json` now pins engine
    `6fa635d948d5ed39fc6a23b5a7ff463418ca725c` (0.18.0) at `authority_revision` `95015fcb…`.
  - Its `release_status` reads "untagged: engine main 6fa635d (0.18.0)".
  - Evidence: `docs/evidence/factory-dependency-birth-01/PIN-QUALIFICATION.md`.
- **PR #86** (activation) merged at `2e4fed79` on 2026-12-05T14:46:06Z.
  - A `node` keeps `--target-binding l9.binding/python-gate-node@1`. Every other kind passes no binding
    and the engine resolves it.
  - A dependency with no admitted binding is a typed refusal: there is no Node retry and no Gate.
  - Evidence: `docs/evidence/factory-dependency-birth-01/ACT-EVIDENCE.md:10-13,19-25,36-56`.
  - Its fixture `tests/fixtures/synthetic_dependency_product/` is marked "SYNTHETIC — not admitted;
    .github#305 open".
- **Compatibility gap for W2.** The pinned engine `6fa635d` predates `python-dependency-package@1`, and
  the compiler does not yet emit implementation-ir v2. A dependency birth therefore stays a typed
  refusal until all three of the following happen:
  - #316 is admitted;
  - an engine that resolves the binding is released;
  - the factory re-pins to that engine through its `pins-check` / `pins-update` path.
- **Conformance pin.** `activation.pin.json` keeps `l9_conformance` at `b9d8153`.
  `PIN-CONFORMANCE-ASSESSMENT.md` ("Recommendation") explains why moving to `42dcd69` alone would break
  both the factory and the engine.

## (d) `l9-conformance` #13, the core conformance profile for dependency

- **#13 itself is UNKNOWN.**
  - `git ls-remote` lists pull refs 1–6, 8, 9 and 12, and no `refs/pull/13`. That is consistent with an
    issue.
  - `gh api repos/Quantum-L9/l9-conformance/pulls/13`: HTTP 403 "GitHub access to this repository is not
    enabled for this session".
  - `add_repo` with access "read" answered "read_available … Nothing was attached". A push attach is
    outside this lane, so the record stays UNKNOWN.
- **What exists on disk.** `l9.fixture-profile/core@1`: `status: published`,
  `lifecycle_stage: resolvable`, scope `product_kind: dependency`,
  `archetype_ref: l9.dependency-archetype/semantic-subsystem@1`, membership
  `l9.fixture/semantic-subsystem-requires-core@1`.
  - At main `42dcd69`: `l9_conformance/catalog/fixture-profile-core-1.yaml:1-9`. The catalog index is at
    `l9_conformance/catalog/INDEX.yaml`.
  - At the factory pin `b9d8153`: `catalog/fixture-profile-core-1.yaml:1-9`.
  - `README.md:11-13` states its scope.
- **Cog W2** is `semantic-subsystem@1`, so the profile's scope covers it. But Cog W2 declares
  `conformance.profile_refs: []` (`W2/run1/product/product-topology.yaml`). Whether #13 asks for more
  than `core@1` is UNKNOWN.

## (e) A Dependency-kind witness that could serve #316 without Cog

**Search.**
- `git grep -lE '^\s*kind:\s*dependency\b' origin/main -- '*.yaml'` in this repository.
- `git grep -lE '"kind": "dependency"|kind: dependency' origin/main -- tests`.
- The same reading of `l9-repo-template` `tests/fixtures/`.

Every product topology found is checked against #316's selection block
(`binding_catalog.yaml:203-249` at `77b7b35`). The predicates are:
- `product.kind` equals `dependency`;
- `product.kind_exception_ref` is absent;
- `interfaces.actions` is absent or empty;
- the Python ecosystem resolves from `technology.language_constraints` or `build.target_binding_refs`.

| Candidate | Path | Kind / archetype | Selection result under #316 | Builds? |
|---|---|---|---|---|
| The compiler's own product | `product-topology.yaml` | `dependency` / `semantic-subsystem@1`, no kind exception | **refused**: `interfaces.actions` holds `semantic.compile` (`product-topology.yaml:243`). Also `python_ecosystem_unresolved`: no `language_constraints`, no `target_binding_refs` | **Yes**. `pip wheel --no-deps --no-build-isolation` of `origin/main` `40a60d0` gives `l9_semantic_compiler-0.19.0-py3-none-any.whl`. `compile_product()` gives `resolved: True` with nothing unresolved |
| Cog W2 relay (#316's own witness) | `docs/evidence/cog-rebirth-01/W2/run1/product/product-topology.yaml` | `dependency` / `semantic-subsystem@1` | `python_ecosystem_unresolved` (actions `[]`, public surface `mission_demand`) | Not built here. It is Cog, which this item excludes |
| Synthetic binding (DEP-C) | `tests/fixtures/synthetic_dependency_catalog/synthetic_dependency_binding.yaml` | a TEST-ONLY binding, not a product | n/a: never reachable from `src` (`test_the_synthetic_fixture_is_never_reachable_from_src`) | n/a |
| Factory synthetic product | `l9-repo-template` `tests/fixtures/synthetic_dependency_product/` | `dependency`, coordinates deliberately `synthetic` | `python_ecosystem_unresolved` (no actions, no public surfaces, no language constraint) | Not admissible as evidence: "Nothing here is an admitted … archetype, binding or conformance profile" (its `README.md`) |
| Other hits | `authority/admitted/.github/product_kinds.yaml`; `tests/specimens/*/authority/product_kinds.yaml`; Cog `UNKNOWNS/run5-*`, `run6-*` and `pack-v0.4` | catalogs, or earlier Cog runs | n/a, or Cog | n/a |

**Finding.** No existing witness both selects `python-dependency-package@1` and builds without Cog. The
compiler's own product is the only one that builds, and #316 refuses it.

**The refusal rests on a definitional disagreement.**
- The compiler's DEP-C path (`product/birth_closure.py:174` `gate_exposure`) treats a product as exposing
  Gate actions only through an inbound adapter, a declared transport contract, or a `gate_action`
  public entry mode.
  `tests/test_dependency_realization_seam.py:349-351` asserts that the compiler's own Dependency
  "declares no gate actions".
- #316's `gate_actions` predicate (`binding_catalog.yaml:218-220`) refuses any non-empty
  `interfaces.actions`.

**CTO-QUESTION E-1.** Which definition governs? It decides whether the compiler's self product can
serve as #316's build witness, through a `.github` change to the selection predicate or a compiler
change to its topology, or whether the census records "no witness without Cog". Either answer would
also need the compiler topology to declare an admitted Python ecosystem. That is a semantic declaration
by its owner (`identity.semantic_owner`), and this lane does not make it.

## Not done here

- No write to any other repository.
- No admission claim.
- No `.github` PR metadata: REST 403 throughout. Verdicts, CI and review state on `.github` PRs are
  UNKNOWN unless a committed record states them.
