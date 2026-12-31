# CORE-C4: a refused behavior says what to correct

Brief-SHA256: 080dfdc99b4c13a3af7356db8bbdc5b015ca11de7abcdf51a8fcbe80daf76e54

Work package C4 of the semantic expression and compiler pack (Cursor-Governance#2477). Base: `4828e6a`.

## Dispositions

| Finding | On main | Now |
|---|---|---|
| CG-2 | The compiler computes whether a digest step needs `undigestible` and refuses. The report listed names; the reason stood in one output file, or named the rule without the step | **Corrected.** Each refused contract is reported with its document, rule, place, line, step, state (`missing` or `superfluous`) and, when missing, the values RFC 8785 can refuse. When superfluous, it says whether the outcome is then selected nowhere |
| SCE-5 | The reason was the first broken rule, a consequence in the case found | **Corrected.** The reason names every broken rule, what to correct first. What only follows is marked with its cause |
| RC-7 | `projection_compilation: {status: declared}` without an output was planned as `not_declared` | **Corrected.** The projection is `refused` and the field is `projection_compilation.outputs` |
| RC-8 | `node-build` on another kind called admitted input a candidate, or listed blockers | **Corrected.** `node-build` and `package-build` name the kind and the command that applies |

The rule about `undigestible` is unchanged. An author still has to state the outcome, because only the author knows it.

## Decisions

1. **The report is new, the verdict is not.** No rule was added, removed or relaxed for a behavior contract.
2. **A consequence is marked only where the checker's own reading makes it one:** a name of a refused read, a mismatch
   with a sort nobody declares, what stands in a superfluous branch, a verdict on a digest of an unreadable value, and the
   effects of a document that holds both boundaries. Everything else is a cause, also when it may not be.
3. **What was not judged is said.** Broken names keep steps from being judged, and any violation keeps usage from it.
4. **The new facts stand beside the existing ones.** `diagnostics.refused`, `diagnostics.blockers` and
   `realization_blockers` keep their form. New are `diagnostics.behavior_contracts` and `blocker_diagnostics`, and only a
   refused build has them.
5. **RC-7 refuses the projection, not the documents.** A malformed projection never stopped `repo-contracts`
   (`_repository_projection`), and a contradictory one is no worse. The exit code stays 0; `projection.status` is `refused`.
6. No decision record: nothing here changes meaning, so ADR 0040 is not used.

## Acceptance

- **AC-1** The table above, and the replays below.
- **AC-2** With the source of main, the new tests fail: 26 of 27. The one that passes is the control, a declared
  projection that has an output.
- **AC-3** Each node of five synthetic documents was deleted once and replaced four times, and the refused attempts of the
  independent witness were added: 9,776 documents. Main and this branch find the same rules in the same order in all.
- **AC-4** Core attempt 3 (29 files) and service attempt 5 (53 files) have the stored bytes, and so have their product
  models, implementation models and repository documents. Two reports differ from the stored ones, both on purpose:
  `repo-contracts` refuses their projection (RC-7), and `implementation-build` of attempt 5 explains its blockers.
- **AC-5** ruff, mypy and the test modules that own the change pass. Two existing assertions fix the exact old
  diagnostics; both are untouched and pass.

## Behind the refusal of the revised service

Diagnostic only, never product output: attempt 8 in a scratch copy, without the two superfluous outcomes and with the
digests of the two documents and of the topology bound again.

| Stage | Result |
|---|---|
| port-realize, product-lock, product-build | pass |
| implementation-build | unresolved: this command cannot be given the consumed core (RC-5). It is the one cause; all other blockers follow |
| package-build | pass, all 21 operations generated |
| repo-contracts, birth-closure, factory handoff | pass |
| birth-closure in strict mode | refused: not defined for a service (RC-6) |

So nothing new stands behind it. The revised service comes exactly as far as attempt 5, and both remaining refusals are
known findings of other work packages. The conformance run, the tests on PostgreSQL and the started process were not run.
