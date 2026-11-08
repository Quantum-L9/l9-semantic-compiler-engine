# PR #26 closeout: candidate implementation evidence

Contract `L9-SCE-PR26-CLOSEOUT-01`. This file supersedes nothing in
[`HANDOFF.md`](HANDOFF.md), which stays as the historical record of the halted
state. It records what the closeout changed and what was run against the exact
code revision.

**Verdict: candidate implementation complete and ready for review only.** This
is not canonical schema synthesis, admission, registration, producer/consumer
qualification, legacy compatibility, or production readiness. No
`Quantum-L9/.github` file, release inventory or schema registration was changed.

## Revisions

| Role | Revision |
|---|---|
| Halted PR head (start) | `b0602e5b292c96fef1eedaa7a65c5244f7aca45f` |
| Preserved halted source | `8264cb904b8f1d3c3ffb75f5ee9b98e11b2f3040` |
| Historical compiler baseline | `943db9a462d35ba66771a700ece77c746295f591` |
| **Tested code revision** | `5639d7d9bf54dc1bd8985aab1002aff4332c3832` |
| Real `.github` candidate (read-only) | `290bcd90378577392640cea9c6053c178423f0da` |

Commits after the tested code revision touch only `docs/` and remove a
hook-written report. `git diff 5639d7d..HEAD -- src tests` is empty, and that
is checked at publication.

## Findings and dispositions

| # | Finding | Owner | Disposition |
|---|---|---|---|
| F1 | `schema-synthesize` imported removed `synthesize_candidate_pair` outside its error handler; every call raised `ImportError`; `make check` failed (mypy) | compiler CLI | **Fixed** `4b38f83`. The CLI calls the single public `synthesize_candidate(request)`, which resolves and pin-verifies internally. The pre-resolved assembler stays private. Regressions fail at `b0602e5`. |
| F2 | Unexpected exceptions at both candidate CLI boundaries could become tracebacks | compiler CLI | **Fixed** `4b38f83`: typed `INTERNAL_FAILURE`, exit 2, no schemas, no input echo. |
| F3 | PyYAML constructor errors (`!!bool maybe`, `!!timestamp x`, `!!int ""`) escaped the request parser, the authority preflight, `CandidateCanonicalAuthority.load` and the governance parser untyped | candidate parsers | **Fixed** `5639d7d`; 20 regressions. |
| F4 | A non-string manifest path went into diagnostics raw; the CLI error emitter crashed with a traceback (exit 1) | candidate authority + CLI | **Fixed** `5639d7d`: type-only path diagnostics, plus a typed placeholder for any unencodable diagnostics; 5 regressions, including a real CLI subprocess. |
| F5 | Two shared-container guards patched `select_records` on the alias module, which the implementation never calls, so they were vacuous | test defect | **Fixed** `89fbdcb`; a new test proves the patched call site is reached. |
| F6 | The real `.github@290bcd90` candidate test was hard-wired to a sandbox path and always skipped | test/environment defect | **Fixed** `89fbdcb`: documented optional integration via `L9_CANDIDATE_AUTHORITY_ROOT`. It **passes** against `290bcd90` here, and skips with a stated reason when unset. |
| F7 | Recorded legacy-marker collision not kept as a test | negative control | **Added** `3fad312` (`tests/test_candidate_legacy_collision.py`), without changing the legacy interpreter. |
| F8 | Prepared proof harness never executed; defects D1, D3–D8, D10 | evidence | **Repaired** (`proof/`) and **executed** twice against `5639d7d`. |
| F9 | README named the removed API | docs | **Fixed** `abeacec`. |
| F10 | Coverage gaps: dropped/unrelated source pins; malformed and multi-document governance/authority YAML; wrong merge strategy or `composes`; tree-size and node-count limits never exercised | coverage | **Added** `5639d7d` (10 tests). |
| F11 | `verify_candidate_pair` accepts arbitrary provenance content once the manifest is recomputed | by design | **Not changed.** It is a structural self-consistency check only. Now proven by a recorded redigested-tamper control that reports `authenticity: not_established`. |
| F12 | Some older tests assert only the base `SemanticCompilerError` (`test_source_coordinate_mismatch_fails`, `test_grammar_coordinate_independently_matched`, three grammar-syntax tests) | weak assertions | **Residual.** They still fail closed. Tightening is optional follow-up and needs no semantic decision. |
| F13 | Hook committed `reports/end-session/...` onto the branch | scope | **Removed** `62d11bc`, following precedent `baa6705`. |
| F14 | SonarCloud "analysis failed" | external service | **Not this PR's.** The same result appears on `main`, on `943db9a` and on PRs #20–#27. The Sonar project setup is outside this repository, and the public API exposes no issues for PR #26. |
| F15 | "Analyze (central Core)" failed at `b0602e5` | CI | It was F1 (`make check` mypy). **Green** at `abeacec`. |

## Review threads (all seven, `github-code-quality`)

| Thread | Finding | Disposition |
|---|---|---|
| `test_schema_candidate_v2.py:121` | over-arity call | Fixed. Keyword-only parameters asserted from the signature, plus a runtime `TypeError` call via `*args`. |
| `test_candidate_authority.py:360` | side effect in assert | Fixed: `open()` moved out of the assert. |
| `test_candidate_authority.py:366` | side effect in assert | Fixed: `load()` moved out of the assert. |
| `test_schema_candidate_synthesis.py:213` | redundant comparison | Fixed: non-mutation compared against an independent digest snapshot taken before synthesis. |
| `experimental/grammar_projection.py:9` | unused import | Fixed: the intentional `select_records` re-export is declared in `__all__`. |
| `test_candidate_authority.py:273` | mixed import styles | Fixed: one import style. `_sibling` is patched in `engine.registry`, where the inherited call sites resolve it. CodeQL's suggested `candidate._sibling` target does not exist and would have made the test vacuous. |
| `test_experimental_grammar_projection.py:14` | mixed import styles | Fixed, and exposed F5. |

## Commands, exit codes and counts

Run in this container with `.venv` (Python 3.12, ruff 0.16.1, mypy 2.3.0,
pytest 9.1.1, matching `requirements-ci.txt`).

| Command | Revision | Exit | Result |
|---|---|---|---|
| `make validate PYTHON=.venv/bin/python` | `b0602e5` | 0 | seeds valid |
| `make check PYTHON=.venv/bin/python` | `b0602e5` | 2 | mypy: `synthesize_candidate_pair` missing |
| `pytest -q tests` | `b0602e5` | 1 | 33 failed, 929 passed, 1 skipped |
| `make validate PYTHON=.venv/bin/python` | `5639d7d` | 0 | `PASS: seed contracts structurally valid` |
| `make check PYTHON=.venv/bin/python` | `5639d7d` | 0 | ruff check, ruff format --check, mypy (53 files) clean |
| `L9_CANDIDATE_AUTHORITY_ROOT=<290bcd90 checkout> pytest -q -rs tests` | `5639d7d` | 0 | **1018 passed, 0 failed, 0 skipped** |
| `pytest -q -rs tests -k real_pinned_candidate` (variable unset) | `5639d7d` | 0 | 1 skipped with stated reason (`L9_CANDIDATE_AUTHORITY_ROOT not set`) |
| Base `943db9a` test suite, unmodified, against `5639d7d` `src/` | `5639d7d` | 0 | **350 passed** (the 350 baseline tests, unchanged) |
| `git diff --stat 943db9a..5639d7d -- passes/projection.py engine/selectors.py engine/registry.py engine/compiler.py` | — | 0 | empty. `composition` has no separate module. |

`make test` is `pytest -q tests`. The table runs it with `-rs` to record skips.
`make setup` was not re-run: the venv already held the pinned toolchain.

## End-to-end proof (`proof/candidate-proof-runs-5639d7d.zip`)

The raw captures from both runs are 317 files: every command's argv,
environment, stdout, stderr and exit code, plus inputs, outputs, bundles,
`summary.json` and `environment.json`. They are kept byte-exact in
`proof/candidate-proof-runs-5639d7d.zip`, whose SHA-256 is
`2b5dba18688c3cb36d0b9b4d03d5468d50f4f14adf40a7ad19c2208c331c2d04` (recorded
in `.zip.sha256`). `.MANIFEST.sha256` lists the SHA-256 of each file;
`sha256sum -c` passes after `unzip`. They are archived rather than committed
loose because the repository's formatters (end-of-file fixer, Biome JSON
format) would rewrite canonical compact JSON and raw stdout, which would change
the very bytes the digests below attest to.

Two independent harness invocations (`run-1`, `run-2`), each spawning two
`schema-synthesize` processes, against a clean clone at `5639d7d`:

| Output | SHA-256 (all four processes) |
|---|---|
| complete stdout | `sha256:5778277954687666950c5a27b5fe79477e5e4fbd1412ea06dcabb8a16b788d6d` |
| `projection_schema` | `sha256:5533dc9a2c62dd0ea3e769f86927648a9f93a634b038c10a97a5d5a27cd3dc96` |
| `composition_schema` | `sha256:861038d17bbe02fadcbc9b30ca1a15cd03f52f20e4d85e6c1796bd0367d0c46c` |
| `provenance` | `sha256:012b64233d8591169a3b8f314b36adf6c406045fa3baa1ff59bd7f76810e7f4d` |

Both runs used the same synthetic Git objects: authority S0
`8913dbbc58f1467c7418f8a4c4008f7cba68c1a0`, governance G1
`947329a2e95dd861fb885d92fefccf9bb7e7b0ef` and G2
`7c127bd0aaa18f2ee5eb33da24418bd899d1d3c7`. Each document matches both digest
manifests. Provenance records compiler revision `5639d7d…` (caller-asserted)
and the exact input pins. The CLI subprocesses imported the clone's `src/`.

- **`schema-candidate-check`:** original pair exit 0; old-digest tampered schema
  and provenance exit 2 (`REVISION_MISMATCH`); redigested tamper exit 0 with
  `authenticity: not_established`. Check success is therefore not
  authenticity, admission or consumer qualification.
- **Synthetic negative controls:** all failed closed with zero schemas, each for
  its own reason.
  - Exit 2, `REVISION_MISMATCH`: stale source (`source.source_digest`), wrong
    selector digest, ref and path (`selector_model.*`), reversed order
    (`source_order`).
  - Exit 3, unknown: absent grammar (early gate, proves no binding) and unbound
    grammar ref (missing independent grammar pin).
- **Real `.github@290bcd90`:** profiles, four sources and the selector model
  resolve. Blob hashes are confirmed by `git show`, and profile digests are
  recomputed by an independent PyYAML parse. With grammars empty: exit 3, early
  gate. With a placeholder grammar: exit 3 `UNRESOLVED_REFERENCE` on the absent,
  owner-controlled operation document. **No real schema is produced.**

Determinism here means identical bytes across fresh processes in one
environment, not cross-platform reproducibility. Digests are self-consistency,
not signatures.

## Historical v1 compatibility evidence

- The legacy modules are byte-unchanged since `943db9a`: `passes/projection.py`,
  `engine/selectors.py`, `engine/registry.py` and `engine/compiler.py`.
  So are `engine/loader.py` and `passes/validate.py`. `cli.py` adds three
  subcommands and widens one import line; no existing subcommand changed.
- The unmodified base `943db9a` suite passes against the new `src/` (table above).
- The legacy-marker collision is pinned as a negative control:
  - the legacy resolver still locates it, and the v1 interpreter still
    under-validates it (characterized, not changed);
  - the candidate validator and the real `schema-candidate-check` reject it,
    even with a recomputed manifest;
  - synthesized pairs never carry the marker.
- This is **not** old/new producer-consumer compatibility proof. The recorded
  consumer `BUNDLE_VERIFIED` / candidate-mode exit 5 hazard still stands for any
  v2 registration.

## Owner-controlled blockers (unchanged, not fabricated)

1. Owner-reviewed field grammars for `invariants`, `contracts`,
   `authority_model` and `artifact_model`, and the governed operation, dialect
   and bindings documents at a governance revision. The real-authority control
   stops exactly there.
2. A reviewed synthesis operation and dialect/compatibility boundary.
3. The 18 missing projection/composition schema definitions: not generated.
4. A reviewed external protocol boundary plus real old/new producer and consumer
   negative replay, including legacy-marker masquerades, before any v2
   registration.
5. Independent consumer replay, selection equivalence, forbidden criteria and
   identity-conflict checks: listed as `not_evaluated` in every candidate's
   provenance.
