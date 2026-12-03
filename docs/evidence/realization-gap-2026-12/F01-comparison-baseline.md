# F01 — Comparison baseline: frozen specimens for the later lanes

This record freezes the five specimens the later comparison lanes measure against, each as one row
with its repository path and git blob or tree id at the campaign base revision. For each specimen it
records, from the repository's own tests and tools (never estimated): which artifacts the compiler
generates, which are bound to a provider or an external owner, and which are unresolved. Where a
specimen is not present in this repository it says so and names the owner; nothing is fabricated.

Every claim is cited as a repo-relative `path:line` at the citation revision
`4816abd138f38e8aa0d4a7364096e7464a030217`. That is `main` after PR #71, the revision this
record's PR branch was cut from, and it is retained on origin. Anything not provable from this
repository is marked **Unknown** and its external owner is named. This file changes no code.

## 1. Bases

| Name | Value | Evidence |
|---|---|---|
| Citation revision | `4816abd138f38e8aa0d4a7364096e7464a030217` | parent of this record's first commit on its PR branch; retained on origin (`main`) |
| Tree/blob ids | read with `git rev-parse 4816abd:<path>` | git object store at the citation revision |
| Derivation note | The worker derived this record in a container at campaign commit `6154e4f`. That commit is container-local and does not exist on origin, so no claim is cited against it. Every tree/blob id and every cited `path:line` below was recomputed or compared at `4816abd` and is identical there. | `git rev-parse 6154e4f:<p>` = `git rev-parse 4816abd:<p>` for every specimen path in §2/§2a; `git diff 6154e4f 4816abd` over every cited specimen, test and tool path is empty |

## 2. Specimen freeze table

| # | Specimen | Repository path | Git id at citation revision (`4816abd`) | Present here? |
|---|---|---|---|---|
| 1 | original State tree | none — not carried (external) | **Unknown** — external object store; only the source revision is recorded | no |
| 2 | first carried State specimen (`ce0c4973`; not the current one, see §2a) | `tests/specimens/l9-state` | tree `254e0f6f2b009e64c65446563528f1715ecfb13f`; `SPECIMEN.yaml` blob `a30f0d26f3822b94ee5bb80acb7a2e860bd64245` | yes |
| 3 | native l9-state 711da68 fixture denominator | `tests/specimens/l9-state-711da68` | tree `3c483be104a3acd2ca0c219bbd3d1c06cc8adbdd`; `SPECIMEN.yaml` blob `dc6d15681e05f191303443d22f3d6d407362bc2e` | yes |
| 4 | content-to-record negative control | `tests/specimens/content-to-record` | tree `6d7b93642ed1942464ce3ed26e07c8af0fd58ec2` | yes |
| 5 | eligible generic positive control (F1 candidate corpus) | `tests/specimens/github-semantics-f1-v3.40.0` | tree `fff38b0dd93974800eae216751ae6bcf4b9c1f98`; `SPECIMEN.yaml` blob `8134c17cfcc4465e15ea53a50d13fa77059cea38`; recorded `source_tree` `9f702ddc7fdc7461da09e81a205e3ce572d8238e` | yes |

## 2a. Correction: the current State specimen (added at publication)

The worker labelled `tests/specimens/l9-state` as "current". In fact it is the first carried State
revision, `ce0c4973` from `l9-wip#27` (`tests/specimens/l9-state/SPECIMEN.yaml:13-16`). The same
ordering error was found and corrected in D01 (PR #72, §1 of `D01-behavior-sufficiency.md`).

Ordered by what this repository records, the State specimens run:

`ce0c4973` (#27) → `281712e` / `202a630` / `711da68` (#39; before A9, after A9, after A10;
`tests/test_rehearsal_state.py:3-7`) → `ae0c3f8` → `ec92985` (#40 head) → `9c97188` (the
birth-payload branch head, added last).

For the later lanes, "current State" therefore has three rows. Each covers what its specimen
carries:

| # | Specimen | Repository path | Git tree id (`main` at publication) | What it carries | Measured compiler result |
|---|---|---|---|---|---|
| 2b | current State: operation semantics and source | `tests/specimens/l9-state-711da68` | `3c483be1…` (row 3) | contracts including `STATE_OPERATION_SEMANTICS.yaml`, fixtures, `source.tar.gz` | rehearsal: 31 obligations, 0 refusals, execution pending (§3.3) |
| 2c | current State: declared compiler inputs | `tests/specimens/l9-state-ec92985` | `92dc7fcc2dcc02c5044df1b658f720f9fe936273` | topology, repository/workflow specs, authority; no source (`l9-state-ec92985/SPECIMEN.yaml:2-6`) | `repo-contracts` reproduces the four golden documents byte for byte (`tests/golden/l9-state-ec92985/{AGENTS.md,ARCHITECTURE.md,README.md,llm.txt}`, `tests/test_node_docs.py:118-124`); node-build refuses this revision because its inbound adapter `implementation_ref` names a module, not a registration callable (`SPECIMEN.yaml:4-6`) |
| 2d | current State: birth-payload RepositorySpec | `tests/specimens/l9-state-9c97188` | `291c6ba6ea28a3de5808e1097a813ea4e5ceb532` | `repository-spec.yaml` only (`l9-state-9c97188/SPECIMEN.yaml:20`) | Neither deploy artifact is determined. Unresolved: `node_runtime` and `deployment` (profile), `node_runtime` (image) (`tests/test_node_deploy.py:497-530`) |

Rows 2b–2d are the comparison baseline for "current State". Rows 1–2 are history. No specimen newer
than `9c97188` exists in this repository. Whether State has moved past it is **Unknown**, and the
owner is `Quantum-L9/l9-state`.

All ids in §2 and §2a are taken at the citation revision `4816abd` (§1).

## 3. Per-specimen rows

### 3.1 Original State tree — not present

- **Repository path / git id:** no repository path; no tree id is recorded in this repository.
  The provenance of the tree is recorded as `source_repository: Quantum-L9/l9-wip`,
  `source_pull_request: Quantum-L9/l9-wip#27`,
  `source_revision: ce0c4973af31aa68741014febef1364ba58f3e3f`,
  `source_root: l9-state/l9-state-FULL-WORK-PACK-HANDOFF-READY/l9-state` —
  `tests/specimens/l9-state/SPECIMEN.yaml:13-16`. Its git tree id lives only in the external
  `Quantum-L9/l9-wip` object store and is **Unknown** from this repository; owner
  `Quantum-L9/l9-wip`.
- **Artifacts the compiler generates:** cannot be measured here — the tree is not present, so no
  in-repo tool or test runs against it. The compiler's behavior on the *carried subset* of this tree
  is measured in §3.2.
- **Bound to a provider or external owner:** the whole tree is owned by `l9-state`
  (`semantic_owner: l9-state` — `SPECIMEN.yaml:6`). The carried subset excludes the implementation,
  docs, fixtures, build_state and pack history — `SPECIMEN.yaml:22-24` — so the original tree's
  implementation source, docs and fixtures are bound to the external owner `l9-state`
  (`Quantum-L9/l9-wip@ce0c4973`, `SPECIMEN.yaml:13,15`).
- **Unresolved:** not evaluable here; **Unknown** — owner `l9-state`.

### 3.2 Historical State specimen (first carried, `ce0c4973`) — `tests/specimens/l9-state`

Provenance: `Quantum-L9/l9-wip#27` at `ce0c4973…`, carried as a digest-bound evidence specimen whose
bytes are "evidence not semantic authority" — `tests/specimens/l9-state/SPECIMEN.yaml:5-9,14-15`.
The carried subset is root contracts, the invariant catalog, the reason-code catalog, the public
JSON Schemas and *empty* `src/` and `tests/` roots; implementation is not carried —
`SPECIMEN.yaml:22-24`.

- **Artifacts the compiler generates** (measured by `tests/test_acceptance_l9_state.py` and
  `tests/test_product.py`):
  - `product-build` writes four build artifacts — `product-manifest.yaml`,
    `product-topology.ir.yaml`, `repository-spec.ir.yaml`, `workflow-spec.ir.yaml` —
    `tests/test_product.py:9-16` (`write_product_build` returns 4 paths).
  - The manifest is fully resolved: `build.resolved is True`, `build.unresolved == ()`, and every
    `resolved_manifest_gate` entry passes — `tests/test_acceptance_l9_state.py:144-151`.
  - The consumer `compile` path lowers a node-wiring projection only from the resolved manifest:
    `repository-spec.compiled.yaml` / `.json` via the local binding `l9.binding/node-wiring@1` —
    `tests/test_acceptance_l9_state.py:56-62,292-311`.
- **Bound to a provider or external owner:**
  - No behavior is generated: the Python target's behavior-kind table is empty by authority, so a
    generable action is refused, never re-routed to a bound implementation —
    `src/l9_semantic_compiler/passes/python_node.py:317-323`. Stage 14 classifies each action as
    `bound` only through a bound inbound port, else `unresolved` —
    `src/l9_semantic_compiler/passes/implementation.py:641-648`.
  - The outbound `StateStore` port is realized by the provider adapter `MongoStateStore` with
    `provider: MongoDB` (`tests/specimens/l9-state/product-topology.yaml:322-327,348-353`), and the
    only allowed provider is `MongoDB` (`:369-377`), so the persistence realization is bound to the
    `MongoDB` provider; `MemoryStateStore` is a second, providerless adapter (`:354-357`).
  - Every `implementation_ref` points into `src/` (`product-topology.yaml:320,327,333,339,345,353,
    357,362`), and `src/` is carried empty (`SPECIMEN.yaml:22-24` with `tests/specimens/l9-state/src/.gitkeep`),
    so the State service, ports and adapters are bound to the external owner `l9-state`, not carried.
- **Unresolved:** none — `build.unresolved == ()` (`tests/test_acceptance_l9_state.py:148-149`).

### 3.3 Native l9-state 711da68 fixture denominator — `tests/specimens/l9-state-711da68`

Provenance: the published, audited l9-state candidate `Quantum-L9/l9-wip#39` at
`711da6842378eea88d5dace26ffa48bedd632a7b`, carried as plain files plus one deterministic
`source.tar.gz` (USTAR, mtime 0) — `tests/specimens/l9-state-711da68/SPECIMEN.yaml:2-6,17-18`.
This is the fixture denominator the later lanes compare their case counts against.

- **Artifacts the compiler generates** (measured by `tests/test_rehearsal_state.py` and
  `tests/test_rehearse_product.py`):
  - The rehearsal lowers `conformance_ir` with **31 obligations** —
    `tests/test_rehearsal_state.py:214`.
  - It renders a suite of four files — `conftest.py`, `l9_conformance_cases.json`,
    `l9_conformance_eval.py`, `test_l9_conformance.py` — `tests/test_rehearsal_state.py:171-176`
    and `tests/test_rehearse_product.py:39-44`.
  - It records the checked driver factory (`l9_state_conformance_harness.driver:create_driver`,
    module `src/l9_state_conformance_harness/driver.py`, harness root
    `src/l9_state_conformance_harness`) with zero refusals —
    `tests/test_rehearsal_state.py:201-213`.
  - The runner tool writes `rehearsal_record.json` and `conformance_ir.json` to the output
    directory, and `suite/` — `tools/rehearse_product.py:167-181,231-234`.
  - Result: `refusals: []` and `execution: pending` — the suite is compiled, never run here —
    `tests/test_rehearsal_state.py:205-206`, `tests/test_rehearse_product.py:27-30`.
- **Bound to a provider or external owner:**
  - The product and conformance-harness source are carried inside `source.tar.gz`
    (archive sha256 `afb9ac30…`) — `SPECIMEN.yaml:22-24` — and are owned by `l9-state`
    (`semantic_owner: l9-state`, `SPECIMEN.yaml:8`); they are executed only by the rehearsal runner
    in a temporary offline copy — `SPECIMEN.yaml:5-6,14`.
  - The driver factory is State-owned content the compiler checks statically, never imports —
    `tests/test_rehearsal_state.py:11-14`.
  - Authority input is the F1 candidate schemas and `Quantum-L9/.github@44e02a09…` —
    `tests/test_rehearsal_state.py:35-36`.
- **Unresolved:** none at the rehearsal stages (`refusals: []`); `execution` stays `pending` because
  the suite runs only in the external rehearsal runner, not in this repository —
  `tests/test_rehearsal_state.py:11-14,205-206`. External owner of the actual run:
  `l9-conformance` / the rehearsal venv (`tools/build_rehearsal_venv.py`, `tools/run_conformance_suite.py`).

### 3.4 content-to-record negative control — `tests/specimens/content-to-record`

Provenance: candidate semantic source pack `L9_Content_to_Record_Semantic_Spec_v1.1.zip`
(sha256 `b2febc30…`) — `tests/specimens/content-to-record/PROVENANCE.md:3-4`. It is the negative
control: a candidate with six declared material unknowns that must compile "compiled, not resolved"
(exit 2), never resolved.

- **Artifacts the compiler generates** (measured by `tests/test_content_to_record_specimen.py`; the
  contract validation run re-measured this, see §4):
  - `product-lock` → `semantics.lock.yaml`; `product-build` → `product-manifest.yaml`,
    `product-topology.ir.yaml`, `repository-spec.ir.yaml`, `workflow-spec.ir.yaml`, exiting **2**
    ("compiled, not resolved") — `PROVENANCE.md:64-80`,
    `tests/test_content_to_record_specimen.py:83-132`.
  - `compiled/` holds one committed real run, regenerated by the test rather than read —
    `tests/test_content_to_record_specimen.py:296-314`.
- **Bound to a provider or external owner:** the six unknowns are owner actions, not compiler
  defects — `tests/test_content_to_record_specimen.py:54-63`. The product repository does not exist
  (`source_repository: candidate_not_created` — `tests/specimens/content-to-record/product-topology.yaml:317`,
  `tests/specimens/content-to-record/repository-spec.yaml:137`), and the implementation source is
  absent (the declared `src/` root does not exist) — `tests/test_content_to_record_specimen.py:277-279`.
- **Unresolved** (the six declared material unknowns, exactly — `tests/test_content_to_record_specimen.py:164-178`):
  `CTR_IMPLEMENTATION_BINDINGS` (`product-topology.yaml:320`), `CTR_FINAL_CONFORMANCE` (`:326`),
  `CTR_CONTENT_AND_DESTINATION_CAPABILITY` (`:332`), `CTR_CANDIDATE_REPO`
  (`repository-spec.yaml:140`), `CTR_PROFILE_STATUS` (`repository-spec.yaml:143`),
  `CTR_OPERATIONAL_IDEMPOTENCY` (`workflow-spec.yaml:252`). The two false manifest gates are
  `repository_structure_realized` and `unresolved_hard_semantic_gaps_empty` —
  `tests/test_content_to_record_specimen.py:69-72,180-183`.

### 3.5 Eligible generic positive control — `tests/specimens/github-semantics-f1-v3.40.0`

Provenance: exact `Quantum-L9/.github` Semantic Foundation v3.40.0 candidate bytes (`.github#247`,
`44e02a09…`), `candidate_not_admitted` — `tests/specimens/github-semantics-f1-v3.40.0/SPECIMEN.yaml:2-6,8,17-19`.
This is the generic (non-State) positive control: its positive corpus must pass every document rule
and every negative must be rejected under the rule it names. It is the "one place the F1 candidate is
named" — `tests/test_fixture_ir.py:26-29`.

- **Artifacts the compiler generates:** none — the specimen is authority/test data consumed by the
  `fixture_ir` / `conformance_ir` / `harness_surface` validators, which return violation lists, not
  artifacts. The positive corpus passes with no violations and correspondence evidence —
  `tests/test_fixture_ir.py:95-98` — and every negative document kind is consumed by some test —
  `tests/test_f1_corpus.py:74-76`. The nine handled document kinds are `fixture_ir`,
  `conformance_ir`, `evaluation`, `verdict`, `precondition`, `product_file`, `harness_surface`,
  `fixture_harness`, `closure` — `tests/test_f1_corpus.py:53-63`.
- **Bound to a provider or external owner:** no provider binding; the candidate bytes are owned by
  `Quantum-L9/.github` (`SPECIMEN.yaml:9`) and pinned only by test-only locks, never by the
  production lock — `SPECIMEN.yaml:14`.
- **Unresolved:** none for the positive control — the positive `fixture_ir` passes every rule
  (`tests/test_fixture_ir.py:95-98`) and the positive product-file refs resolve on raw bytes
  (`tests/test_f1_corpus.py:90-102`). The negative corpus entries are expected typed rejections, not
  unresolved compiler obligations.

## 4. Measurement note

- Rows 3.4 and 3.5 were re-measured in-session with the contract's validation command
  `python3 -m pytest -q -p no:cacheprovider tests/test_content_to_record_specimen.py tests/test_f1_corpus.py`,
  which passed **58 tests**. That run exercises the content-to-record compile (exit 2 with exactly
  the six declared unknowns) and the F1 positive/negative corpus.
- Rows 3.2 and 3.3 are established by the committed deterministic regression tests
  `tests/test_acceptance_l9_state.py`, `tests/test_product.py`, `tests/test_rehearsal_state.py` and
  `tests/test_rehearse_product.py`, whose assertions are cited above; those files are the
  repository's recorded measurements at the base revision. They were not part of this contract's
  validation command and were not re-run in-session.

## 5. Unknowns and external owners (summary)

- The original State tree's git tree id (and the tree itself) is **Unknown — not provable from this
  repository**; owner `Quantum-L9/l9-wip` (source revision `ce0c4973…`,
  `tests/specimens/l9-state/SPECIMEN.yaml:13-16`).
- The State implementation, docs, fixtures, build_state and pack history behind the historical first-carried
  State specimen are **not carried** — `tests/specimens/l9-state/SPECIMEN.yaml:22-24` — owner `l9-state`
  (`Quantum-L9/l9-wip`).
- Whether the 711da68 conformance suite actually passes at runtime is **Unknown — not provable from
  this repository** (the rehearsal stops at `execution: pending`,
  `tests/test_rehearsal_state.py:205-206`); owner `l9-conformance` / the rehearsal runner
  (`tools/run_conformance_suite.py`, `tools/build_rehearsal_venv.py`).
- Whether the six content-to-record unknowns are ever resolved by their owners is **Unknown — not
  provable from this repository**; owners are the named subjects of each unknown
  (`product-topology.yaml:320,326,332`, `repository-spec.yaml:140,143`, `workflow-spec.yaml:252`).
- Whether the F1 candidate bytes are admitted (they are `candidate_not_admitted`,
  `SPECIMEN.yaml:8`) is **Unknown — not provable from this repository**; owner `Quantum-L9/.github`.

Every other claim above is provable from this repository at `4816abd` via the cited `path:line`
references. No code is changed by this record.
