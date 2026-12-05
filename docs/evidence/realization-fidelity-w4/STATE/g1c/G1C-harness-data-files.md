# G1-C: closure `driver_factory.data_files` (compiler half of G1)

Lane W4-STATE-G1C. It is stacked on G10, so it merges after G10 (bottom-up).

## What the compiler now emits

The emitted `l9.conformance-closure/v1` `driver_factory` carries an optional `data_files: [{path, sha256}]`. The
contract is the one agreed with l9-conformance@42dcd69a (#12):

- `path` is product-relative and contained, lies outside `harness_root`, and is reached through no symlink.
- `sha256` is `sha256:<64 lowercase hex>` of the raw bytes.
- Entries are sorted and unique, and the field is omitted when there are none.

Entries come only from admitted product declarations, per CTO ruling (c)(a). Today the only one is
`conformance.harness_surface_ref`, resolved through the RepositorySpec's authoritative `source_surfaces` by the
existing `product_file_resolution` resolver. The emitter is `declared_harness_data_files` in
`src/l9_semantic_compiler/passes/driver_factory.py`. `fixture_case_refs` are not emitted: no declaration says a
harness reads them, and the compiler lowers them into the fixture IR. Every closure's `birth-requirements.json`
records `conformance.unknowns: [{code: harness_data_files_undeclared, declared: [...]}]`, naming only declared
files. Driver source is never read to infer inputs.

## On l9-state @354a177

The real l9-state @354a177 refuses at Stage 1, because its WorkflowSpec has no `workflow.calculus_ref` (G10-P).
**A real l9-state closure carrying `data_files` also needs l9-state to declare `calculus_ref`.** The results below
are from a temporary copy with the shared admitted overlay (`tests/workflow_calculus_overlay.py`). They are not the
real specimen's result.

- **`birth-closure`, overlaid temporary copy:** exit 0. The driver factory carries `data_files: [{path:
  contracts/STATE_HARNESS_SURFACE.yaml, sha256: sha256:138ac82a…5630}]`
  ([`closure-driver-factory.json`](closure-driver-factory.json)). That digest equals the topology's declared
  `harness_surface_ref.digest`.
- **Integration with l9-conformance @42dcd69a** (`closure.load`, `closure.harness_request`, `harness.bind`,
  `closure.check_driver`, `harness.lay_out`): `check_driver` succeeds. `request_data_files` and
  `binding_data_files` are `[contracts/STATE_HARNESS_SURFACE.yaml]`, and the laid-out tree now holds that file
  beside the harness root ([`harness-request-42dcd69.json`](harness-request-42dcd69.json)). This was run locally
  in a scratch venv with l9-conformance installed at that pin (`direct_url.json` `commit_id 42dcd69a…`). The
  committed tests do **not** include it: l9-conformance@42dcd69 is not installed offline in the test
  environment, so the integration test is **NOT RUN** in CI.
- **Full `l9-conformance-run --timeout 60` at 42dcd69 on the overlaid closure:** exit 1, `overall_verdict=error`,
  24 obligations `error` and 7 `unresolved`, receipt `sha256:e53fc419…e107`
  ([`runner-42dcd69.log`](runner-42dcd69.log)). The G1 witness at 42dcd69
  ([`g1-witness-42dcd69.json`](g1-witness-42dcd69.json)) shows why. The declared surface is now laid out, and the
  driver fails one step later, on `FileNotFoundError: '<tmp>/harness/product-topology.yaml'`. That file is read at
  `driver.py:170` and no admitted field declares it as a harness input. `contracts/STATE_HARNESS_CONTRACTS.yaml`
  (`driver.py:172`) is likewise undeclared.

## Remaining gap

| # | Gap | Taxonomy class | Owner repository | Evidence |
|---|---|---|---|---|
| G1-D | No admitted declaration names the product files a conformance harness reads beyond `conformance.harness_surface_ref`. State's driver also reads `product-topology.yaml` and `contracts/STATE_HARNESS_CONTRACTS.yaml`. The closure carries only declared files (`harness_data_files_undeclared`), so State stays red at the runner. | unresolved shared semantics | Quantum-L9/.github (generic RepositorySpec declaration; issue filed by the CTO). The compiler consumer is a later lane. | `g1-witness-42dcd69.json`; `runner-42dcd69.log`; `birth-requirements.json` `conformance.unknowns` |
