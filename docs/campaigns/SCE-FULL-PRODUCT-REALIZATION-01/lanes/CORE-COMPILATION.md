# CORE-COMPILATION: a manifest records a conformance compilation only when there is one

Ordered by SCEF-M219 (lane B) and decided in SCEF-M229. To be merged after the 0.27.0 release.

## The defect

`conformance.compilation` of every product manifest held the status of Stages 8 and 12, with two digests that were null. The admitted
`product_manifest.schema.yaml` asks for something else there: when a compilation is recorded, `fixture_ir_digest` and
`conformance_ir_digest` stand directly in it, and the manifest also has a `closure_digest`. So no compiled manifest met the schema. The form
here is from 2026-11-11 (`55b7cde`), the one of the schema from 2026-11-12 (`41df652`, v3.40.0).

No product build reaches `compiled` today. There never was a compilation to record.

## What is asked (SCEF-M229)

1. The manifest has no `conformance.compilation` while nothing is compiled. Status and every reason stay visible: in the output of the
   command, and in a record beside the manifest. No new key under `conformance`, because that would change the closure digest.
2. The node build reads the status from memory. An absent one means not compiled, and is said by that name.
3. A compiled pair stands flat as the schema says, with the closure digest.
4. The manifest of every kind that can be built synthetically meets the schema with the schema's own types.
5. An older manifest with the nested form is read, or refused by name.
6. The changelog says what changes for a product.

## What changed

- `passes/conformance.py`: a stage that compiled nothing has no digest key. A null is no digest.
- `passes/closure.py`, `record_compilation`: the only place that writes `conformance.compilation`, and only for two compiled stages.
- `product/compiler.py`: `ProductBuild.conformance_stages` holds both stages. `write_product_build` writes them to
  **`conformance-stages.yaml`**, with the product and the digest of the manifest they belong to.
- `cli.py`: `product-build`, `implementation-build`, `node-build` and `package-build` print `conformance_stages`. A refusal prints it
  too, **once there is a product model**. A refused behavior contract still has one, made over the refused contracts. A refusal before that names
  no stage in any of the four commands: a lock outside the source root, a missing input file, a refused composition or consumed package, or a
  refused contract under a candidate authority.
- `product/partial_build.py`, `engine/partial_output.py`: a partial output holds the manifest too. It gets the same record as
  **`partial/conformance-stages.partial.yaml`**, listed with its digest in `partial-build.yaml` (audit finding F300-1).

## What a product sees

| | |
|---|---|
| Changes | `manifest_digest`, and what names it: the ImplementationIR with receipt and residuals, the package manifest and its receipt, `__init__.py`, and `asgi.py` and `http_service.py` of a service. A package that consumes another one records the new digest of that package. A document that cites the manifest, such as a projected `AGENTS.md`, cites the new digest |
| Stays | the closure digest, and with it what binds only that; the exit code of every build command; the node manifest's `conformance.status`. `repo-contracts` and its exit code stay too, unless the product declares a projection that cites the manifest, such as `CLAUDE.md`: then `repo-contracts --check` reports `drift` with exit code 1 until the documents are written again |
| New | one file, `conformance-stages.yaml`, beside `product-manifest.yaml`; in a partial output `conformance-stages.partial.yaml`; the key `conformance_stages` in the output of the build commands |
| To do | build again, and build a product that consumes a package against the newly built package. A product with such a projection writes its documents again with `repo-contracts` |

The manifest holds the version of the compiler, so its digest is a new one with every release. This lane adds no digest that a product
would have kept otherwise.

## Older manifests

No command reads a product manifest from a file, so none can misread the nested form. A build handed an older manifest lowers it as before, and
its closure digest is the same. `manifest_closure_violations` names both things the old form lacks.

## Evidence

- **Schema, with its own types:** `tests/test_conformance_record.py` checks a dependency, a service, a service with stores, a node, a website and
  a dependency with a witness suite. **No other mismatch was found.** The check collects every violation and is shown to see each type.
- **Found beside it:** `schema_violations` in `passes/validate.py` stops at the first violation and does not know the type `product_kind`, so it
  rejects every value of it. The test judges that type itself. Nothing in the compiler gives it this schema. It is left as it is.
- **Only this record changed:** with the old record put back for one run, every pinned digest of the repository held unchanged (127 tests of five
  modules). Five values are pinned anew with their previous ones, and the replays of five prior pins keep their values and put the record back.
- **Node closure:** of its files only `closure.json` changed. `fixture-ir.json` and `conformance-ir.json` bind the closure digest and did not move.
- **Refused builds:** the record and the report are checked for a service and a dependency with one refused behavior contract through all four
  build commands, and the report for a refusal without a partial output. Each of the three places that say it was taken out once and a test
  failed.
- **Every refusal (audit finding F300-2):** 746 refusals of the four commands were recorded, from 104 test modules and at every place where one
  of them refuses. Each with a product model names both stages. One has a model and names none: a missing lock, which leaves an empty model.
  Compared with the head before (`af45965`), exit codes and everything else a refusal prints are the same. Both stages are new in `product-build`,
  and in `node-build --birth-ready` with a refused contract.
- **Older manifest:** a build that is handed the nested form lowers it, and the rules name what it lacks.

## Changelog

The entry for the release after 0.27.0 is in `CONSUMER-CHANGES.md` of this campaign. `tests/test_release_identity.py` refuses a section in
`CHANGELOG.md` for a release that is not prepared yet.
