# ADR-0012: Port interfaces generated from port-interface declaration contracts

- Status: candidate (compiler-local capability); §3 is an admission request to `Quantum-L9/.github`
- Date: 2026-11-21
- Extends: ADR-0011 §3 (what would make ports generable)

## Context

ADR-0011 found that no port can be generated under `l9.binding/python-gate-node@1`, and that
Content-to-Record's port contracts name inputs and outputs but no operations. Looking for an
authored form that *does* determine a port, State already has one: each of its port contracts
(`urn:l9:state:contract:*Port:*`) is a JSON Schema whose properties fix, by `const`, the port it
describes and every method of it — name, `call_kind`, parameters (`name`, `annotation`, `kind`,
optional `default`) and `returns`. Its own description: "a normalized declaration of the
State-owned in-process Python Protocol".

## Decision

### 1. A generic pass renders such a declaration as a `typing.Protocol`

`passes/port_interfaces.py` recognizes a declaration by shape, validates every element (identifiers,
call kind, parameter kind order, literal defaults, single declaration per port, declared port equals
the topology port, required methods equal declared methods), and renders through `ast`:

- no implementation, adapter or behavior is produced;
- an annotation name no contract defines becomes an explicit `Name = Any` alias and is reported as
  `unresolved_annotation_names`; no import is ever guessed, and a dotted annotation (a module the
  contract does not bind) refuses;
- a port whose contracts carry no declaration (an action-routed inbound port) is reported, never
  given an invented interface.

`l9-semantic-compiler port-interfaces --topology … --repository-spec … --output-dir …` writes
`ports.py` and `port-interfaces.yaml` (evidence, `authority_status: candidate_not_admitted`).
Contracts are read only through the verified target-contract closure.

### 2. Proof

State `711da68`: the generated Protocols equal the authored `src/l9_state/ports.py` of that
revision, 20 of 20 methods, signature for signature (positional-only status, names, annotations,
defaults, keyword-only markers, returns), read independently through `ast`. The module passes
`mypy --strict` and `ruff`, and is byte-deterministic. Content-to-Record: none of its four ports
has a declaration, so none is generated.

### 3. Admission request to `Quantum-L9/.github`

The capability stays candidate and node-build does not consume it until `.github` admits:

1. **The declaration form** as the canonical port-operation contract shape (port ref, methods,
   call kind, parameters, returns), with the rule that an annotation is a type name whose own
   contract must be declared for it to be more than `Any`.
2. **A binding revision** (e.g. `python-gate-node@2`) mapping `outbound_port` to
   `generated_protocol_from_port_interface_declaration` and replacing
   `port_and_adapter_implementations_are_bound_..._not_regenerated` with: port *interfaces* are
   generated from declarations; port and adapter *implementations* stay bound.

### 4. Content-to-Record

Its owner must declare its port operations. A draft in this form was produced for review (not
committed): RecordPort's four method names are authored (its contract's `operations`); every
parameter, type and the `async` call kind, and ContentPort's and ExtractPort's single method names,
are draft assumptions. From that draft the same pass generates `ContentPort`, `ExtractPort` and
`RecordPort` with no product-specific code.

## Consequences

- Ports become generable from authored semantics wherever a product declares them; State already
  does.
- Generated ports are interfaces only: the node still needs bound implementations (adapters, the
  core service) to build, which this campaign keeps out of scope.
