# CORE-C7A: what composes today, measured, with tests

Brief-SHA256: d3f03bc3f4722b6533ce1e9e06b5da4e542dc529bc097c536ac4970c70afeafa

First part of work package C7 of the semantic expression and compiler pack (Cursor-Governance#2477). Base: `4828e6a`.
It changes no compiler source. The result is [COMPOSITION-CENSUS.md](../COMPOSITION-CENSUS.md).

- AC-1: section 1 names producer and consumer by file and function for every stage, for a dependency and for a service.
- AC-2: `tests/test_recursive_composition.py`. A chain and a shared dependency of real products, answered from the last
  closure alone. Each layer adds its own amount and refuses at its own limit, so the answers tell the layers apart, and
  each branch of the shared dependency is changed alone.
- AC-3: section 4 has an observed result for every row, with its test or command. Three rows are not shown end to end and say so.
- AC-4: section 3. Synthetic: six packages and a closure. Engagement-Bot: three generated layers.
- AC-5: no file under `src/` changes and no existing test does. The 28 added tests take 65 seconds in one process.
  The auditor added two more (F281-1).

## Decisions

1. **New fixtures instead of the existing composed ones.** Those products call the lowest layer from their own source, so their
   answers do not depend on the layer between. In `tests/synthetic_layers.py` every decision is generated and reads the
   layer below through a port.
2. **Defects are printed, not tested.** `tests/composition_observations.py` shows each one. A test would have to expect the wrong
   answer.
3. **The runs with l9-conformance 0.5.1 were made by hand** and are not part of the tests, which need no other checkout.
4. **One entry in `Repo.mk`.** The guard of the required check wants every test module in the fast selection or, with a reason, in
   `REPO_TEST_SLOW`. The CTO added that file to the write paths for this entry only (SCEF-M19).

Not run: Engagement-Bot and Advertising-Bot, as nothing that builds them changed since they were measured.
