# ADR-0043: A later command takes the output of an earlier one from the stage store

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane CORE-C7B3, finding RC-10, 2026-12-31.
No semantics change: the rule of reuse is the admitted `l9.contract/semantic-compiler-resumable-stage@1`.

## Context

- `package-build` makes the package of a product, and `birth-closure` makes it again. No command could be given
  what an earlier one wrote (COMPOSITION-CENSUS.md, section 1).
- Two ways to hand it over were open: point the closure at the written `package/` folder, or extend the stage
  checkpoints of `engine/stages.py`, which the projection pipeline already reuses.
- The written folder cannot show what it was made from. Its evidence binds the product manifest, the
  ImplementationIR, the behavior contracts and the consumed packages. It does not bind the product's own source: the
  digest of an own adapter module that Stages 14 and 15 read is in no file of the build. After a change of that
  module the folder still verifies.
- Adding that evidence to the folder would change the bytes of every package.

## Decision

1. **The checkpoint store carries it.** `package-build --stage-store DIR` also records the package it built;
   `birth-closure --stage-store DIR` takes it from there and runs neither Stage 14 nor Stage 15. The object, receipt,
   integrity check and rule of equality are those of `StageCheckpointSession`. A session may now name the stages its
   caller reuses; the default is the projection pipeline's, unchanged.
2. **Everything the two stages may depend on is a coordinate**, by digest: the compiled declarations, the target
   binding, the authority revision, the compiler version and source, each consumed package, and the source. The source is every
   file the declarations or the authority lock name, and every entry of a declared root or a package directory. A new
   file or directory counts, because it can shadow a generated module.
   **What was not found is an input too.** A stage that looks for a file and finds none decides from that, and no record can
   name the file. So every directory of the product is a coordinate as well: the name and the sort of each entry, and for a
   link where it leads. Only `.git` and the interpreter's own
   bytecode are left out; source in a folder named `__pycache__` counts. A directory that is linked in from outside under a name an
   import can have holds what no listing sees, so then nothing is recorded (`stage_input_not_bound`).
3. **That list is checked against what was read.** While Stages 14 and 15 run for a recording, the files they open are
   observed (`engine/source_reads.py`). When one of them is a product file the coordinates leave out, nothing is
   recorded and the command says `stage_input_not_bound`. So a later pass that reads more cannot make reuse unsound
   without notice.
4. **What was given is used or refused.** The pipeline makes a stage again when it finds no checkpoint. A command that
   was given a store does not. It refuses with exit 2, writes no output, and names one `problem`:

   | `problem` | When |
   |---|---|
   | `predecessor_absent` | the store holds no package build |
   | `predecessor_of_another_product` | only of other products, which are named |
   | `predecessor_stale` | of this product and other inputs; `differs_in` names each file, directory, package, declaration or revision |
   | `predecessor_damaged` | the object cannot be read, or it, its receipt or the package in it does not match its digest; also when a build is recorded over it. `damaged` names the file, and `remedy` says to remove it |
   | `build_is_partial` | the folder is, or holds, the partial output of a refused build (ADR-0040) |
   | `stage_store_unusable` | the folder cannot be read or written |

5. **Only where the closure carries a package:** a dependency or a service, compiled from admitted inputs. Any other
   product that is given a store is refused.
6. **The store lies outside the product source and outside what the command clears.** A store inside `conformance/` of the
   output folder is refused, and the earlier closure in that folder stays. This is the one refusal that leaves one: clearing
   the folder would delete the store the caller named.

## Consequences

- Without the option no file and no report changes. With it the closure has the same bytes; only the reports say
  `recorded_stages` or `reused_stages`, with the digest of the checkpoint.
- A changed comment in an own module makes the record stale, although the package would have the same bytes. A stage is
  reused for equal inputs, not for inputs judged harmless.
- A file that comes or goes anywhere in the product makes the record stale, also one no stage would look for, such as the
  cache folder of a tool. The refusal names the directory, and the package is built again. The text of a file that no stage
  reads does not count.
- The closure still compiles the product model, because the coordinates come from it, and it still reads the source
  to take the digests and to bind the subject. What is saved is Stages 14 and 15 and nothing else.
- A checkpoint shows that nothing in it was changed by accident. It does not show who wrote it: whoever can write the
  store can write a consistent object. That is the same limit a consumed package has.
- A source file that is edited while `package-build` runs can be recorded under its new digest. The command assumes, as
  every build does, that the source does not change under it.
- The compiler's identity is its version and the digest of its own source. A record of a working copy with the same version and
  other source is stale, and `differs_in` names `compiler_source` ([ADR-0045](0045-the-source-of-the-compiler.md)).
- The store grows by one object per distinct build and one link per use. Nothing removes them.

## Not done

- **Implementation build to package build.** `implementation-build` lowers for its own stage only (ADR-0040, point 7),
  so its output is not what `package-build` makes, and accepting it needs a new rule.
- **Product model to anything.** No function verifies its written files, and the coordinates above are taken from it.
- **Sites.** They have no closure. Nodes were on this list until the amendment below.

## Amendment 2027-01-01: the closure of a node takes its node build

Source: the reverse realization audit of 2027-01-01, finding G2, with the real l9-state node as its witness.

1. **`node-build --stage-store DIR` records the node, and `birth-closure --stage-store DIR` takes it.** The store, the
   coordinates, the refusals and their names are those above; the stage is `product.node-build`. There is no second
   mechanism. A recorded node is judged by the check every written node gets (`verify_node_build`).
2. **A node has three inputs a package does not have.** It names the digest of each declaration file, so their bytes count
   and not only what they say. Its image installs `uv.lock`, so the lock counts, and so does its absence.
3. **A declaration may hold a date without quotes.** l9-state has three. Its build accepts them, and recording refused them,
   because such a value has no form in a digest. The coordinate of such a declaration is now the digest of its YAML text.
   This holds for packages too.
4. **Point 5 changes accordingly:** a node, a dependency or a service, compiled from admitted inputs. A candidate authority is
   still refused, and so is a consumed package for the closure of a node.

Evidence: `tests/test_node_stage_handover.py`. Of the real product (`l9-state@d8b5c31d`, its lock moved to v3.67.1 in a
scratch copy) the closure from the recorded node has the same bytes as the closure from source, and a changed
`src/l9_state/errors.py` is refused by name.
