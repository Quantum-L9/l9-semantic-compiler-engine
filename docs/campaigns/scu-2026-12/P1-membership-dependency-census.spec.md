# P1 — Membership dependency census: lane spec

Campaign: `scu-2026-12` (Semantic Capital Utilization), workstream P (projection resilience).
Lane: P1. Kind: read-only analysis. Deliverable: [`P1-membership-dependency-census.md`](P1-membership-dependency-census.md).
Downstream consumers: P2 (computed closure `I_effective = I_explicit ∪ I_required_by_selected_contracts`) and P3 (de-duplicated successor schemas).

This spec restates the CTO lane brief's acceptance criteria. The auditor checks the report against it.

## Scope

- **Compiler side.** `Quantum-L9/l9-semantic-compiler-engine` at the lane base commit: `src/` and `tools/` (not `tests/`).
- **Authority side.** Every projection profile, composition profile, selector model and payload schema in `Quantum-L9/.github` `semantics/`. These are read through the session's authority checkout at one named revision.
- **Writes.** Only the two files under `docs/campaigns/scu-2026-12/`. No code change.
- **`.github`.** Read-only. Successor records are named as CTO-QUESTION candidates and are never written.

## Acceptance criteria

| # | Criterion | Report section |
|---|---|---|
| A1 | Every projection profile and payload schema the compiler consumes at current main is listed, with the `.github` revision SHA it was read at. | §1, §3 |
| A2 | Every double-enforcement site (selector plus schema `enum`/`const`/`min_items`/`max_items`) is listed. Each site has file:line citations on both sides, and the authoritative side is named. | §4, §5 |
| A3 | Every membership constraint carries exactly one class (STRUCTURAL, SELECTION-MEMBERSHIP or NORMATIVE) with a one-line justification. | §6 |
| A4 | Every compiler-code site that hard-codes an invariant or contract id, or a count, is listed with file:line. | §2 |
| A5 | A candidate list of `.github` successor records for P2/P3 names each exact record id and its evidence. None are written. | §8 |
| A6 | The report lists exactly which schema constraints become derivable from the selector under P2. | §7 |

## Class definitions (binding for A3)

- **STRUCTURAL.** Constrains shape: type, required field names, envelope `schema` const, field-allowlists, pin equality, non-emptiness. It does not decide which records are members.
- **SELECTION-MEMBERSHIP.** Decides or restates which invariant or contract records are in a projection, or how many. When the same membership is already decided by the profile's selector, the constraint is a duplicate. P2 and P3 may derive it.
- **NORMATIVE.** Encodes canonical law about what may appear: ownership, scope, a forbidden selection, or a referential binding to a named law. It is never weakened. P3 carries it forward unchanged.

## Non-goals

Inherited from the campaign brief:

- No LawIR, no new nodes, no new pattern families, no solver.
- No change to any `.github` record.
- No weakening of a NORMATIVE constraint.
- No compiler code change. That is P2's work.
