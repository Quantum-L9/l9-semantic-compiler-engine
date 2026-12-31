# CORE-C4: a refused behavior says what to correct

Brief-SHA256: 080dfdc99b4c13a3af7356db8bbdc5b015ca11de7abcdf51a8fcbe80daf76e54

Work package C4 of the semantic expression and compiler pack (Cursor-Governance#2477). Base: `4828e6a`.

## Dispositions

| Finding | On main | Now |
|---|---|---|
| CG-2 | The compiler computes whether a digest step needs `undigestible` and refuses. The report listed names; the reason stood in one output file, or named the rule without the step | **Corrected.** Each refused contract is reported with its document, rule, place, line, step, state (`missing` or `superfluous`) and, when missing, the values RFC 8785 can refuse. When superfluous, it says whether the outcome is then selected nowhere |
| SCE-5 | The reason was the first broken rule, a consequence in the case found | **Corrected.** The reason names every broken rule, what to correct first. What only follows is marked with its cause |
| RC-7 | `projection_compilation: {status: declared}` without an output was planned as `not_declared` | **Corrected.** `repo-contracts` and `repo-contracts --check` are `refused`, exit 2, and name `projection_compilation.outputs` |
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
5. **RC-7 refuses the command** (CTO decision SCEF-M21 on audit finding F278-1; it replaces an earlier decision that
   refused only the projection block). With and without `--check`, a projection that is declared without an output ends
   with `status: refused` and exit 2, and the report names the field. The documents do not depend on the projection, so
   they are still written or compared; `documents` says `emitted`, `current` or `drift`. Only this contradiction does
   that: `diagnostics.reason` is `declared_without_output`. Only a list with an entry declares an output. A missing key, an
   empty value and a wrong type are the same contradiction (CTO decision SCEF-M37 on audit finding F278-2). Every
   other projection keeps exit code, status and bytes. No repository gets an exception.
6. No decision record: nothing here changes meaning, so ADR 0040 is not used.

## Acceptance

- **AC-1** The table above, and the replays below.
- **AC-2** With the source of main, the new tests fail: 26 of 27. The one that passes is the control, a declared
  projection that has an output.
- **AC-3** Each node of five synthetic documents was deleted once and replaced four times, and the refused attempts of the
  independent witness were added: 9,776 documents. Main and this branch find the same rules in the same order in all.
- **AC-4** Core attempt 3 (29 files) and service attempt 5 (53 files) have the stored bytes, and so have their product
  models, implementation models and repository documents. Two reports differ from the stored ones, both on purpose:
  `repo-contracts` is refused for both (RC-7) and still writes these documents, and `implementation-build` of attempt 5 explains its blockers.
- **AC-5** ruff, mypy and the test modules that own the change pass. Two existing assertions fix the exact old
  diagnostics; both are untouched and pass.

- **AC-6** (F278-1) `repo-contracts` was run on main and on this branch: write, `--check`, and `--check` against a missing
  directory. This repository's own pack, the State specimen (no projection declared) and the W2 pack (projection with
  outputs) give the same report, exit code and files.

## Who is refused now

A pack with `projection_compilation: {status: declared}` and no output. Found by code search of the organization, which reads
default branches only, and by the findings of the qualification:

- Advertising-Bot (RC-7 names it) and the packs of the independent witness, Engagement-Bot.
- Cursor-Governance, `skills/l9-architecture-expression/tests/fixtures/node`: a test fixture. With a lock it was `emitted` and
  is now refused. The skill does not run `repo-contracts`, but its example shows the contradiction to authors.

A birth that runs `repo-contracts` and checks its exit code now stops at such a pack.
The correction is one line for the author: name the outputs, or state that none is declared.

## Behind the refusal of the revised service

Diagnostic only, never product output: attempt 8 in a scratch copy, without the two superfluous outcomes and with the
digests of the two documents and of the topology bound again.

| Stage | Result |
|---|---|
| port-realize, product-lock, product-build | pass |
| implementation-build | unresolved: this command cannot be given the consumed core (RC-5). It is the one cause; all other blockers follow |
| package-build | pass, all 21 operations generated |
| repo-contracts | refused, exit 2, until the projection names an output or says that none is declared (RC-7); its documents are written |
| birth-closure, factory handoff | pass |
| birth-closure in strict mode | refused: not defined for a service (RC-6) |

So nothing unknown stands behind it. RC-7 is one line for the author to correct, and the other two refusals are known
findings of other work packages. The conformance run, the tests on PostgreSQL and the started process were not run.
