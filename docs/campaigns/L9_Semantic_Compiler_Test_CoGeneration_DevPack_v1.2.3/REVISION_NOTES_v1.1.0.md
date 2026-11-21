# Revision notes v1.0.0 → v1.1.0

## What the revision was for

v1.0.0 described a capability spread across five repositories, had no executable campaign artifact, and could converge without ever measuring whether hand-written tests had been displaced. This revision keeps the useful design work, moves all of it inside the compiler, and makes the intent measurable.

## Finding-by-finding

| Finding | Resolution in v1.1.0 | Where |
|---|---|---|
| **C-01** no displacement metric | D1 assertion coverage, D2 hand-written displacement, D3 mutation kill, with baseline measured at 22/27 | `00`, `10`, `contracts/DISPLACEMENT_METRIC.yaml`, cases D-001…D-008 |
| **C-02** compiler cannot be its own subject | Measurement subject declared as the vendored `l9-state-202a630` node with the `711da68` driver; self-application recorded as `UNK-011` | `00` §0.2, `05` §5.4, `campaign` TARGET-001 |
| **C-03** no campaign artifact | `campaign/CAMPAIGN_SOURCE.yaml` in campaign-source.v2, 6 waves, 14 tasks, 6 gates, accepted by `make campaign-check-input` (`SUPPORTED`) | `campaign/`, `16` |
| **C-04** birth-ready re-derives passability | Birth-ready consumes `observation_or_outcome.birth_gate`; four typed refusals; no local recomputation | `08` §8.3, TASK-010 |
| **C-05** derived fixtures have no derivation identity | `derivation_profile_ref` + digest, staleness refusal | `06` §6.4, TASK-006 |
| **C-06** predicate cannot see what it enforces | Post-write readback over the bytes on disk, `closure_readback_mismatch`, no repair | `08` §8.2, TASK-011 |
| **C-07** fixture refs need a coordinate the schema lacks | Interim declared-mapping then single-match path resolution with ambiguity refusal; upstream gap kept open as `UNK-007` | `06` §6.5, TASK-012 |
| **C-08** three authority coordinates | One declared ceiling `candidate_authority_rehearsal` on the v3.40.0 candidate; admission timing `UNK-008` | `03` §3.2, `campaign` DEC-07 |
| **C-09** three bars for one claim, canonical-looking ID | Two compiler-local hard constraints, no `SC-` token, `invariant_refs` untouched at 28 | `04`, `contracts/SC-TEST-BUNDLE-001…` |

## What is new, not merely corrected

The campaign now has a starting measurement rather than a promise: 31 laws, 74 cases, 22 of 27 executable laws asserted, five named laws with no assertion, and three of those five probably misclassified. It has a first integration task whose only job is to make the rendered suite actually run, because a suite that cannot run is not evidence of executability. It has a mutant set declared before any run, so D3 cannot be chosen after seeing which mutants die. And it has a register of twelve unknowns, each with an owner, a resolution method and a statement of why the campaign cannot close it.

## What the revision deliberately did not do

It did not add a second subject to improve the numbers. It did not reclassify the subject's laws to raise D1. It did not weaken the birth gate to avoid an absent receipt. It did not add the missing `coordinate` field to a schema owned by another repository. Each of those would have produced a better-looking pack and a worse one.
