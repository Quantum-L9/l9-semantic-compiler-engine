# CORE-TAIL: three small ends the last lanes found outside their paths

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
3. **R24** in FOUNDATION-REQUESTS.md says what `--birth-ready` does for a service since #294. The request stays.

## Which commands say it

`package-build` and `node-build` gave no `unrealized_declarations` when Stage 14 refused; they do now. The refusal of
`implementation-build` has a fixed form that an existing test compares whole, so it gets the report only when that names an
operation.

When the product build itself refuses, there is still no report: the declarations were not accepted, and nothing read from them
is known to hold.

## Acceptance

- **AC-1** `tests/test_kind_sections.py`: 17 sections in 9 shapes for each kind. A typed refusal or a manifest.
- **AC-2** `tests/test_known_unbound_operations.py`: the report alone and through the three commands.
- **AC-3** Four synthetic products (dependency, service, a service with an unavailable port, node) went through `product-build`,
  `implementation-build`, `package-build` or `node-build`, and `repo-contracts`, before and after. Exit code, both outputs and
  every file are the same bytes. The node is not realizable, so its builds end with exit 2, as before.
- **AC-4** Each new row, branch and hand-over was taken out or turned once, eleven in all, and a test failed every time. No existing
  test was changed.
