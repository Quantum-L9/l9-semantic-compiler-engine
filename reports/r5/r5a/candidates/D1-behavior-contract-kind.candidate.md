# CANDIDATE: D1 — behavior-contract coordinate kind

> **Status: CANDIDATE. NOT ADMITTED. No authority.**
> This is a reviewable admission candidate prepared under contract L9-SCE-R5-AB-001 §8.
> The canonical owner is `Quantum-L9/.github`. This compiler does not consume this file: `ImplementationAuthority.behavior_contracts` and `python_node.SUPPORTED_BEHAVIOR_KINDS` stay empty until the owner admits a kind and a target binding maps it.
> Do not copy this file into `semantics/`, `authority/admitted/` or any lock. Admission belongs to the owner, through `l9-projection-admission`. Operator decision D8 (choice of second product) is still open; see `reports/end-session/session-handoff/2026-11-08-pr31-*.md` L37.

## 1. Identity and owner

| Field | Proposed value |
|---|---|
| Coordinate kind | `l9.behavior-contract/<owner-scoped-id>@<n>`. Content is owned by the product. The kind itself is global. |
| Content schema | `l9.schema/behavior-contract@1` (`l9.schema-definition/v1`). Owner: `Quantum-L9/.github`. |
| Kind owner | `Quantum-L9/.github`. It owns the kind, the content schema, the admission decision-record form and the digest procedure. |
| Content owner | The product's semantic owner. For State that is `l9-state`; see `../sufficiency_and_irreducibility.md` C1, C2, C9. |
| Listed in | `generic_compiler_manifest.yaml#requires.artifact_schemas`, following the ADR-027 mechanism. |
| Consumers | Stage 14 `ImplementationAuthority.behavior_contracts` (resolution and digest) and a target binding map that lowers it. Neither consumes it until both are admitted. |

## 2. Purpose and scope

The kind determines the behavior of one interface action completely enough that a target binding can lower it without guessing. The action's behavior is: typed request → ordered guards → declared effects inside a declared atomic unit → outcome-to-result mapping.

Out of scope:
- product algorithms that cannot be expressed through declared port operations
- provider transaction semantics (that is D2)
- transport, authentication, routing and idempotency engines (owned by Gate and the chassis)

## 3. Structural schema (sketch; the exact grammar is an owner decision)

```yaml
schema: l9.behavior-contract/v1
action_ref: semantic_ref                   # exactly one manifest interfaces.actions[].id
request_contract_ref: semantic_ref         # = manifest action contract_ref
result_contract_ref: semantic_ref          # = manifest action result_contract_ref
inputs:                                    # names bound from the request or from declared port reads
  - {name: identifier, from: request_field | port_read, ref: semantic_ref}
guards:                                    # ordered; the first failing guard decides the outcome
  - {predicate: predicate_expr, outcome: outcome_ref, reason_code: semantic_ref}
atomic_unit:                               # one declared commit boundary, or none for reads
  port_ref: semantic_ref                   # an outbound port whose required capabilities include atomic multi-record commit
  effects:                                 # declared port operations only; nothing outside them may be written
    - {operation: semantic_ref, arguments: {name: value_expr}}
idempotency: {binding: gate_runtime | none, key: [identifier], digest_projection: [identifier]}
outcomes:                                  # complete mapping to the result contract; no implicit outcome
  - {outcome_ref: semantic_ref, durable: boolean, result: {field: value_expr}}
failure:
  ambiguous_commit: {outcome_ref: semantic_ref, reconcile_via: port_read_ref}
```

`predicate_expr` and `value_expr` form a closed, side-effect-free expression vocabulary: comparisons, boolean connectives, field access over declared inputs, and arithmetic over integers. They must not contain product terms such as revision, fence or journal; those are only names of declared inputs. An expression that cannot be evaluated by that vocabulary leaves the contract `unresolved`.

## 4. Deterministic operational meaning

1. Validate the request against `request_contract_ref`. On failure, use the declared invalid-request outcome.
2. Bind `inputs`. Each port read is one declared port operation.
3. Evaluate `guards` in order. The first false predicate selects its `outcome` and `reason_code`.
4. If no guard fails, apply all `effects` inside `atomic_unit`, as one commit or none.
5. Map the selected outcome to `result_contract_ref` through `outcomes`. Every outcome is mapped exactly once.
6. A commit whose outcome is unknown selects `failure.ambiguous_commit`. It is never collapsed into success or failure without the declared reconciliation (`error_taxonomy.yaml` `unknown_outcome`).

## 5. Rules (each needs a validator and a falsifying negative control)

- B1: `action_ref`, `request_contract_ref` and `result_contract_ref` equal the manifest action exactly.
- B2: every `effects[].operation` is an operation of `atomic_unit.port_ref`, and every port is a declared required port.
- B3: there is no effect outside `atomic_unit`, and a read action declares no `atomic_unit`.
- B4: `outcomes` cover every guard outcome, the success outcome and the ambiguous outcome. Nothing is implicit.
- B5: a consequential action declares `idempotency.binding: gate_runtime`.
- B6: the expression vocabulary is closed. An unknown operator gives `unresolved`.
- B7: the digest is `sha256(JCS(content))`. A changed digest under the same ref makes `implementation_ir` and its target artifacts stale (`semantic_dependency_model.yaml` `implementation_ir`).
- B8: an atomic unit is realizable only if the bound provider's admitted capabilities satisfy the port's required capabilities. Today this is `incompatible_until_resolved`; see D2.

## 6. Examples

- **Positive (generic):** a `fixture.admit` action. The guards are "candidate digest equals declared digest", which gives `REJECTED`, and "authority evidence present", which gives `UNRESOLVED`. The effect is to append one decision record. Outcomes map to the `fixture_admission` result domain.
- **Negative:**
  - an effect that writes to a port that is not declared (B2)
  - a guard outcome with no result mapping (B4)
  - a consequential action without `gate_runtime` idempotency (B5)
  - an expression calling an undeclared function (B6)

## 7. Second-Node discriminating example

The fixture-admission Node above needs none of State's revision, claim, fence, journal or cursor concepts. The schema expresses it without any State-specific construct. This is a **constructed** example. No real second Node was examined, so its existence is Unknown and depends on D8.

## 8. Explicit Unknowns

- The exact expression grammar and its evaluator semantics.
- Whether cursor or HMAC operations are value expressions or must be declared port operations. Today State's cursor codec has no admitted representation (C4).
- The admission decision-record form and its digest procedure.
- The target binding map key that will lower this kind, which needs a successor to `l9.binding/python-gate-node@1`, since @1 declares no behavior map.
- Whether `atomic_unit` needs nested or multiple units. State has four unit families (C2), but each action uses one.

## 9. Irreducibility (contract §7.1)

| Q | Answer |
|---|---|
| Representation tested | Workflow calculus (compiler-local candidate, absent from `.github@dcd9d009`), ImplementationIR `behavior_contract_ref`, IR catalog, the `python-gate-node@1` maps, `contracts.yaml` token lists, JSON Schema and architecture patterns. See `../sufficiency_and_irreducibility.md` §1 R1–R11. |
| Why insufficient | They reference behavior, shape it, or state its law. None determines guard order, effect sets, atomic units or outcome mapping. ADR-027 records that every `behavior_contract_ref` stays unresolved until a kind is admitted. |
| Information lost | Action behavior can never be `generable`. The behavior-digest invalidation edge never fires. |
| Owner | `Quantum-L9/.github` owns the kind and schema. Content owners write the instances. |
| Second materially different Node | §7; constructed. |
| Scope | Irreducible for **generable** behavior only. **Not** needed for `bound` realization. |
