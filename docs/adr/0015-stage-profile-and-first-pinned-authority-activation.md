# ADR-0015: Activate the stage profile and pin every admitted source the compiler names

## Status

Proposed. Source: campaign SCE-BEHAVIORAL-REALIZATION-01, lane C1, 2026-12-23. Builds on
[ADR-0012](0012-authority-pin-v3.62.0-and-admitted-implementation-ir-v2.md). The authority revision
does not move: it stays `Quantum-L9/.github@218057b0` (v3.62.0).

## Context

- The compiler projects each compilation stage's solver from `compilation_profiles.yaml` and
  `solver_catalog.yaml`, and it already carried byte pins for both. No lock named them. So every stage
  of every product was `unknown` / `profile_unresolved`, and the rule that a mandatory stage `fail`
  blocks `resolved` had nothing to act on.
- `l9.schema/law-ir@1` and `l9.schema/port-obligation-ir@1` are admitted and were pinned nowhere.
- Four lock entries (`canonical_sources`, `generic_compiler_manifest`, `projection_profiles`,
  `repository_classes`) were bare blob ids. They carried no path, digest or revision, matched no
  pinned revision, and no code read them.
- `tools/authority_convergence.py` covered one of the pin tables.

## Decision

1. **Pin four sources.** The self-host lock binds `compilation_profiles.yaml`, `solver_catalog.yaml`,
   `law_ir.schema.yaml` and `port_obligation_ir.schema.yaml` at `218057b0`, vendored byte-exact. They
   join `_CANONICAL_CATALOG_PINS`; the two stage catalogs keep their one table in
   `engine/solver_profile.py`, and the canonical table reads from it. The canonical reader resolves
   none of the four at a replay revision. The stage loader is a second reader: it loads the two stage
   catalogs from a lock coherent at `88f6f96c`, where their bytes are identical, and from no older one.
2. **Product locks carry the stage catalogs, optionally.** `product-lock` always writes both.
   `verify_product_lock` verifies them like any applicable catalog, and refuses one without the other
   (`optional_source_group_incomplete:<name>`). A lock with neither stays valid. Making them mandatory
   would have broken every lock already derived at `218057b0`. Such a lock compiles as before, with
   each stage reported `profile_unresolved`. The groups live in `_OPTIONAL_LOCK_CATALOG_GROUPS`, so a
   later pass that needs another catalog adds a group and breaks no existing lock.
3. **A derived entry keeps its four fields.** The stage loader required a `sha256` field that derived
   entries do not have. A declared `sha256` must still equal the pin; an absent one is accepted. The
   bytes are checked against the pinned sha256, blob id and semantic digest either way.
4. **A mixed lock gives no stage profile.** The loader refuses it when the lock's revision-bound
   sources name more than one revision. More generally, a lock that names a stage catalog which does
   not load leaves the product unresolved (`stage_profile:<catalog>:<problem>`), with or without an
   authority store. Without a profile no stage is mandatory, so the damage would otherwise switch
   enforcement off in silence. A lock that names neither catalog compiles as before.
5. **Remove the four bare blob ids.** Rebinding them would mean vendoring four files that nothing
   reads and moving them at every pin move. A test now requires every lock source to be a key of the
   convergence tool.
6. **The convergence tool covers every pinned source**: all catalog tables, the packaged conformance
   schemas, named first pins (`--first-pin`), the assumed bundle, and the selector model that
   `passes/projection.py` pins by path and hash. It stays read-only. The stage and pattern loaders hold
   one set of bytes each, so the report names the revision a move must add to their lists, and says
   when a changed catalog has no replay route (`no_replay_route`).
7. **Emitted closures do not change.** The three schemas under `l9.binding/conformance-closure@1` were
   admitted by v3.44.0 (`.github` ADR-041). `BINDING.yaml` records that in `schema_admission`, which
   nothing emits. The emitted `authority_status` stays `candidate_not_admitted`, for two reasons. The
   binding itself is compiler-local and admitted by nobody. And the l9-conformance runner accepts
   exactly that value and refuses any other.

## Consequences

- `product-build` stage verdicts are real. A mandatory `fail` blocks `resolved`; an `unknown` does not,
  and the build is reported not qualified: `product-build` prints `stage_qualification`.
- The refusal for a kind without a binding names the admission instead of a pending request: its
  diagnostics carry `admitted_since` and no longer `pending_admission` (ADR-0007, amended).
- No product that resolved before is blocked now. Every local validator restates gate checks that
  already blocked `resolved`, so activation adds names and evidence, not new refusals. Stage 7
  (`laws`) is the first validator that can fail alone; it is still unbound. The census is in
  `docs/campaigns/SCE-BEHAVIORAL-REALIZATION-01/C1.md`.
- ProductManifest, ImplementationIR, package, node and closure bytes are unchanged, with an existing
  lock and with a freshly derived one. The derived lock itself gains two entries and two files.
- A product that regenerates its lock commits two more files under the lock's `authority/` directory.
- A compiler older than this change refuses a new lock (`source_not_applicable`). None is released:
  the last release, v0.23.0, pins `88f6f96c`.

## Open

| Item | Owner |
| --- | --- |
| Accept an `authority_status` other than `candidate_not_admitted` in a closure | Quantum-L9/l9-conformance |
| Admit the rest of the assumed bundle (`ADMISSION_STATE.yaml`) | Quantum-L9/.github |
| Bind a validator for Stage 7; judge Stage 11 on declared inputs | lanes C2, C3 |
