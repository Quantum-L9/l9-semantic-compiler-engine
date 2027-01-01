# CORE-TAIL: small ends the last lanes found outside their paths

Brief-SHA256: 5a342d12f77b7f999ccc918afeedc354bdb5f74ec4d1b3a9d14e21f8863df3dc

## What changed

1. **A section of another shape is refused by name.** Every declaration of the topology was tried in twelve shapes for a
   dependency, a service and a node: 3,948 product builds. Two places ended in a traceback, and both now refuse with
   `INVALID_SPEC` and the path:

   | Section | Shape | Kind | Where it ended |
   |---|---|---|---|
   | `security` | text, number, flag, list | service | `_missing_kind_declarations` |
   | `capabilities.requires` | number, flag | all three | `_provided` in `product/consumed_packages.py` |

   Each is one row in the tables of `require_readable_declarations`, which already held the other sections. So the refusal is the
   same for every kind. A dependency or a node with a `security` text was built before, and the text was passed over.
2. **What is known of the unbound operations is named before the ImplementationIR exists.** A declared port realization says which
   operations it answers as unavailable. When `unbound_operations` was not computed, the report now has `known` with
   `complete: false`, or `none_known` with the reason. It never has an empty list.
3. **R24** in FOUNDATION-REQUESTS.md says what `--birth-ready` does for a service since #294 (ADR-0044). The request stays.
4. **Two identity dimensions with one identity leave the manifest unresolved.** `l9.contract/identity-topology@1` says that dimensions
   remain distinct and that a topology with collapsed ones is invalid. The gate only asked whether a dimension is declared. Now
   `identity_topology_resolved` is false and `unresolved` names each dimension. `Unknown` names no identity: the topologies of
   known nodes write it in three dimensions at once, and they stay as they were. None of the 17 topologies in this repository
   shares a known identity. A product outside it that does is refused from now on.
5. **Two notes of the #294 audit** in `product/service_readiness.py`, taken along on the CTO's word. A Gate section with an entry that
   names nothing says so. Dimensions keyed `1` and `"1"` count as two.

## Which commands say it

TRIAL-IDENTITY (#295) already reports what a build leaves open when it is refused before the ImplementationIR. This lane adds the
known operations to that report. They are named also when a composition is refused itself and no product model is ever made, because a
port realization needs none. A realization that is refused, not current or not readable leaves `none_known` with that reason.

## Acceptance

- **AC-1** `tests/test_kind_sections.py`: 17 sections in 9 shapes for each kind. A typed refusal or a manifest. The collapsed identities are
  there too.
- **AC-2** `tests/test_known_unbound_operations.py`: the report alone, and through the three commands.
- **AC-3** Four synthetic products (dependency, service, a service with an unavailable port, node) went through `product-build`,
  `implementation-build`, `package-build` or `node-build`, and `repo-contracts`, before and after. Exit code and every file are the
  same bytes, and the output differs only in `compiler_source`, the digest of the compiler itself.
- **AC-4** Each new row, branch and hand-over was taken out or turned once, and a test failed every time. No assertion was weakened.
  `tests/test_damaged_installation.py` now writes the five commands out, as the auditor of #295 asked.
