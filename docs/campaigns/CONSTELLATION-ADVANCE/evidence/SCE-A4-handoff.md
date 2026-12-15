# SCE-A4: compiler handoff for State and Cursor-Governance

- **Campaign:** CONSTELLATION-ADVANCE, master plan MC-M09 (approved MC-A23)
- **Lane:** SCE
- **Type:** documentation only

This handoff writes nothing in Cursor-Governance or State. It is evidence and coordinates, not authority. No item here grants admission, release or deployment.

## 1. Qualified compiler identity

| Field | Value | Label |
|---|---|---|
| Repository | `Quantum-L9/l9-semantic-compiler-engine` | |
| Qualified main | `4909a67c60849a25d9184a1c18e26a2ae084f103` (SCE-01..04 merged) | qualified |
| Package version | `0.22.0` (`pyproject.toml`, `SemanticCompiler.version`) | implemented |
| Canonical authority pin | `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b` (Foundation v3.55.0, `product/compiler.py:161`) | implemented |
| Compiler-local admitted bindings | `l9.binding/conformance-closure@2` (fixture-ir@2 at `.github@f2e8d0a5`, v3.57.0); implementation-ir@2 `consumer_owned` root (`.github@c4037484`, v3.58.0); harness-surface@2 (`.github@88f6f96c`) | qualified (SCE-02: every vendored schema is byte-identical upstream) |
| Release v0.22.0 | Tag `v0.22.0` (annotated object `0ec3d4f490888ffafef21db10f6a5e936fbd6ede`) peels to `a44887207b2aa2b7b27acfd88984f68a23fc82c4` (the merge of #201). Release: https://github.com/Quantum-L9/l9-semantic-compiler-engine/releases/tag/v0.22.0. Wheel `sha256:874ada5b88292ec6da1c244ad7f0ef20c78b53599ab370eabe900df836dd9fcd`; sdist `sha256:e97c7f7d143c467eb64c231effeb0ae2091e93b4be5f9859be0cc3a4ccd41253`; installed-wheel self-host `fixed_point: PASS`, `proof_digest sha256:4b3ff21b…3e12` (SCE-05 evidence) | **released** |
| Deployment | none | **not deployed** |

The latest published release is v0.22.0. Consumers should pin the tag commit `a44887207b2aa2b7b27acfd88984f68a23fc82c4`, not `4909a67c`.

## 2. Representations a consumer receives

All of these are digest-bound documents. None of them grants authority.

| Representation | Schema | Produced by |
|---|---|---|
| ProductManifest | `l9.product-manifest/v1` | `product-build`, `node-build` |
| Topology, repository and workflow IRs | `product-topology.ir.yaml`, `repository-spec.ir.yaml`, and `l9.workflow-ir/v1` (raw WorkflowSpec payload; SCE-A2 L3) | `product-build` |
| ImplementationIR | `l9.implementation-ir/v1` and `/v2` (v2 carries the `consumer_owned` composition root at v3.58.0) | `implementation-build`, `node-build` |
| Conformance closure | `closure.json`, conformance IR `l9.conformance-ir/v1`, fixture IR `l9.fixture-ir/v1` or `/v2`, the pytest/v2 suite, and the node artifact | `birth-closure`, `node-build --birth-ready` |
| Birth readiness and requirements | `l9.semantic-compiler.birth-ready/v1`, `l9.semantic-compiler.birth-requirements/v1` | `node-build --birth-ready`, `birth-closure` |
| Node artifact manifest | `l9.semantic-compiler.node-artifact-manifest/v1` | `node-build` |
| Stage checkpoints and receipts (compiler-internal resume evidence) | `l9.semantic-compiler.stage-checkpoint/v1`, `l9.compiler-stage-receipt/v1`, `l9.semantic-compiler.stage-attempt-link/v1` | any compile run with a `resume_profile` |

## 3. Realization limits (from SCE-A2 and SCE-A3)

- **The compiler's own staged recovery: implemented and qualified.**
  - A new session restores P3-P10 from a durable store, reuses valid evidence, invalidates selectively, refuses corrupted evidence and reaches the same successor.
  - On main at `4909a67c` this is qualified by `tests/test_recovery.py` and `tests/test_incremental.py`.
  - The SCE-A3 witness adds the interrupted-session and State-subject cases: `tests/test_sce_a3_continuation_witness.py`, 10 tests. It is **pending**: it lives in Quantum-L9/l9-semantic-compiler-engine#203 at head `0331dd7f2033e453bce9a84890598e67684e8923` and is held unmerged until CA9. Reproduce it from that exact revision.
  - The machinery ships in the released v0.22.0; the witness itself is not yet on main. It is not deployed or operationally demonstrated outside tests.
- **Product workflow continuation: not implemented.**
  - The WorkflowSpec is validated and carried raw, and **no runtime evaluator exists**.
  - A consumer must not read `l9.workflow-ir/v1` as an executable plan, a frontier or a resume point (SCE-A2 L1-L3).
- **The product realization path has no checkpoint store** (SCE-A3 L9). A State realization resumes by deterministic recomputation. Its successor equivalence (byte-identical closures across sessions) is witnessed in #203 at `0331dd7f2033e453bce9a84890598e67684e8923`, pending.
- **Stale evidence is recomputed, not refused** (L4).
- **The compiler-run authority is a constructor string, not the resolved pin** (L5).
- **Resume is reachable only through the request document** (L6).
- **Compiled conformance suites are never run by the compiler.**
  - SCE-03 ran State's suite once, in the offline rehearsal runner: 74/74 cases passed at `l9-state@bf09595d`.
  - That is rehearsal evidence. The final conformance receipt belongs to `l9-conformance`.

## 4. Currentness requirements

A consumer may rely on a compiler output only while all of the following hold:

1. **Exact compiler revision.**
   - Every artifact embeds the compiler version, and digests move with it (`docs/release/v0.22.0/VERSION-RESTAMP.md`).
   - Artifact digests of a release build also move with the commit time (`SOURCE_DATE_EPOCH`, `tools/release_build.py`).
   - Qualify against the exact commit consumed, never against a nearby one (SCE-04).
2. **Exact authority.**
   - The product lock's `effective_revision` must resolve against the compiler's canonical pin, or against its historical replay pins.
   - A lock at a different `.github` revision is refused with `REVISION_MISMATCH` (State #55).
   - The convergence to a newer admitted pin is planned in SCE-06 and waits on CA11. It is never a bare SHA swap.
3. **Exact inputs.** Topology, repository spec, workflow spec, contract catalog and lock are digest-bound, so any byte change invalidates dependent artifacts.
4. **Evidence currency.**
   - A compile receipt or stage checkpoint is evidence, never authority (`cache_grants_authority: false`, `prior_receipt_is_evidence_not_authority`).
   - It is reusable only when its input, closure, profile, subject, authority revision and compiler version all match.

## 5. Integration coordinates

### State (`Quantum-L9/l9-state`, read at `bf09595d1ee89a5b31b04221bf9321795dbd01f7`)

| Coordinate | Value |
|---|---|
| State lock | `semantics.lock.yaml` `effective_revision` `Quantum-L9/.github@88f6f96c`; equal to the compiler pin |
| Compiler recorded by State | `repository-spec.yaml:142`: `l9-semantic-compiler-engine@7d14ca7d… (0.20.0) product-lock` |
| Witness | SCE-03 (`evidence/SCE-03-state-witness.md`): `node-build --birth-ready` is birth-ready and byte-identical twice; the suite passed 74/74. SCE-04: the installed-wheel output is byte-identical |
| Commands | `l9-semantic-compiler birth-closure --source-root <state> --source-revision <sha> --output-dir <out>`; `l9-semantic-compiler node-build --birth-ready …`; `tools/run_conformance_suite.py` with the driver `l9_state_conformance_harness.driver:create_driver` |
| Open State-owned items | S-1: committed `AGENTS.md`/`README.md` say `make-v1` while `repository-spec.yaml:241` declares `make-v2`, so regenerate them with `repo-contracts`. A-2: the v3.55.0 lock keeps the v3.57 and v3.58 capabilities out of reach. State #55 (G8 `profile_refs`) is HELD and hits `REVISION_MISMATCH` until the SCE-06 convergence and CA11 |

### Cursor-Governance (`Quantum-L9/Cursor-Governance`, read-only for this lane)

| Coordinate | Value |
|---|---|
| Compiler pin | 16 `generated/governance/**/bundle.lock.json` record `producer` `5226b027546ae3b4693d594421e7fb53ed506583` (`0.20.0`); installed by `ops/scripts/semantic_compiler_pin.py` |
| Capability used | `project` (projection compilation). Not affected by #171, #175 or #167. 0.21.0 and 0.22.0 are version restamps for projection artifacts |
| Smallest gap | Cursor-Governance-owned re-pin: regenerate the 16 bundles at the new producer revision once v0.22.0 is released. Each bundle's `generated_by.version` and dependent digests move, and no semantic change is expected |
| Continuation relevance | The SCE-A3 resume evidence is compiler-internal. A Cursor-Governance session could resume a compile only by passing a `resume_profile` with a shared durable `store_root`. That is supported by the API and not by the CLI (L6) |

## 6. Labels

| Item | Label |
|---|---|
| SCE-01..04 | implemented, qualified (merged) |
| v0.22.0 | **released** (tag `v0.22.0` at `a44887207b2aa2b7b27acfd88984f68a23fc82c4`, verified) |
| SCE-A2 | qualified (read-only) |
| SCE-A3 staged-recovery witness | qualified at #203 head `0331dd7f2033e453bce9a84890598e67684e8923` (10 tests); **pending**, not on main until CA9 |
| Product workflow continuation | not implemented |
| Any deployment | not deployed |
| Operational demonstration | none outside tests and the SCE-03 rehearsal run |
