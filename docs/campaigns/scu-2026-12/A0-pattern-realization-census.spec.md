# A0 — Pattern realization census: specification

Campaign: `scu-2026-12` (Semantic Capital Utilization). Lane: A0. Kind: read-only analysis. The deliverable is
[`A0-pattern-realization-census.md`](A0-pattern-realization-census.md).

This spec is the CTO's lane brief restated as acceptance criteria. It adds no criterion of its own.

## Pinned inputs

| Input | Coordinate |
|---|---|
| Authority | `Quantum-L9/.github` `main` @ `7ed3ac561c24443b4d687511beab8be940ef527f` |
| Pattern catalog | `semantics/architecture_patterns.yaml`, blob `34514b74f464b52133ce2d58c33416a9bf967c5d`, sha256 `c4adbeff6e953404aaafe275a13a387e9fdd0d9bd8dbe3adfa46af88cfe2a323` |
| Compiler | `Quantum-L9/l9-semantic-compiler-engine` `main` @ `08e7f3422d4ab6a21e56cec21bea1d61cf84b325` (v0.19.0) |
| Campaign context | `Quantum-L9/.github` PR #308 head `271e7d84d8f8c2c2a42907edc01894e5ca77bb02` (read only) |

## Acceptance criteria

1. **Coverage.** Every pattern id in `architecture_patterns.yaml` at the pinned `.github` revision appears exactly
   once in the census table, and the table records that revision SHA.
2. **Seven stages.** Each row records all seven chain stages — selection, applicability, composition, derivation,
   realization, verification, consumption — as `PRESENT`, `MISSING` or `PARTIAL`. Every `PRESENT` or `PARTIAL`
   cell carries a `file:line` or record-id citation.
3. **First missing connection.** For each high-value pattern, the first missing connection is named concretely,
   by record id or compiler symbol, and classified `STRUCTURAL`, `SELECTION-MEMBERSHIP` or `NORMATIVE`.
4. **Issue verdicts.** Live or not-live verdicts for (a) the `reference-model-conformance@1` mixed edge-target
   representation and (b) the vocabulary projection resource limit, each with a reproducing command or citation,
   at current compiler `main` and current `.github` `main`.
5. **Ranking.** Patterns are ranked by realization value, and the patterns that feed A3
   (`l9.derivation/pattern-to-port-obligations@1`) and A5 (State topology and Cog dependency topology witnesses)
   are named.

## Constraints

- Read-only with respect to `Quantum-L9/.github`: no write, branch or push there. A needed `.github` successor is
  reported as a CTO-QUESTION naming the exact record and evidence.
- No compiler source change in this lane. The only writes are the two files under `docs/campaigns/scu-2026-12/`.
- Unknowns stay explicit (`L9-UNKNOWN-001`). A cell is `PRESENT` only when both the authority record and a
  compiler connection that executes it are cited.
- Non-goals from the lane brief apply: no LawIR, no new Nodes, no new pattern families, no pattern-ID-specific
  templates, no weakening of any normative constraint.
