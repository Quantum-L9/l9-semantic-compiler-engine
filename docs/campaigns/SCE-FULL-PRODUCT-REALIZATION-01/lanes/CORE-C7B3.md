# CORE-C7B3: a closure made from the package that was already built

Brief-SHA256: fa4ccd8b63d38da3b53bf2bdbf0826a08b128d1f34e3552382d0742e13e3c365

Third part of work package C7B, finding RC-10. Stacked on #286 (`2a69b09`). The choice between the two ways to hand
the package over, and its reason, is [ADR-0043](../../../adr/0043-a-stage-given-to-the-next-command.md).

`package-build --stage-store DIR` records the package with everything it was made from.
`birth-closure --stage-store DIR` uses it in place of Stages 14 and 15, or refuses it by name.

## Acceptance

All tests are in `tests/test_stage_handover.py`.

- **AC-1** `test_a_closure_from_the_recorded_package_is_the_closure_from_source`: every file of the closure and the rest
  of the report are equal for a dependency, a dependency that composes with it, and a service that composes with a package.
- **AC-2** Refused with exit 2, nothing written, no earlier closure left, the store unchanged:

  | Predecessor | `problem` |
  |---|---|
  | edited, coordinates edited, cut short, not YAML | `predecessor_damaged` |
  | of another product | `predecessor_of_another_product` |
  | from changed source: own module, own adapter, contract, new module, new directory; from a changed declaration | `predecessor_stale`, which names the file |
  | of another authority revision (v3.67.0, with which the product builds on its own) | `predecessor_stale` |
  | of another compiler version | `predecessor_stale` |
  | against another build of the consumed package, or with the package not given | `predecessor_stale` |
  | none | `predecessor_absent` |

- **AC-3** In the test of AC-1 both stages raise when they are called. `test_a_closure_from_source_makes_both_stages` shows
  that they are called without a store. `test_the_closure_holds_what_was_recorded_and_not_something_equal` records a package
  with one more line, and that line arrives in the closure: its content is used and not only its digest.
- **AC-4** `test_recording_changes_no_file_and_no_other_line`, and the existing tests of both commands.
- **AC-5** `test_a_partial_output_is_never_a_predecessor`, given in three ways. A refused build records nothing.
- **AC-6** Below, and in section 1 of COMPOSITION-CENSUS.md.
- **AC-7** @@WIDE@@

Nine safeguards were each taken out once, and the new tests fail for every one: source, directories, consumed packages, the
check of what was read, the partial output, the refusal in place of a build from source, the version, the revision, and that
the stages do not run. A tenth, the digest of the whole object, is held by the case "coordinates edited".

## Measured

`python tests/stage_handover_measurements.py`, median of 7 rounds on one machine, synthetic products. "Source" counts openings
of files of the product itself, "all" adds the compiler's own and the packages below. "Stages" is Stages 14 and 15, or taking
their result from the store.

| Product | Closure | Source | All | Stages, s | Command, s |
|---|---|---|---|---|---|
| dependency | from source | 229 | 308 | 0.279 | 1.39 |
| | from the record | 230 | 312 | 0.041 | 1.15 |
| dependency with 300 more modules | from source | 4,729 | 4,808 | 0.284 | 1.68 |
| | from the record | 5,030 | 5,112 | 0.075 | 1.46 |
| composed dependency | from source | 258 | 356 | 0.299 | 1.45 |
| | from the record | 242 | 343 | 0.043 | 1.20 |
| composed service | from source | 250 | 355 | 0.295 | 1.42 |
| | from the record | 221 | 328 | 0.045 | 1.18 |

- The two stages take a quarter to a seventh of the time. The command is 13 to 17 percent faster.
- **Fewer files are not opened.** To know that the record fits, every source file is read for its digest. For a product with
  many modules the closure opens more than before.
- Recording adds 0.08 to 0.16 seconds to `package-build`, so the pair of commands gains 0.06 to 0.17 seconds here.
- Most of a closure is the product model, which is compiled again, and the documents. The gain of a real product was not
  measured (no real product is compiled in this campaign's code lanes).

## What stays open of RC-10

1. **The product model.** Nothing verifies its written files, and every coordinate is taken from it. It is also the most
   expensive stage of a closure, so it is where the next gain is.
2. **Implementation build to package build.** The command lowers for its own stage only, so its output is not the one
   `package-build` makes. That needs a new rule, and the brief asks for this only without one.
3. **`repo-contracts`** starts from source, with and without a store.
4. **Nodes and sites.** `node-build` makes the implementation and the node again in its closure.
5. Outside this lane's paths: the last row of section 4 of the census still says that no command takes a predecessor.
