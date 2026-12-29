# ADR-0030: The HTTP service binding and ImplementationIR v4

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-29. Closes SCE-FPR-B07.

## Context

- `l9.binding/python-http-service@1` is admitted since Foundation v3.66.0. Nothing here lowered it, so no product of kind
  `service` could be built.
- It consumes ImplementationIR v4: v3 with the authentication contracts, the runtime identity and adapter compositions.
- Two sections a service states never reached the ProductManifest: `security` and `runtime`. The sign-in contract was lost
  before Stage 14.

## Decision

1. **A service is the behavior package of a dependency with another side.** `passes/python_dependency.py` emits both. A
   `PackageHost` replaces what the binding changes: admission, the modules around the behavior, and what stays open.
   `passes/python_http_service.py` is the one host.
2. **Three generated modules, one fixed one.** `http_service` holds the tables and `create_app`. `asgi` holds `build_app`.
   `http_service_runtime` is the ASGI application, copied byte for byte from `resources/`. It uses the standard library only.
3. **The construction graph is the existing `node_runtime` declaration.** The binding needs "the objects the RepositorySpec
   declares" and the RepositorySpec has one form for them. Without it the entrypoint is an unresolved realization.
4. **A route is refused, not warned about.** A surface whose behavior does not ask the authentication port first refuses the
   package. The compiler checks the shape of that boundary. It does not judge the port or the contract, and the record
   lists both as open.
5. **Only a kind that requires an authentication contract carries `security` and `runtime` in its manifest.** That is
   `service`, under a lock whose revision has v4. Every other product and every older replay keeps its manifest.
6. **A consequential operation may be a public surface under v4.** A service has no interface action. Any other name is still
   refused. Versions before v4 are unchanged.
7. **A binding that is chosen only by its name can be the only one of its kind.** The product's name for it is enough; a
   service that names none is still refused.
8. **Adapter compositions stay refused** (`require_no_composition`). The v4 rules about them hold by there being none.

## Not here

- A generated outbound adapter (SCE-FPR-B16).
- A conformance closure of a service (SCE-FPR-B19, SCE-FPR-B20), its image and its deployment files.

## Consequences

- A generated entrypoint without a required environment variable no longer holds an empty check, which strict type checking
  refuses. This also changes the entrypoint of a node that declares none.
- Two answers are stricter than the Foundation's hand-written reading: `NaN` is no JSON (400) and two content types name no
  media type (415). `tests/test_http_service_runtime.py` compares all others.
