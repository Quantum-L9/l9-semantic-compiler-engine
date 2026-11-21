# ADR-0011: Generated request validation, and the boundary of port and adapter generation

- Status: accepted for §1 (compiler-local); §2–§3 are admission requests to `Quantum-L9/.github`
- Date: 2026-11-21
- Authority read: pinned `Quantum-L9/.github@dcd9d009`; re-checked at `.github` main `08b2d07`
  (`binding_catalog.yaml` `l9.binding/python-gate-node@1` and `implementation_ir.schema.yaml`
  unchanged; `port_catalog.yaml` admits 0 ports; no behavior-contract kind admitted)

## Context

The question put to the compiler: from a product's semantic specifications alone, generate its
port interfaces, contract-backed request/response structures, adapter boundaries, Gate integration
and runtime construction. The Content-to-Record specimen (`tests/specimens/content-to-record/`) was
traced through ProductManifest → ImplementationIR → `python-gate-node@1`:

| Obligation | Disposition | Why |
| --- | --- | --- |
| composition root | `generable` | binding map `composition_root: gate_sdk_node_app_factory` |
| 4 ports (GateCreate, Content, Extract, Record) | `unresolved` | binding maps ports to `bound_*_reference`; no `implementation_ref` exists |
| 4 adapters | `unresolved` | binding maps adapters to `bound_adapter_implementation_reference` |
| action `content.to_record.create` | `unresolved` | its inbound port is not bound |

Nothing about this is a compiler defect. The admitted binding says, verbatim:
`port_and_adapter_implementations_are_bound_by_manifest_implementation_ref_and_verified_not_regenerated`
and `behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it`; the
ImplementationIR schema permits `generable` only where `a_behavior_contract_ref_or_a_target_binding_map_that_determines_the_obligation`.
Under that law a port or adapter can only ever be `bound` or `unresolved`, and generating one
would be a silent widening of the binding.

One binding map *does* determine generated behavior and was never lowered:
`action_request_contract: handler_request_validation_against_the_declared_contract`. The IR
carried every action's `request_contract_ref`; the renderer emitted no validation.

## Decision

### 1. Lower `action_request_contract` (compiler-owned, implemented)

- Validation is determined only where the request contract is a target-owned JSON Schema (its own
  `$id`, verified by the target-contract closure) whose every `$ref` resolves inside that verified
  set. Then the validation is the schema's own semantics; nothing is invented.
- Any other contract form refuses the build (`LoweringUnavailable`), naming every action, its
  contract, and the owner. The binding's own rule
  `unresolved_action_contract_..._fails_closed` forbids building without it.
- The composition module embeds the verified schema closure as JSON literals plus a fixed,
  compiler-owned helper. `create_app` re-registers each Gate handler wrapped with
  `functools.wraps`, so the SDK's signature-based dispatch is unchanged. A violation raises
  `RequestContractViolation` (a `ValueError`) before any bound code runs.
- Generated imports stay under ADR-0003 coverage: the product must declare `jsonschema` (and
  `referencing` when a request schema `$ref`s another contract). Nothing is provisioned silently.

Proven: `tests/test_request_contract_validation.py` (lowering decision, the real Content-to-Record
refusal, and the rendered code executed); and, outside the suite, the generated State node served
by the real `constellation-node-sdk` (Gate_SDK `dc4e69c`): a contract-violating signed
`state.create` returns a `failure` packet `error: RequestContractViolation` with the bound handler
never reached; a conforming one passes validation and the real State binding into the service.

**Consequence for State.** Rebuilding `l9-state` requires one owner declaration: `jsonschema` in
`packaging.runtime_dependencies`. The test fixtures model it the way ADR-0010 models State's other
owner declarations.

### 2. Admission request: how a request-contract violation is rendered (open)

The map determines *that* a request is validated. It does not determine *how* a violation reaches
the caller. Today it surfaces through the Gate SDK's failure channel (`error` names the type; the
message is redacted unless `expose_internal_errors`). A product that declares a typed failure for
invalid requests — State's `StateProblem` with `INVALID_REQUEST` — no longer produces it for a
request that violates the contract, because validation now precedes its handler. `.github` must
say which is canonical: transport failure, or the action's declared failure result. Two adjacent
Gate_SDK facts for its owner: `RuntimeValidationError` ("an inbound request fails runtime
validation") is not mapped by `classify_exception` and falls to `internal_error`; and there is no
public pre-dispatch validation hook, which is why the generated code wraps the registry.

### 3. Admission request: what would make ports and adapters generable

For the remaining obligations to become `generable`, `.github` would have to admit, not the
compiler assume:

1. **A target-binding revision** (e.g. `python-gate-node@2`) whose maps give `outbound_port` and
   `inbound_port_implementation` a generated meaning — a typed interface (Python `Protocol`)
   derived from the port's `contract_refs` — and replace the rule
   `port_and_adapter_implementations_are_bound_..._not_regenerated` with the exact split of what is
   generated (interface, boundary, wiring) and what remains bound (provider behavior).
2. **An admitted operation-contract form for ports.** A port's contract today is a domain document
   (`input`/`output`/`rules` lists for Content-to-Record; JSON Schema payload shapes for State),
   neither of which names operations, parameters or results. A generated `Protocol` needs an
   admitted shape that does: operation names, request and result contract refs, and failure
   semantics.
3. **Behavior-contract kinds**, if any action or adapter body is ever to be generated: today none
   is admitted, `SUPPORTED_BEHAVIOR_KINDS` is empty, and every adapter body that calls an external
   provider (content source, extractor, destination) is provider behavior that no semantic
   specification in either specimen describes.

Content-to-Record would additionally need its own domain contracts expressed in an admitted form
(today they are a custom `l9.content-to-record.domain-contracts/v1` YAML whose field `rule`s are
prose identifiers, not executable constraints); that is the product owner's change.

## Consequences

- Compiler: one new generic lowering; no product-specific branch; refusals name their owner.
- Every node product whose request contracts are JSON Schema must declare `jsonschema`.
- Port, adapter and behavior generation stay `unresolved` until `.github` admits §3.
