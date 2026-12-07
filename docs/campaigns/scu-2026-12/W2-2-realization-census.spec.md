# W2-2: realization-hierarchy census for Cog W2 — lane spec

- **Campaign:** `scu-2026-12`
- **Lane:** W2-2, docs only.
- **Operator decision:** D18 = B (2026-12-07): realize Cog W2 compiler-first from its semantic specifications. The legacy implementation is not ported.
- **Deliverable:** [`W2-2-realization-census.md`](W2-2-realization-census.md)

## Subject

The Cog W2 inputs, `docs/evidence/cog-rebirth-01/pack-v0.4/semantic-source/`:
- `product-topology.yaml`, sha256 `ad01c86c…531d`;
- `repository-spec.yaml`, sha256 `23a408eb…2833`;
- `workflow-spec.yaml`, sha256 `71b294d6…b5b9`.

The census also draws on the W2 run records (`docs/evidence/cog-rebirth-01/W2/`, `W2-NATIVE-COMPILE.md`, `UNKNOWNS.md`).

`Quantum-L9/l9-cognitive-runtime@50621935` is a read-only comparative witness only.

## Classes (the operator's hierarchy, applied in order)

1. **GENERATED:** what the existing qualified compiler passes, profiles, patterns, derivations and bindings would compile from sufficiently expressed inputs. Cite the pass and symbol.
2. **BOUND:** existing qualified capabilities that discharge the behavior. Cite the binding or capability record.
3. **REUSABLE GAP:** a sufficiently expressed obligation the compiler cannot yet realize. Name the exact compiler or binding gap, its owner (compiler or `.github`), and the other products it would benefit.
4. **PRODUCT-OWNED RESIDUAL:** irreducibly Cog-specific. Name the behavior contract clause it implements.
5. **UNRESOLVED:** underspecified behavior. Name the smallest missing semantic decision and its owner.

Each item gets exactly one class: the first class in the order above that the evidence supports.

A GENERATED item whose inputs are currently blocked keeps its class, and the blocking UNRESOLVED decision is named beside it.

## Acceptance criteria

1. Every W01–W14 obligation, and every artifact the W2 RepositorySpec declares, appears exactly once with a class and a citation. The `src/` and `tests/` roots are broken down into the artifacts that W2 and W01–W14 require.
2. Each REUSABLE GAP names the compiler or binding symbol or record, and its owner.
3. Each UNRESOLVED item names the smallest missing decision and its owner.
4. The baseline is measured: counts per class, plus a residual manual-engineering estimate with its method.
5. Compiler runs are recorded with their exact commands, exit codes and refusals. Each run is made twice, to show it is deterministic.

## Settled architecture (held, not re-decided)

- ProductKind `dependency`, archetype `l9.dependency-archetype/semantic-subsystem@1`.
- A pure, deterministic cognitive-demand core.
- No Node, Gate, hosted runtime, database, transport or LLM in the core.
- No competing compiler, resolver, registry, context service or orchestration.

## Constraints

- No code change and no legacy port.
- No creation of `l9-cognitive-runtime-next`, and no admission claim.
- No invented semantics and no hand-written implementation.
- `.github` is read only from the authority checkout at the admitted pin `95015fcb19fa5125073d38b1f706088676853598`.
- The donor is read at `50621935a3b745c52313f443fd802212b6a5daa9` for comparison only.
- A counterfactual probe input is labelled as a probe. It is never presented as a Cog input or as a decision.

## Write paths

- `docs/campaigns/scu-2026-12/W2-2-realization-census.md`
- `docs/campaigns/scu-2026-12/W2-2-realization-census.spec.md`
