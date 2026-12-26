# ADR-0021: Authority pin at Semantic Foundation v3.63.0, and generated behavior without a gate

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-25. It ends the pending admission that
ADR-0017 (pattern roles, provider inputs), [ADR-0018](0018-enforcing-json-schema.md),
[ADR-0019](0019-generated-behavior-for-gate-nodes.md) and
[ADR-0020](0020-generated-behavior-for-dependency-packages.md) wait for. Their other decisions stand.

## Context

- The compiler could generate behavior and enforcing schemas only from an unadmitted revision, under a gate.
  Everything built that way was labelled, and no admitted consumer read it.
- `.github` #461 (v3.63.0) admits all of it as one subject. The owner's record is issue comment 8077498683;
  the packet says `admit`; the merge `1a98aa83` holds the signed `semantics/` tree `df4fd546`.

## Decision

1. **The pin moves to `1a98aa83a5c71492ea8a5746ebea63de0495783b`.** `218057b0` (v3.62.0) becomes a historical
   replay with its own bytes of the three catalogs that change. Older replays share two of them. Evidence:
   [PIN-MOVE.md](../evidence/authority-pin-v3.63.0/PIN-MOVE.md).
2. **A target binding that maps generated behavior brings its contracts from the product's lock**, at the lock's
   own revision: `l9.schema/behavior-contract@1`, and `l9.schema/implementation-ir@3` where the binding consumes
   it. A lock without them is refused with `UNRESOLVED_REFERENCE` and never lowered from another contract.
3. **Only a product that uses them locks them.** A derived lock gains these sources when the product names such a
   binding or declares a behavior contract. Every other derived lock keeps the sources it had.
4. **The `@2` bindings are still chosen only by name**, as they say themselves. A product that names nothing, or
   `@1`, builds as before.
5. **Provider inputs and pattern roles are read when the product declares one.** A provider that cannot do what
   its port requires now blocks the product. This changes the result of a product that declares such a field and
   locks v3.63.0; at an earlier lock the field stays descriptive.
6. **`compile --authority-root` compiles an enforcing JSON Schema** from the pinned catalogs, byte-verified. It
   cannot be combined with the gate.
7. **The gates stay** for a revision the compiler does not pin, as ADR-0012 decided for ImplementationIR v2.
   What they produce is still labelled, and no admitted consumer reads it.

## Consequences

- Existing products do not change. Between the two pins, only the revision, the re-vendored catalogs' digests
  and the digests derived from them differ in a Node closure, its ImplementationIR and its manifest.
- A lock at v3.62.0 replays byte-identically. To generate behavior, a product derives its lock again.
- A behavior contract named under `python-gate-node@1` still reads "behavior-contract coordinate kind is not
  admitted". The kind is admitted now; that binding maps none. The text stays because it is part of the emitted
  ImplementationIR, and a changed text would change the output of every replay.
- `package-build --authority-root` and `product-build --authority-root` verify a lock against the current pin only,
  as at every earlier move. A product that uses them derives its lock again.
