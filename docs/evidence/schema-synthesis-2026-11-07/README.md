# Halted schema-synthesis campaign evidence

> **Closeout (PR #26):** the halted state described below was later repaired and re-validated. See [PR26-CLOSEOUT.md](PR26-CLOSEOUT.md) for the findings matrix, exact-revision test results and the executed proof in [proof/](proof/). Statements below describe the halted snapshot only.

This folder accompanies an **as-is, incomplete, unvalidated** compiler work-in-progress. It is a handoff, not approval of a contract, a schema release, or a producer-to-consumer qualification.

- [HANDOFF.md](HANDOFF.md) identifies the known broken candidate CLI import, the halted state, previous test results and failures, and the remaining owner-controlled unknowns.
- [legacy-compatibility-report.md](legacy-compatibility-report.md) summarizes the real legacy producer and consumer experiments and their limits.
- [halted-campaign-evidence.zip](halted-campaign-evidence.zip) contains 2,136 preserved records, including raw logs, outputs, previous archives, non-admitted governance drafts, the owner-review matrix, test scripts, and exact Git bundles for the compatibility fixtures. Its `FILE-MANIFEST.sha256` records the SHA-256 of each entry. [archive.sha256](archive.sha256) records the archive's SHA-256.
- [halted-source-sha256.txt](halted-source-sha256.txt) records the exact 18 modified and untracked source/test files as they stood when halted. They were committed without changing their bytes at compiler revision `8264cb904b8f1d3c3ffb75f5ee9b98e11b2f3040`; pre- and post-commit checks are in the archive.
- [archive-build.log](archive-build.log) records the package size and a limited common-credential-pattern scan. This is not an exhaustive security review, and opaque Git bundle internals were not pattern-scanned.

## Archive layout

| Path | Contents |
| --- | --- |
| `campaign-root/` | Prior campaign logs, scripts, reports and archives; names and dates are historical, even if they say “current.” |
| `campaign-results/` | Diagnostic and qualification outputs, authority-resolution runs, compatibility experiment records, and the non-admitted governance-review materials. |
| `prior-evidence-pr-working-tree/` | A copy of the earlier `.github` evidence worktree, including any locally staged material; its presence here does not mean all of it was published to PR #210. |
| `compatibility-fixture-git-bundles/` | Git bundles and head revisions for the exact local hypothetical compatibility fixtures. |
| `terminal-test-records/` | Previously saved full test output, including failures; these precede the halted state. |
| `publication-snapshot/` | The halted code-commit ID, source-hash checks, packaging script and `git diff --check` output. |

No tests were run after the halt. Prior test passes describe earlier states and do not establish the final branch's correctness. The prepared two-run proof harness was **not executed**. The real authority-resolution grammars and governance approvals remain unavailable, and the 18 previously identified schema definitions were not generated.
