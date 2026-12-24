# ADR-0017: Pattern obligations and provider compatibility in the product build

## Status

Proposed. Source: campaign SCE-BEHAVIORAL-REALIZATION-01, lane C3, 2026-12-23. Builds on
[ADR-0012](0012-authority-pin-v3.62.0-and-admitted-implementation-ir-v2.md) and
[ADR-0015](0015-stage-profile-and-first-pinned-authority-activation.md). The topology inputs it
reads behind a gate are a Foundation candidate (v3.66.0, `Quantum-L9/.github` ADR-056), not admitted.

## Context

- `l9.schema/port-obligation-ir@1` has been admitted since v3.55.0. The deriver still emitted a
  compiler-local shape behind a pending-admission gate, and no build called it.
- An obligation was joined to a binding by comparing normalized strings. Equal strings say nothing
  about which port or adapter carries an obligation, and almost everything stayed unresolved.
- The provider evaluator was complete and never received an input (BLK-1): no admitted product field
  carries a port's required capabilities, the deployment profile or the server version.

## Decision

1. **The deriver emits the admitted document.** It carries only what the schema declares.
   Applicability and per-operator state go to a separate report. The old gate token is accepted and
   changes nothing, as `product_authored_source` does for its own admitted class. A lock at
   `88f6f96c` replays, because both inputs and the schema have the same bytes there.
2. **Every product build derives the obligations of its selected patterns once.** The result is
   `ProductBuild.pattern_obligations`: the IR, what is placed, and every other obligation as a typed
   residual. It is evidence. It never blocks a build, and no stage claims to have validated the IR:
   Foundation RC-035 keeps its solver UNKNOWN. A field an operator reads (`structure`, `guarantees`,
   `architecture_obligations`, `forbidden`) that a selected pattern does not declare is listed in the
   IR's `unresolved`. This replaces the scu-2026-12 A3 rule that only an absent `forbidden` is listed.
3. **Placement comes only from a declared role.** `pattern_role_refs` puts an obligation in
   ImplementationIR `conformance[]` with the declaring port or adapter in `applies_to`. The token
   join stays as a diagnostic of the `pattern-port-obligations` command, and no build path reads it.
   What the topology alone decides about a role is refused with any lock. A well-formed role that
   cannot be judged, because the lock lacks the derivation group or the derivation failed, leaves the
   product unresolved: `pattern_role_refs_undecided:<reason>`.
4. **The candidate fields are read only behind their own gate**,
   `l9.semantic-compiler.gate/topology-provider-inputs-pending-foundation-admission@1`, from
   `product_topology.schema.yaml` at an explicit candidate revision. The compiler binds each part of
   that schema it reads by semantic digest (`IMPLEMENTED_PARTS`): the provider and role blocks, their
   entry shapes and the properties they use. A part with another text, a missing part, or a new block
   or property that mentions these inputs is refused by name. The rest of the file is not read, so an
   unrelated addition never refuses a candidate. Without the gate the fields are descriptive. An
   ImplementationIR lowered from them carries the pending-admission label, so every admitted consumer
   refuses it. A ProductManifest carries the same label when its unresolved set names a decision made
   from them.
5. **Stage 11 aggregates one judgement per provider entry and port.** An invalid declaration is
   `invalid`, one incompatible entry is `fail`, one unresolved entry or unjudged port is `unknown`,
   and only every entry compatible is `pass`. An entry with an invalid input carries no compatibility
   result; it names its refusals under `invalid`. A provider entry with none of the inputs, or an
   adapter that names a provider and has no entry, was not judged: it is listed under `unjudged` and
   keeps the stage `unknown`, whatever else was judged. `fail` and `invalid` block through the mandatory-stage
   rule that already exists. An invalid declaration is also named `topology_input:<code>:<where>`, and
   an incompatible entry `provider_incompatible:<adapter>:<port>`, so both keep the product unresolved
   even when the lock carries no stage profile. Provider inputs that no catalog could judge do too, as
   `provider_inputs_undecided:<catalog>:<problem>`.
6. **A product with no provider is `not_applicable` in the record and `unknown` in the stage.** The
   stage result domain has no other value for it, and nothing was validated. It never blocks.

7. **A product lock carries the derivation catalogs, optionally.** `architecture_patterns.yaml`,
   `derivation_profiles.yaml` and `port_obligation_ir.schema.yaml` form one group of
   `_OPTIONAL_LOCK_CATALOG_GROUPS` (ADR-0015, decision 2). `product-lock` always writes all three;
   `verify_product_lock` checks them like any applicable catalog and refuses a part of the group. A lock
   without the group stays valid. Its build derives nothing and names the catalog the lock does not pin.
   A member the lock names must load, also where no authority store is given: one that does not leaves
   the build unresolved, `pattern_derivation:<catalog>:<problem>`. The compiler's own locks at pins
   older than the derivation keep the replay they had.
8. **A field the candidate does not list is recorded, not refused.** `entry_shapes.purpose` permits it
   and says that it never makes anything resolve. A misspelt input is such a field. The provider record
   names, under `descriptive_fields`, every one in the sections `ports`, `adapters`, `bindings`,
   `providers` and `runtime`, and in each port, adapter and provider binding entry. It does not cover
   other sections, such as `architecture`, or the entries of the two provider lists.
   A listed field, section or list of another shape is not such a field: under the gate the build refuses
   it as `INVALID_SPEC` with its path, before anything reads the topology. So are a blank provider name
   and a mapping key stated twice. Absent stays absent, and so does null where the build itself reads it.
9. **`3` and `3.0` are one version line.** The declared version and a receipt's version reach the
   admitted evaluator with the trailing zero components that the binding's range writes out. The
   evaluator does not change. The published candidate text does not decide this.

## What a consumer sees

| Where | Default | With the gate |
| --- | --- | --- |
| `ProductBuild.pattern_obligations` | IR and residuals | also placements and the label, only when a role is declared |
| `ProductBuild.provider_compatibility` | empty | per-entry record |
| Stage 11 verdict | `unknown`, BLK-1 | the aggregate, with the record as evidence |
| `product-build` report | unchanged | provider record, Stage 11 receipt fields, placement summary |
| ProductManifest | unchanged | unchanged, unless it names a refusal, an undecided role or a decided incompatibility; then it also carries the label |
| ImplementationIR and receipt | unchanged | placements and the label, only when a field is declared |

`product-build --pattern-obligations-out <file>` writes the obligation record. Nothing writes it by
default.

## Considered and not done

- **Adding the residuals to `implementation-residuals.yaml`.** Every admitted Dependency selects
  `l9.pattern/dependency-package@1`, so every dependency's residuals document would gain entries and a
  new digest. Its package manifest and package compilation receipt bind that digest and would move too.
  Another campaign holds those files frozen, so the choice is the operator's. Until then the residuals
  are on `ProductBuild` and in the `--pattern-obligations-out` file.
- **Reporting Stage 11 as `pass` for a provider-free product.** Nothing is validated, so it would be a
  vacuous pass.
- **Deriving an edge's placement from its two roles.** An edge stays a residual that says so. No
  consumer needs the derived form yet.

## Consequences

- With the fields admitted, the gate and the digest table go: the resolver, Stage 11 and the lowering
  stay.
- A rewording of a bound part is refused until someone reads it and records the new digest. That is
  the price of not guessing that a new text means the same.
- A regenerated product lock gains three entries and three files. Nothing else a Node or a Dependency
  emits changes with it. A compiler older than this one refuses such a lock (`source_not_applicable`).
- A runtime receipt must name the declared server version exactly. A declared `9.0` ignores a receipt
  for `9.0.4` (D2-EVAL-09, owned by the Foundation).
