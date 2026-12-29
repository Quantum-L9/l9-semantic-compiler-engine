# Rehearsal: moving the authority pin past v3.64.0

**A rehearsal, dated 2026-12-29. It admits nothing and pins nothing.** At that time only v3.64.0 was admitted with its
evidence delivered. The candidates were pinned in scratch copies of `849f6655`, and no output of those copies was kept.

| Release | Candidate commit rehearsed | State in `Quantum-L9/.github` |
| --- | --- | --- |
| v3.65.0 | `754f2f24` | the owner decided it, its record is being replaced (#488) |
| v3.66.0 | `1eb7a4f9` | on main as a candidate, no record |
| v3.67.0 | `2ee81a30` | open as #479 |

A real move pins the merge that carries the admission and not these commits. Repeat the census at that commit.

## What each release changes for this compiler

`tools/authority_convergence.py`: convergent for all three, nothing refused.

| Release | Pinned catalogs that change | First pinned |
| --- | --- | --- |
| v3.65.0 | none of 21 | none |
| v3.66.0 | `binding_catalog`, `compilation_profiles`, `product_topology.schema`, `technology_capabilities` | `implementation_ir_v4.schema` |
| v3.67.0 | `binding_catalog` again | none |

So v3.65.0 is a change of revision only.

## What was measured

| Check | v3.65.0 | v3.66.0 | v3.67.0 |
| --- | --- | --- | --- |
| Lock of v3.64.0 replayed, Advertising-Bot core and service, 22 files | 0 differ | 0 differ | 0 differ |
| Core built at the new pin, 18 files | 7 differ | 7 differ | 7 differ |
| Service, `product-build` at the new pin | as today | **refused** | **refused** |
| 25 affected test modules, 966 tests | 19 fail | 53 fail | the same 53 |
| Website stage, `tests/test_static_site.py`, 59 tests | 59 pass | 59 pass | 37 fail, see 5 |
| The same website, built without the gate | not possible | not possible | 57 of 59 pass, see 5 |

In the core's seven files only the revision, digests and the header of `__init__.py` differ. No generated behavior
changes.

## What breaks

1. **A topology that declares provider inputs is refused from v3.66.0 on** (`INVALID_SPEC`, "not the provider-input
   revision this compiler implements"). This is the guard doing its work. Five parts are new or changed:
   `adapter_composition_resolution`, `entry_shapes.composed_outcome_list`, `entry_shapes.composition_value`,
   `provider_input_resolution` and `semantic_rules`. The meaning has to be implemented before the digests in
   `passes/topology_inputs.py` move. The change to `provider_input_resolution` is real: a prohibited provider becomes
   an invalid input (`provider_prohibited`) and is no longer merely not permitted. 26 of the 53 failures are this one.
2. **Tests that state the pin**: the `test_authority_pin_move_v3_*` family, the stage loader's pins, the self-host lock
   and the fixtures of the stage catalogs. They move with the pin, as at v3.64.0.
3. **Golden outputs to regenerate** by their own commands: the content-to-record specimen, the Node closure of
   `test_dependency_realization_seam.py` and the baseline of `test_scu_impl_ir_v2_candidate.py`.
4. **`resources/conformance/ADMITTED_RELEASE.yaml`** must name the new release in the same change. Until it does, a
   closure states `candidate_not_admitted`. l9-conformance has to record the release first, or its runner refuses the
   claim.

5. **The website tests build their candidate by adding `astro-static-website@2` to the pinned catalog.** At v3.67.0 the
   pinned catalog has it, so the id stands twice and is refused. With the gate taken out of the test, the synthetic site
   builds at v3.67.0 through the ordinary path, with no change of the compiler's code. Two tests then fail: one expects
   the label `pending_admission` and gets `admitted`, and one states that no admitted
   binding declares the form. The tests drop the gate in
   the same change as the pin. No real client site was built here.

## Order of work once a release reads ADMITTED

1. v3.65.0: revision, replay entry, record of the admitted release, goldens. No code.
2. v3.66.0: the same, four catalogs kept under `authority/replay/`, `implementation_ir_v4` pinned, and item 1 above.
   `not_applicable` as a stage result, `decided_by` guards, the service binding and the generated adapter are separate
   changes on top (blockers B07, B10, B11, B16). A build that uses none of them does not need them.
3. v3.67.0: `binding_catalog` alone. The website emitter is written already (docs/adr/0024). After the move it needs no
   gate, and the tests of item 5 change.

One move may skip a release: v3.64.0 straight to v3.66.0 or v3.67.0 costs the same as the last of them.

## How this compiler learns of an admission

It does not. No workflow here watches `.github`, and the `notify-consumers` job there sends
`l9-semantic-authority-updated` to Cursor-Governance only
(`.github/workflows/projection-admission-tests.yml`, `CONSUMERS`). A person or a session tells this repository. Nothing
goes wrong in the meantime: the pin is exact, so an unnoticed admission leaves the compiler correct at v3.64.0 and
behind. The gap is real, and closing it needs an owner for the sender there and a receiver here.

## Carried from v0.25.0 to here (C17)

| Item | State |
| --- | --- |
| Closure v3 after v0.25.0 | Satisfied on main by #253 and #254. In no release yet. |
| Receipt `@3` against `@4` | Not applicable here: nothing in this package reads a dependency's receipt. Open in l9-repo-template (`birth_conformance.py` expects closure v2 and receipt `@3`), before its compiler pin moves past v0.25.0. |
| `l9.fixture-ir/v2` under an admitted authority | Fixed on l9-conformance main (#45, `aa5bcd9c`), in no release of it yet. When it is, `_dependency_schema_binding` can state `admitted` for v2 too. |
| `provided_by: null` | Satisfied by #254: `birth-closure` reports it as `package-build` does. |
| Provider code missing from a compiled package | Not applicable to a real product: the only consumed package is Advertising-Bot's core, all of whose behavior is generated. The limit stays recorded in docs/adr/0025. |

None of these is on the path of a website.
