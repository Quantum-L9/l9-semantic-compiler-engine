# LOCK-RANGE: a locked version outside the declared range is refused

Ordered by SCEF-M318 and SCEF-M323. No digest of the brief was given. It completes SCE-M2-LOCKED-INSTALL
(`docs/campaigns/state-first/SCE-M2-LOCKED-INSTALL.md`) and [ADR-0046](../../../adr/0046-the-closure-of-a-service-holds-its-lock.md).

## The defect

The image of a node or a service installs exactly what `uv.lock` records. The lock was compared with the declared dependencies by name
only. After a product raised `fastapi>=0.100` to `fastapi>=0.115`, its old lock still fitted, and the image got the old version. A
service without an image was not compared at all.

## Spec (acceptance)

- AC-1: a locked version outside the declared range is refused with the name, the range and the locked version. Versions are compared
  by PEP 440 with `product/distribution_version.py`.
- AC-2: this holds wherever the lock is used: the image of a node, the image of a service, and the closure of a service.
- AC-3: no range, an exact pin in another spelling, a pre-release, a marker that does not apply, an extra and several ranges for one
  name are decided. What cannot be decided is refused with its reason.
- AC-4: a product that compiles today with a correct lock keeps every byte.
- AC-5: each new check has a test that fails when the check is taken out.

## What is decided, and how

`passes/locked_ranges.py`. Each declared requirement is compared with the version that the lock gives the product itself.

| Case | Decision |
| --- | --- |
| no range, or an address | nothing to compare. It has to be in the lock |
| a pin in another spelling, `===`, brackets | PEP 440. `===` compares the text |
| a pre-release | by its place in the order: `9.0rc1` is in `>=8` and not in `<9`. Whether one may be chosen was asked when the lock was made |
| a marker | decided for the image: Python 3.12, CPython, Linux. A requirement that does not apply there is skipped |
| a marker that depends on the machine, or is not readable | taken when every version the lock can give fits. Otherwise refused, and the text says that the marker is not decided |
| several versions in the lock | the one of the edge whose marker applies. If the machine decides, one has to fit |
| an extra | the lock has to be made with it. An extra that the distribution does not have stands in `requires-dist`, as `uv` writes it, and is taken |
| several ranges for one name | each one |
| the product's own extras that are installed | their ranges too. Those of other extras are not installed and not compared |
| a range or a version that is not PEP 440 | refused |

A node and the image of a service refuse with one message that names every requirement. The closure of a service refuses under the stage
`lock` with `dependency_lock_outside_the_declared_range`, one entry for each.

## What shows it

| | |
| --- | --- |
| AC-1, AC-3 | `tests/test_locked_ranges.py`. `tests/test_version_ranges.py` compares some 205,000 pairs of range and version with the library `packaging`, and the markers are compared with it too. By hand: 11 locks that `uv` wrote for these cases are all taken |
| AC-2 | `test_a_node_with_a_lock_for_another_range_is_refused`, `test_a_service_with_a_lock_for_another_range_gets_no_closure`, with and without an image |
| AC-4 | `test_a_product_with_a_right_lock_keeps_its_bytes`. By hand against `204612be`: a node and a service with a lock, 78 files, no different byte. The five real locks of `tests/fixtures/sce_m2` are taken as before |
| AC-5 | each of 24 parts was taken out once, and a test failed each time |

## Not compared

- **The revision of a git dependency.** A declaration with another tag than the one the lock was made for is not noticed. It has no range.
- **An override of `uv`** (`override-dependencies`) can lock a version outside the declared range on purpose. It is refused too: the product
  has to declare the range it runs with.
- The versions that the dependencies ask of each other. The lock does not record those ranges.
- `passes/realization_closure.py` reads the finished Dockerfile and compares names. The build that wrote it has compared the versions.
