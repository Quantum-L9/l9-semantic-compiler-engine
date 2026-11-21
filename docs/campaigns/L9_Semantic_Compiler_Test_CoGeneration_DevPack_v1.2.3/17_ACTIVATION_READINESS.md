# 17. Machine-front-door readiness and exact remaining external conditions

## Checked by pack author

- Original Content-to-Record semantic specimen is byte-for-byte preserved at SHA-256 `6f77548f2a983899dbecbfdd9ae6e9f1187fe875dfb2fb9715a773b3103abbf4`.
- Compiler main at review time is `bfdb6bb66300a75942c949f18096d7b426cc063a`; PR #61 merged at this commit.
- Verified State 711da68 fixture RepositorySpec has exact `coordinate` entries for the fixture file, harness and invariants.
- Verified `.github/semantics/product_topology.schema.yaml` `product_file_resolution` requires coordinate matching. Path-only matching would conflict with that contract.
- Verified `l9-conformance` receipt schema and producer code define `observation_or_outcome.birth_gate`.
- Verified compiler `Makefile` has no `pr` target; the current Cursor-Governance `Repo.mk` includes `ops/make/publish.mk`, which does.
- Dev-pack validator checks source SHA, 12 complete unknown entries, program tasks/gates, and all files.
- v1.2.3: `l9-conformance` main = `b9d8153`, installable (pure-Python `pyproject.toml`), exposes `run_closure` over the compiler's `l9.conformance-closure/v1` and `verify_receipt`; Gate_SDK `v1` = `bc1c74c` (matches the subject's observed resolution).
- v1.2.3: `campaign-check-input` returned `SUPPORTED` (`campaign_source -> blueprint -> PEC`) on Cursor-Governance `ba82b29`.

## Not claimed by pack author

- A session-local compiler checkout, credentials, L4 release authorization or required PR checks.
- A successful execution of the State suite (EVID-012 records that a run over the 711da68 closure currently errors every case), 10 eligible AST mutants, D3>=0.5, or any passing conformance receipt.
- Actual application of two compiler-local hard constraints to `product-topology.yaml`.
- Admission of `.github` v3.40.0 or conformance profiles.
- Successful `campaign-check-input` under the **current executor** environment; it must run at activation.

## Next authorized transition

Operator adopts pack -> executor checks current Cursor-Governance `campaign-check-input` -> creates new branch -> executes TASK-001..014 and produces local-commit handoff -> authorized same CTO coordinator invokes `make pr` OUTSIDE native Program Execution when L4 and permissions permit. Not a PE task. Verify actual URL or return the exact external blocker.

On source or permission mismatch, report the precise owner/evidence and finish unaffected tasks. No circular prebuild conformance requirement, no fabricated source classifications and no request to find archived Content-to-Record code.

## Verified Native Worker Boundary

The current Program Execution compiler explicitly strips `push` and `pull_request` from all Task Card ceilings. This cannot be overridden from a source YAML. W5 therefore seals a LOCAL committed handoff; CTO uses `make pr` after PE finishes. If no CTO publication context is available, the campaign is locally executable but the overall published-PR objective remains externally blocked.
