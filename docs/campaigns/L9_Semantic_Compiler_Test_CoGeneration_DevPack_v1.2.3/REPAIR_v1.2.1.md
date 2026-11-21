# v1.2.1 — three activation repairs to v1.2.0

v1.2.0 passes its own `scripts/validate_pack.py` (43 files, 87 cases, 24 probes, 12 unknowns, 0 blocking) and is **rejected** by the native front door. This file records the rejection, the minimal repair, and the two commands that prove the difference.

## Rejection 1 — schema enum

```
reason:
  campaign source failed schema validation:
  - metadata.status: 'activation_ready_candidate_rehearsal' is not one of
    ['operator_intake', 'registered', 'owner_converged', 'withdrawn']
```

Readiness is a property argued in `17_ACTIVATION_READINESS.md`; `metadata.status` is a workflow state with a closed vocabulary. Repaired to `operator_intake`, which is the true pre-activation state and does not assert a convergence the operator has not performed.

## Rejection 2 and 3 — evidence causality

```
reason:
  evidence causality failed:
  - task TASK-004 lists EVID-003 as input evidence, but no earlier task can record EVID-003
    available (collected by TASK-005, TASK-006, TASK-007, TASK-009, freshness collect_at_gate)
  - task TASK-007 lists EVID-004 as input evidence, but no earlier task can record EVID-004
    available (collected by TASK-006, TASK-008, TASK-009, freshness collect_at_gate)
```

Both tasks are in W1/W2 and both cited evidence first collected by a peer or later task in the same wave. Repaired by binding both to `EVID-002` (subject law index, case dispositions and per-law assertions, collected by TASK-003 in W0), which is the evidence both tasks actually consume: TASK-004 traces rendered tests to subject cases, TASK-007 builds per-law coverage rows from the subject's law index.

## The exact diff

| File | Line | From | To |
|---|---|---|---|
| `campaign/CAMPAIGN_SOURCE.yaml` | `metadata.status` | `activation_ready_candidate_rehearsal` | `operator_intake` |
| `campaign/CAMPAIGN_SOURCE.yaml` | TASK-004 `input_evidence_ids` | `EVID-003` | `EVID-002` |
| `campaign/CAMPAIGN_SOURCE.yaml` | TASK-007 `input_evidence_ids` | `EVID-004` | `EVID-002` |

Nothing else changed: same 43 content files, same 87 acceptance cases, same 24 probes, same unknowns, same tasks, same gates, same pins.

## Proof

```bash
python scripts/validate_pack.py
make -C <Cursor-Governance> campaign-check-input INTENT=<abs>/campaign/CAMPAIGN_SOURCE.yaml
```

v1.2.0: pack PASS, front door `PE_CAMPAIGN_INPUT_REJECTED`.
v1.2.1: pack PASS, front door `SUPPORTED` — `route: campaign_source -> blueprint -> PEC`.

## Why the pack validator did not catch it

`scripts/validate_pack.py` checks the pack's own shape: manifest digests, unknown completeness, task paths, validation commands, lane acyclicity. It does not load the native campaign-source schema and does not model evidence causality across waves. A pack can therefore be internally perfect and still be unactivatable. Recommendation for v1.3.0: make the native `campaign-check-input` a required line in the pack's own CI or in `validate_pack.py`, so this class of drift is caught by the artifact rather than by the operator.

## What is still external

Nothing in this repair touches the genuine external conditions: session-local checkout and credentials, L4 authorization, required PR checks, runtime execution of the State suite, mutant eligibility, and the admission of v3.40.0. Those remain exactly as `03A_UNKNOWN_DISPOSITION_LEDGER.md` states them, and none of them is a reason to edit the campaign source.

## Version identity

The pack wrapper is 1.2.1. The campaign source keeps its own `metadata.campaign_id` and `metadata.version: 1.2.0`, because three lines changed and re-identifying the campaign would break traceability to the artifact you reviewed. `REVISION_NOTES_v1.2.0.md` and `17_ACTIVATION_READINESS.md` remain accurate as written; only the front-door preconditions moved.
