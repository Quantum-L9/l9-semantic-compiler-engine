# ADR-0023: A product compiles against the compiled package of another

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-26.

## Context

- A compiled package was a dead end. `package-build` wrote a manifest that says which capabilities, contracts and
  behaviors a package exports, and no command read it.
- A product that needs another one says so in fields the topology already has: `relationships.products` and
  `capabilities.requires`. The compiler checked that they are lists. Whether a provider existed, offered the
  contract or had changed since was found out by hand.
- The witness is Advertising-Bot. Its service was built and tested against its decision core by a script that knew
  both paths. Nothing in the service's receipt named the core.

## Decision

1. **`product-build` and `package-build` take `--consumed-package <dir>`**, once for each package: a directory
   `package-build` wrote.
2. **The package is verified, then resolved against what the consumer declares.** Every row must hold, or the build is
   refused and the diagnostics name the problem.

   | The consumer declares | The provider's manifest must state |
   |---|---|
   | `relationships.products[].product_ref` | `product_ref` |
   | `relationships.products[].relation` | nothing: one entry of that product must be other than `invoke` and `provide_to`, which are no local use (2026-12-31) |
   | `capabilities.requires[].capability_ref` | a public surface of that capability |
   | `capabilities.requires[].contract_refs` | a surface under each of those contracts |
   | `packaging.runtime_dependencies` | that distribution at exactly that version |
   | its own authority revision | the same revision, admitted |

3. **The digest of the provider's manifest becomes part of the consumer**: in its ProductManifest
   (`provenance.consumed_packages`), in its package manifest and as an input of its receipt. The provider's manifest
   attests every generated file, so any change of the provider reaches the consumer.
4. **`verify_package_build(package, consumed_packages=[...])` refuses a stale pair**: a consumer that was compiled
   against another build of the provider than the one it is used with.
5. **A capability that no given package provides is reported with `provided_by: null`** and never assumed.

No format is added. Nothing is recorded without the flag, and such a build has the bytes it had.

## Consequences

- The consumer still binds its port to the provider with a source of its own (`implementation_ref`).
  `python-dependency-package@2` forbids generating port adapters and composition roots, so the compiler may not write
  that call.
- Runtime installation stays with the package manager: the pinned version in `runtime_dependencies` is what an
  installer sees. The digest is checked by this compiler and not by the installer.
- `birth-closure` does not take the flag, so a conformance closure of a consumer does not name its provider yet. The
  runner has no field for one either.

> **2026-12-27:** the last point no longer holds. `birth-closure` takes the flag and the closure names the provider
> ([ADR-0025](0025-closure-v3-consumed-packages-and-admitted-authority.md)).
