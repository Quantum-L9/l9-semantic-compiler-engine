# v1.2.3: campaign repair (v1.2.2) and document alignment

## Why

The v1.2.1 CTO review found four blocking defects and four major issues in `campaign/CAMPAIGN_SOURCE.yaml`. v1.2.2 repaired the campaign source. v1.2.3 brings every other document in line with it. No pin, task id, acceptance case, probe or unknown id changed.

## Campaign source (v1.2.2)

| # | Defect | Repair |
|---|---|---|
| B1 | TASK-013 required 28 `SC-0NN` invariant refs and no `SC-` token in the same file; its checker had no owning task | TASK-013 owns `tools/check_product_requirements.py`; the `SC-` ban applies to the two new clauses only; `--invariant-ref-count 28` |
| B2 | No `birth_gate` producer reachable; the compiler-side `tools/run_conformance_suite.py` emits per-case outcomes only | DEC-10: `l9-conformance@b9d8153` `run_closure` and `verify_receipt` in the rehearsal venv; OPT-10B omits the claim on a recorded install failure |
| B3 | TASK-008 executed a pre-derivation suite, so TASK-010 had to refuse the receipt | Edges TASK-009 -> 007/008/011; TASK-008 re-executes the final suite; TASK-003 output is the baseline receipt |
| B4 | Subject dependency `Gate_SDK@v1` is a moving tag; the venv builder refuses it without a commit pin | EVID-011 pins `bc1c74c06d70126e82eba73c47df8f2f2af4bc2b` (subject's observed resolution, live `v1` tag, compiler test constant agree) |
| M1 | Receipts written to gitignored `.l9/` | All receipts under `docs/evidence/` and in task paths |
| M2 | D2 floor 0.95 vs hard 1.0 | Hard 1.0, no floor |
| M3 | Stale #61 ancestry and subject naming | Corrected |
| M4 | TASK-009 pre-committed "two law gaps" | Derivation count is measured; GATE-003 threshold unchanged |

Added: operating rules and scope exclusions forbidding any handwritten test of a compiled product, node, component or compiler output; EVID-012 / RISK-005 (current all-error run over the 711da68 closure); RISK-006 (network reachability of the pins).

## Documents aligned (v1.2.3)

`00`, `01`, `02`, `03`, `03A`, `05`, `08`, `10`, `12`, `13`, `14`, `16`, `17`, `README.md`, `UNKNOWNS.yaml`, `contracts/DISPLACEMENT_METRIC.yaml`, `contracts/OWNERSHIP.yaml`, `program/WORKSTREAMS.yaml`, `delegation/CTO_EXECUTION_CONTRACT.md`, `delivery/CLOSEOUT_TEMPLATE.md`.

## Proof

```bash
python scripts/validate_pack.py
make -C <Cursor-Governance> campaign-check-input INTENT=<abs>/campaign/CAMPAIGN_SOURCE.yaml
```

Both were run for this revision: pack PASS; front door `SUPPORTED`.
