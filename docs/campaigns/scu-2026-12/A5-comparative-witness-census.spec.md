# A5 — Comparative witness census: lane spec

- Campaign: `scu-2026-12` (Semantic Capital Utilization)
- Lane: A5, docs-only, read-only witnesses (operator decision D5)
- Deliverable: [`A5-comparative-witness-census.md`](A5-comparative-witness-census.md)
- Consumer: lane A3, which implements `l9.derivation/pattern-to-port-obligations@1`
  (operators `structural_requirement`, `capability_requirement`, `forbidden_surface`,
  producing `port_obligation_ir`)

## Objective

Write down the topology that the generic pattern-derivation mechanism must
consume for two independently owned witness subjects:

| Witness | Repository | Mode |
|---|---|---|
| W-STATE | `Quantum-L9/l9-state` | read-only |
| W-COG | `Quantum-L9/l9-cognitive-runtime` | read-only |

Express each one as comparative witness inputs (pattern selection, observed
topology, expected obligations) in a form A3 can turn into test fixtures. Name
everything that would force a product-specific branch.

## Acceptance criteria

1. Each repository is recorded with the exact commit SHA that was read.
2. For each repository, the observed topology (components, ports/surfaces,
   dependency edges) is listed with `file:line` citations.
3. For each repository, the candidate selected patterns and the expected port
   obligations per operator (`structural_requirement`, `capability_requirement`,
   `forbidden_surface`) are tabulated with the pattern record id each one
   derives from.
4. Every element that would need product-specific handling is listed
   explicitly, or the census states with evidence that none exists.

## Constraints

- No writes to `Quantum-L9/l9-state`, `Quantum-L9/l9-cognitive-runtime` or
  `Quantum-L9/.github`. The `.github` authority is read from the pinned
  authority checkout only.
- The census makes no admission, selection or authority claim. Expected
  obligations are derivation consequences of the pinned canonical pattern
  records. They are not new law, and they do not admit either witness.
- Missing or non-uniform canonical inputs stay `UNRESOLVED` (L9-UNKNOWN-001).
  They are never turned into an empty pass.
- A `.github` successor that the analysis shows is needed is raised as a
  CTO-QUESTION that names the exact record. It is never written here.

## Write paths

- `docs/campaigns/scu-2026-12/A5-comparative-witness-census.md`
- `docs/campaigns/scu-2026-12/A5-comparative-witness-census.spec.md`
