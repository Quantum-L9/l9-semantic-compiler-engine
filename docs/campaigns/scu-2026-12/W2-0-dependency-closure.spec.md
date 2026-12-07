# W2-0 — Cog W2 dependency-closure census: specification

Campaign `scu-2026-12`, lane W2-0, docs, read-only. Operator decision D18 = B (2026-12-07): realize Cog
W2 compiler-first from its semantic specifications. This lane records the prerequisite state that
realization depends on.

Report: [`W2-0-dependency-closure.md`](W2-0-dependency-closure.md).

## Scope

- **(a)** RepositorySpec, WorkflowSpec and workflow-calculus schema authority in `Quantum-L9/.github`,
  at main, at the admitted baseline v3.47.0 `95015fcb`, and in the open PRs.
- **(b)** `.github` #316, the dependency target binding, including #305. Cover its current head, its
  remediation status under SF-PR-AUDIT-2026-12-06, and what admission requires, including whether it
  needs a real build witness.
- **(c)** `Quantum-L9/l9-repo-template` #82 and #83, factory compatibility.
- **(d)** `Quantum-L9/l9-conformance` #13, the core conformance profile for dependency.
- **(e)** Whether an existing Dependency-kind witness could serve as #316's real build witness without
  waiting on Cog.

## Acceptance criteria

1. Each of (a) to (e) is recorded with one of the following:
   - its exact revision or PR head SHA, authority status, acceptance evidence and a citation;
   - UNKNOWN, with the exact refusal or gap.
2. No item is called admitted unless an admitted release record says so. A merged candidate is not
   admitted semantics.
3. For (e), the candidate witness is named, or its absence is shown together with the search method.
4. The output is a prerequisite state table, with the unblocking action and owner for each dependency.

## Authority status vocabulary

- **admitted**: an admitted release record on `.github` main says "ADMITTED". The latest is v3.47.0
  (`docs/semantic-foundation/v3.47.0/README.md:2`, merged at `95015fcb`).
- **merged-candidate**: on main, with a record that says "CANDIDATE (not admitted)". Examples: v3.48.0
  and v3.49.0.
- **open-candidate**: in an open PR, with a candidate record.
- **absent**: no record at main, at the admitted baseline, or at any open PR head.

## Method

- **`.github`, read only.**
  - Read through the non-shallow authority checkout at `~/.l9/authority/.github`, where main is
    `aa10386`.
  - Open PRs are listed with `git ls-remote origin 'refs/pull/*'`. A PR with a `merge` ref is treated
    as open; one without is not, and a missing number is treated as an issue.
  - Each open head is fetched into `FETCH_HEAD` only: no branch or ref is written, and nothing is
    pushed.
  - REST is refused (HTTP 403), so PR comments, verdicts and CI are UNKNOWN unless a committed record
    states them.
  - The Foundation campaign ledger (`Cursor-Governance` `df5ad78`,
    `docs/campaigns/12-05-26/scu-2026-12/handoff/foundation.md`) supplies the SF-PR-AUDIT history.
- **`l9-repo-template`.** Attached with `add_repo` (read). Cloned, and read through REST (`issues`,
  `pulls`).
- **`l9-conformance`.** `add_repo` (read) answered "read_available … Nothing was attached". It was
  cloned anonymously. REST was refused (HTTP 403), and a push attach is outside this lane.
- **Schema search.** `git grep -lE "workflow-spec|workflow_spec|WorkflowSpec|workflow[-_ ]calculus"`
  over `semantics/` and `schemas/`, at main and at every open PR head.
- **Witness search (e).**
  - `git grep -lE '^\s*kind:\s*dependency\b' origin/main -- '*.yaml'` in this repository.
  - `git grep -lE '"kind": "dependency"|kind: dependency' origin/main -- tests`.
  - The `l9-repo-template` fixtures.
  - Each topology found is checked against #316's selection block (`binding_catalog.yaml:203-249` at
    `77b7b35`).
  - The compiler's own product was built with `pip wheel --no-deps --no-build-isolation` from a
    `git archive` of `origin/main` `40a60d0`, and compiled with `compile_product()`.

## Decisions (lane-local)

- An issue that a merged PR addresses is reported as **open** with the fix merged. Closing it is the
  owner's act.
- Where a ledger row predates a newer head, both are cited and the newer state is marked UNKNOWN. For
  example, FND-W08 names `6567e7a9` while #316's head is `77b7b35`.
- The definitional disagreement in (e) is raised as CTO-QUESTION E-1, not resolved. It concerns Gate
  actions in a dependency: the compiler's `gate_exposure` versus #316's `gate_actions` predicate.

## Verification

- Each SHA in the report was read with `git rev-parse`, `git ls-remote` or `gh api` during this lane.
  Each cited line was read at the stated revision.
- No test is added: this lane is docs only. Full suite: NOT RUN (CI).
