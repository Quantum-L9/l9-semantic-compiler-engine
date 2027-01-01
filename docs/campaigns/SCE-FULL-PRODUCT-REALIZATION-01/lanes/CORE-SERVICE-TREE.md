# CORE-SERVICE-TREE: the closure of a service holds everything it runs from

Brief-SHA256: a293a7fda20a2f1b04fbf5204b0edb004add40958c1586333fde61c4ddd78c7c

Ordered by SCEF-M294 and decided in SCEF-M297. Basis: [SERVICE-CONFORMANCE-SPEC.md](SERVICE-CONFORMANCE-SPEC.md), sections 2 and 3.2 (R1),
step 2. The decision is [ADR-0046](../../../adr/0046-the-closure-of-a-service-holds-its-lock.md).

## Spec (acceptance)

- AC-1: from the closure alone a program finds the joined tree, its digest, the lock with its digest and every consumed package. Changing
  one byte in any of them is refused. **Changed by SCEF-M297:** `subject.manifest_digest` and `package.manifest_digest` together identify
  the joined tree. There is no third digest.
- AC-2: a service without a lock is told so by name, with the field and who supplies it. No lock is invented or written by the compiler.
  The closure is still written, and R1 is then not decidable (SCEF-M297).
- AC-3: closures of a dependency and a node keep their bytes.
- AC-4: the joined tree of the synthetic service installs from its lock into an empty environment and starts. This is a test of this
  repository and no conformance proof.
- AC-5: the two cases of the auditor's patch F300-3 are in, by the patch route.
- AC-6: each new check has a test that fails when the check is taken out.

## What shows it

Tests are in `tests/test_service_lock.py`.

| | |
| --- | --- |
| AC-1 | `test_a_program_finds_the_tree_the_lock_and_every_consumed_package`, `test_one_changed_byte_is_refused` (five places), `test_the_runner_takes_the_lock_as_part_of_the_package` with l9-conformance itself |
| AC-2 | `test_a_service_without_a_lock_is_told_who_supplies_it` |
| AC-3 | `test_the_package_of_a_dependency_does_not_hold_its_lock`. By hand: a dependency closure, a dependency package and a node with a lock, and a node without one, built by this compiler and by `0baa4bb9`, had no different byte |
| AC-4 | `test_the_joined_tree_installs_from_its_lock_and_starts`, with a stand-in for the server so that no network is needed. By hand with the real lock: uvicorn 0.58.0 from the index by hash, and `/health` answered |
| F301-1 | `tests/test_distribution_version.py` compares some 400,000 pairs of spellings with the library `packaging` |
| AC-5 | the two cases in `tests/test_audit_300.py`, as the auditor wrote them |
| AC-6 | each check was taken out once, and a test failed each time |

## What else reads the files of a package (SCEF-M297)

| Reader | The lock |
| --- | --- |
| report of `package-build` | `product_supplied`, not `generated` |
| `subject-evidence.json`, files outside the subject | left out |
| `uncompiled_files` of the receipt | not in it: the list holds files of the product's packages |
| `verify_package_build`, and with it every consumer | checked like each other file, and named as the product's own |
| `consumed_packages` of a consumer | read by field, never by file list. The tree is copied whole, and the lock in it does not count for the consumer |
| strict closure of a service, `service_readiness.py` | asks only whether the distribution file is there |
| package of a dependency, website, node | never hold one |
| l9-conformance | takes every listed file and looks for modules under the import root only |

## Where a version is compared (audit finding F301-1, SCEF-M312)

| Place | Compared | Now |
| --- | --- | --- |
| `product/service_lock.py`, the lock against a consumed package | as text, after a few spellings | PEP 440 |
| `product/consumed_packages.py`, the exact pin against a consumed package | as text. `1.2` and `1.2.0` were two versions, and the refusal said what to write | PEP 440 |
| `passes/adapter_composition.py`, the package against its record | as text, and both sides come from one record | unchanged, cannot differ |
| `passes/realization_closure.py`, the written `pyproject.toml` against its declaration | as text, and both sides are the declared text | unchanged, cannot differ |
| `passes/node_deploy.py`, the lock of a node or a service for the Dockerfile | compares names only. A direct dependency that the lock holds outside its declared range is not noticed | unchanged, outside this lane |
| `passes/provider_compatibility.py`, the version of a database server | as numbers, no distribution version | unchanged |
| repository contracts | read no lock and compare no version | |

## Seen and not changed

The lock of a node is read from the working tree for its Dockerfile. Nothing compares it with the named commit.
