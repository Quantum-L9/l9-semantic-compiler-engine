# ADR-0040: A refused build leaves what is sound, and every build says what it leaves open

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane CORE-C3, findings RC-2, SCE-2, SCE-3
and CG-3, 2026-12-31. Two compiler-owned documents; no semantics change and no refusal is weaker.

## Context

- One refused behavior contract refuses the whole package, and rightly. It also hid the rest: the check of an
  adapter composition needs every contract, so a service with 2 refused and 19 sound operations left no
  product model and no list of the 19 (RC-2).
- The code of a complete behavior was written only when the whole node was. One open adapter hid it (SCE-2).
- `residual_obligations: total 0` counts what the lowering of the workflow leaves open. A service said it with
  ten operations that answer "unavailable", a schedule nobody reads and 15 sections nobody interprets (CG-3).
- A material unknown that names `node_build` also refused `implementation-build`, so the list of what is still
  missing was refused as well (SCE-3).

## Decision

1. **A refused build writes `partial/` beside its refusal.** `product-build`, `implementation-build`,
   `package-build` and `node-build` do when a behavior contract is refused, and the last two also when an
   obligation is open; at least one contract must be accepted. For an open obligation `implementation-build`
   writes its ImplementationIR as before, which names it, and no `partial/`. Exit code, status and message stay
   those of the refusal.

   | File | Content |
   |---|---|
   | `partial-build.yaml` | `l9.semantic-compiler.partial-build/v1`: the refusal, each accepted operation with what it waits for, each refused one with its record, the digest of every other file |
   | `product-model.partial.yaml` | `l9.semantic-compiler.partial-product-model/v1`: the intermediate documents and the manifest, never resolved over a refused contract |
   | `conformance-stages.partial.yaml` | `l9.semantic-compiler.partial-conformance-stages/v1`: status and reasons of Stages 8 and 12, which the manifest does not hold while nothing is compiled |
   | `behavior/behavior_<operation>.py.partial` | the generated module of an accepted operation |

   **The build's own answer comes first, whatever stands in that place.** A file, a foreign or damaged listing,
   a file with the name of one of its own, or a link is an obstacle: it is left as it is and reported under
   `partial_obstacle`, beside the answer of a sound or a refused build. Only files a listing of this compiler
   names are removed, and no link is followed, neither to write nor to remove nor to read.
2. **It cannot pass for a product.** No file has the name, the schema or the suffix of a finished output: there
   is no manifest, receipt, closure or importable module. Each document says `status: partial`,
   `consumable: false`, `admission: refused`, `deployment: refused`. Whoever reads a finished package, node or
   ImplementationIR through this compiler gets `build_is_partial`, also when the partial output stands where the
   package should be. The product model is not lowered either: its manifest names the refused contracts.
3. **Compositions are not judged over a refused contract.** They stay open. That build of the product model
   exists only for the partial output (`compile_product(over_refused_behavior=True)`).
4. **A gated build has none.** Its contracts are judged under a schema the lock does not bind.
5. **The build commands report `unrealized_declarations`.** `l9.semantic-compiler.unrealized-declarations/v1` has
   five lists with coordinates: `unread_sources`, `unread_sections`, `unbound_operations`, `open_obligations`
   and `provider_gaps`. A list the command could not compute says so, and then there is no `total`. So zero is
   only written when all five were computed.
6. **What a pass reads is observed, not declared.** The report notes the files a command opens
   (`engine/source_reads.py`). The two steps that only take digests, the contract index and the check of the
   declared roots, do not count. A list kept by hand would be wrong with the next change of a pass.
7. **`implementation-build` asks only for its own stage.** An unknown that blocks `node_build` alone leaves the
   analysis available. Its report names what the later stages refuse, under `later_stages_refused_by`.
   `node-build` and `package-build` refuse as before, and neither builds on such an analysis: each judges the
   ImplementationIR again for every build stage.

## Consequences

- No file of a sound product changes, and no exit code or status. The report on standard output has one more key.
- `residual_obligations` keeps its meaning and its bytes; it is one of the five lists.
- One fact can stand in two lists. A port without a provider is a gap, and each of its operations is unbound. The
  total counts entries, not causes.
- `unread_sources` speaks of one command. A source that `topology.conformance` names is marked
  `read_by: birth-closure`. `digest_bound` says that its bytes are bound although nobody interprets them.
- `unread_sections` of the topology and the RepositorySpec come from two lists of the blocks a pass reads
  (`passes/unrealized.py`). A new block is reported until a pass reads it and the list says so. A test compares
  both lists with the blocks the source of the passes reads, by the name every pass gives the document; a pass
  that renames it is not seen.
- Reads are observed with an audit hook of the interpreter, which cannot be removed again. It does nothing
  outside a command. Two commands in one process at the same time may report too few unread sources.
- An earlier run's partial output is removed at the start of the next one, and only the files it lists.
