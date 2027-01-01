# ADR-0032: The conformance closure of a service

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-29. Closes SCE-FPR-B19 and SCE-FPR-B20.

## Context

- l9-conformance reads `l9.conformance-closure/v3` for `subject.kind` `dependency` and `service` (its ADR-003).
- `birth-closure` wrote it for a dependency only and refused the service binding by name.
- It read every inbound adapter of a non-Node as Gate exposure. A service operates its own endpoint.

## Decision

1. **A service takes the path of a dependency.** Same subject, package, consumed packages and `local-call/v2` table. The kind
   in the closure is the product's own.
2. **A service has no other suite.** Without declared cases it is refused for the missing document. It never falls back to
   the driver suite of a Node.
3. **A case calls a function of the product**, which supplies the reference ports. The generated behavior needs ports, and a
   table of plain calls cannot give any.
4. **Gate exposure is read from the kind.** An inbound adapter of a service is its endpoint. A Gate transport contract or a
   `gate_action` entry mode is exposure for every kind but a Node.
5. **The documents name the entrypoint**, or say that it is open.
6. **`--birth-ready` stays undefined for a service.** Its image, deployment files and runtime evidence have no writer here.
   Superseded by ADR-0044: the mode lists what the admitted rules ask of a service, and stays refused.

## Not here

- A `local-witness/v1` suite. No declaration names a product's witness module and registry (SCE-FPR-B23), so none is guessed.
  ADR-0034 adds the declaration.

## Consequences

- The runner executes a synthetic composed service and refuses it with a changed package
  (`tests/test_service_closure.py`). Its receipt evidences behavior with reference ports, never a provider.
- Advertising-Bot's service gets no closure yet: it declares no cases, and its witnesses are a module.
