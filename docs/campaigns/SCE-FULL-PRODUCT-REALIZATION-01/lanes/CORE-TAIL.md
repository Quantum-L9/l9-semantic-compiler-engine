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
   same for every kind. For a dependency or a node with a `security` text a ProductManifest was written before, but unresolved:
   its gate had `product_topology_schema_valid` false. So every command that builds from it refused, 0.26.0 included, without the path.
2. **What is known of the unbound operations is named before the ImplementationIR exists.** A declared port realization says which
   operations it answers as unavailable. When `unbound_operations` was not computed, the report now has `known` with
   `complete: false`, or `none_known` with the reason. It never has an empty list.
   Where `known` comes from the ImplementationIR alone, `realizations_not_read` beside it says why (audit F296-2).
3. **R24** in FOUNDATION-REQUESTS.md says what `--birth-ready` does for a service since #294 (ADR-0044). The request stays.
4. **Open question, nothing changed: two identity dimensions with one identity.** Do two identity dimensions with the same `identity_ref`
   count as collapsed? `l9.contract/identity-topology@1` calls a topology invalid when "identity_dimensions_are_collapsed_or_misused",
   and forbids "string_equality_used_as_identity_equivalence". An earlier state of this lane refused such a product. The CTO took that
   out: the admitted text supports both readings, so this compiler does not refuse what it built before. The question is R36.
5. **Two notes of the #294 audit** in `product/service_readiness.py`, taken along on the CTO's word. A Gate section with an entry that
   names nothing says so. Dimensions keyed `1` and `"1"` count as two.

## Which commands say it

TRIAL-IDENTITY (#295) already reports what a build leaves open when it is refused before the ImplementationIR. This lane adds the
known operations to that report. They are named also when a composition is refused itself and no product model is ever made, because a
port realization needs none. A realization that is refused, not current or not readable leaves `none_known` with that reason.

A realization that is no YAML, or holds a date that does not exist, is refused by name in `compile_port_realizations` (audit F296-1). It ended every command in a
traceback, and the report could hide the refusal it stood beside.

## Acceptance

- **AC-1** `tests/test_kind_sections.py`: 18 sections in 9 shapes for each kind. A typed refusal or a manifest.
  Not covered: an unquoted date in a topology still ends `product-build` in a traceback. That is a lane of its own.
- **AC-2** `tests/test_known_unbound_operations.py`: the report alone, and through the three commands.
- **AC-3** Four synthetic products (dependency, service, a service with an unavailable port, node) went through `product-build`,
  `implementation-build`, `package-build` or `node-build`, and `repo-contracts`, before and after. Exit code and every file are the
  same bytes, and the output differs only in `compiler_source`, the digest of the compiler itself.
- **AC-4** Each new row, branch and hand-over was taken out or turned once, and a test failed every time. No assertion was weakened.
  `tests/test_damaged_installation.py` now writes the five commands out, as the auditor of #295 asked.
