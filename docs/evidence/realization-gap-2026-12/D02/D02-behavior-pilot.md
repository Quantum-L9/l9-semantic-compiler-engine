# D02 — Behavioral lowering pilot: C3 (`request_digest` / `state_digest`)

This record executes the D02 contract for the C3 pilot candidate named by D01
(`docs/evidence/realization-gap-2026-12/D01-behavior-sufficiency.md`, §4): the smallest
deterministic behavioral lowering, admitted only where existing admitted authority determines it.

**Branch taken: Step 2b (not admitted).** No `src/` file is changed. The pilot is blocked/deferred
until an owner admits the missing semantics.

## 1. Step 1 — what the pinned bytes admit

The compiler's pin is read from the bytes, not assumed:
`_CANONICAL_AUTHORITY_REVISION = "acbd296b0714d83000e4262c737e4aa34ace32d3"`
(`src/l9_semantic_compiler/product/compiler.py:131`, Quantum-L9/.github v3.46.0). The admitted
Stage 14 behavior authority is the two catalogs named by the contract, each pinned and byte-verified
at that revision (`src/l9_semantic_compiler/product/compiler.py:178-187`):

| Catalog | Coordinate (compiler pin) | Blob |
|---|---|---|
| `binding_catalog.yaml` | `l9.binding-catalog/global@1` | `55ba048ed5b6cb827e1c2f3ff2bc0acda84caea1` |
| `implementation_ir.schema.yaml` | `l9.schema/implementation-ir@1` | `79f41ae3b9acbc479cc8125a9ea830061091cf79` |

Their admitted bytes at the pin are carried in this repository under
`authority/admitted/.github/` (tracked, not this worktree's edits).

- `binding_catalog.yaml` — `l9.binding/python-gate-node@1`
  (`authority/admitted/.github/binding_catalog.yaml:154-187`) maps no behavior construct. Its
  `maps` are composition/wiring only (`:164-172`). The single behavior rule in the entire catalog
  is `behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it` (`:180`).
  No behavior-contract kind is admitted.
- `implementation_ir.schema.yaml` — declares `behavior_contract_ref`
  (`authority/admitted/.github/implementation_ir.schema.yaml:129`) and
  `provenance.behavior_contracts` (`:263`, `:274`), and the rules that a generable behavior
  resolves only through an *admitted* behavior contract (`:304-306`), but the schema enumerates no
  admitted behavior-contract kind.

Conclusion: **no admitted behavior-contract kind determines C3.** `ImplementationAuthority.behavior_contracts`
is empty by authority (`src/l9_semantic_compiler/passes/implementation.py:56-65`) and
`SUPPORTED_BEHAVIOR_KINDS` is empty by authority
(`src/l9_semantic_compiler/passes/python_node.py:317-323`). Because nothing here was admitted,
no entry may be added to either table and no digest code may be generated; Step 2a is not
authorized.

## 2. Owner questions (blocking)

1. **To `Quantum-L9/.github`** — admit, at the revision this compiler pins (`acbd296b`), a
   behavior-contract kind whose resolved content determines C3:
   `request_digest = SHA-256(JCS({action, domain_request}))` with the null-omission and
   principal-exclusion rules, and
   `state_digest = SHA-256(JCS({schema_ref, schema_digest, lifecycle, payload}))`
   (`tests/specimens/l9-state-711da68/contracts/STATE_OPERATION_SEMANTICS.yaml:195-217`). Until a
   kind is admitted, no `SUPPORTED_BEHAVIOR_KINDS` entry may exist and no behavior code may be
   generated (`authority/admitted/.github/binding_catalog.yaml:180`).
2. **To `Quantum-L9/l9-state`** — promote SOS C3 beyond `status: candidate`
   (`tests/specimens/l9-state-711da68/contracts/STATE_OPERATION_SEMANTICS.yaml:11`, `:195-217`).
   C3's rule text is a candidate and carries no admitted law, so it cannot be lowered as generated
   behavior even if a kind were admitted.

## 3. What the compiler still does (branch proof)

`tests/test_behavior_pilot_c3.py` proves the 2b branch taken:

- **Step 1** — the pinned authority admits no behavior-contract kind that determines C3:
  `authority.behavior_contracts == {}`, `SUPPORTED_BEHAVIOR_KINDS == {}`, and the target binding
  maps no behavior construct.
- **C3 stays bound** — State's interface actions lower to `disposition: bound` with
  `implementation_ref` `src/l9_state/service.py::StateService`; no action is `generable` and
  `provenance.behavior_contracts` is empty. C3's realizing source (`src/l9_state/digests.py`) is
  carried as bound evidence (`tests/specimens/l9-state-implementation/SPECIMEN.yaml`), never
  regenerated.
- **C3 stays unresolved** — a declared `behavior_contract_ref` on `state.create` lowers to
  `disposition: unresolved` with result `unresolved` and reason
  `behavior-contract coordinate kind is not admitted`.
- **Generable stays refused** — a generable behavior is refused at Stage 15 with
  `LoweringUnavailable`, `supported_behavior_kinds == []` and the exact missing coordinate named;
  it is never silently re-routed to a bound implementation.

## 4. Reference vectors

`tests/specimens/l9-state-711da68/fixtures/DIGEST_VECTORS.json` is owner-carried evidence
(`l9.state.digest-vectors/v1`, `RFC8785-JCS+SHA-256`), not generated output. Each vector names its
own `canonical_utf8` and `sha256`. It is the 2a reference that a future admitted lowering would
have to reproduce byte-for-byte; in this branch it is cited only, never consumed as semantic
authority.

## 5. Residuals

- Whether any behavior-contract kind has been admitted anywhere since the compiler's pin: **Unknown**,
  owner `Quantum-L9/.github`. This record judges only the pinned bytes.
- Changes to SOS after `711da684`, and promotion of C3 beyond candidate: owner `Quantum-L9/l9-state`.
