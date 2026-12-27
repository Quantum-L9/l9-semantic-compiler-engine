# The smallest plan for a hosted Service

Semantic Foundation v3.64.0 admits kind `service`, and the compiler enforces what it requires
([ADR-0022](../../adr/0022-authority-pin-v3.64.0-and-service-kind.md)). It admits no target binding for it, so nothing is
generated and the compiler adds none of its own.

## What already holds

- Gate is chosen by the selected binding, not by the compiler. The Node lowering refuses a binding without Gate
  transport before it reads the product, the package lowering refuses a binding that owns the process, and a kind
  without a binding is refused without an offer of the Gate one
  ([test](../../../tests/test_binding_without_gate_transport.py), with a synthetic kind).
- Whether a product needs the constellation boundary comes from the admitted kind catalog.
- The service's decisions compile as a dependency package, and the service compiles against that package
  ([ADR-0023](../../adr/0023-compiled-packages-as-inputs.md)). The compiled package of the core needs no change when the
  binding comes.

## Missing semantics (Quantum-L9/.github)

1. Done in v3.64.0: the kind, its archetype and its law.
2. One target binding for it: technology, server entrypoint, how a public surface becomes an HTTP route, health and
   readiness, how the host's store and clock are injected. It names its own `ImplementationIR` contract.
3. Its birth class, repository role and CI consumer kind. l9-ci-core accepts only `node` and `dependency` today.

## Compiler work, after 2 and 3 are admitted

| Work | Reuses | Place |
|---|---|---|
| A third lowering, for the new binding | Composition root, entrypoint and port injection of the Node lowering, without the SDK import | `passes/python_node.py` |
| An inbound adapter of a non-Node stops counting as Gate exposure when its kind may host | The check itself; only its adapter rule changes | `product/birth_closure.py:305` |
| Birth files by binding: no Gate registration, no signing variables | The birth package | `passes/node_birth.py:712`, `passes/birth_ready.py:73` |
| The image carries the server from the new binding, not from the Gate SDK | The generated Dockerfile and locked install | `passes/node_deploy.py:564` |
| Role, birth class, CI kind and cited binding | The four lookups that refuse an unknown kind today | `passes/node_birth.py`, `passes/birth_requirements.py`, `passes/node_docs.py` |

They wait on purpose: each needs a name that only the admission gives. Until then every one of them refuses.

## Conformance work (Quantum-L9/l9-conformance)

A closure for a hosted subject. Version 2 runs a dependency in process, and version 1 runs a Node through the SDK.

## Product work (Advertising-Bot)

1. Write the contract by which a caller proves who it is, and name the paths open without it (B14).
2. Write the real adapters of five ports (B08). [host-duties.yaml](host-duties.yaml) names what exists for each duty.
   The ledger decides the store: it needs one transaction over settings, commitments and reservation.

The nearest existing structure is l9-feedback-gateway: a hosted Python product with sign-in, durable claims and an
l9-deploy profile, and without Gate. l9-observability-core gives the event contracts and no exporter. l9-state is a
Gate Node whose client needs the Gate SDK, so using it makes the service a Gate consumer.

## Order

The binding is next. The compiler's work and the
conformance closure can be prepared side by side behind the candidate gate, as the @2 bindings were.
