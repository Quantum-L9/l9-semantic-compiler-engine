# SCE-05: v0.22.0 frozen release revision, reproducible build and installed-wheel self-host

- **Campaign:** CONSTELLATION-ADVANCE, day 2
- **Lane:** SCE
- **Package:** SCE-05 (C1)

This record is evidence, not authority. It authorizes no tag, GitHub Release or package. Publication of v0.22.0 is CA9, which is reserved. This record is kept outside the release subject on purpose: `tools/release_build.py` derives `SOURCE_DATE_EPOCH` from the commit time, so any commit, this one included, moves the artifact digests. It merges only after tag `v0.22.0` exists, because Core's release engine releases the default-branch HEAD (C1-TAG-MODE `head`).

## Frozen revision

| Field | Value |
|---|---|
| Release preparation PR | Quantum-L9/l9-semantic-compiler-engine#201 (CHANGELOG `## 0.22.0 - 2026-12-14`, release notes status, lane spec) |
| Frozen revision (merge commit of #201) | `FROZEN_SHA` |
| Version | `0.22.0` |
| Authority revision | `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b` |
| Tag `v0.22.0` | `TAG_TARGET` (must equal the frozen revision) |

## Tag mode (C1-TAG-MODE `head`)

Core's release runner checks out and releases the target's default-branch HEAD. These lines are at `Quantum-L9/l9-ci-core@a33d890e606aa124cdb366240c416a901c0ef345`:

| Location | What it does |
|---|---|
| `.github/workflows/release-runner.yml:238` | "Check out the target default branch head" |
| `.github/workflows/release-runner.yml:254` | fetches `refs/heads/${BRANCH}` |
| `.github/workflows/release-runner.yml:260` | records `commit=$(git rev-parse HEAD)` |
| `.github/workflows/release-runner.yml:269` | passes `--commit "${COMMIT}"` to the engine |

The engine CLI accepts an explicit `--commit` (`tools/l9_release/__main__.py:39`, default `HEAD`), but the dispatched runner always passes the branch head. Main must therefore stay at the frozen revision from the merge of #201 until the dispatch.

## 1. Reproducible build at the frozen revision

Command: `python tools/release_build.py --revision FROZEN_SHA --output SCE-05-release-build.json`

| Check | Result |
|---|---|
| Exit status, `identical` | `RB_EXIT`, `RB_IDENTICAL` |
| `source_date_epoch` | `RB_EPOCH` |
| Wheel `l9_semantic_compiler-0.22.0-py3-none-any.whl` | `WHEEL_SHA256` |
| sdist `l9_semantic_compiler-0.22.0.tar.gz` | `SDIST_SHA256` |
| Toolchain | `RB_TOOLCHAIN` |

## 2. Installed-wheel self-host at the frozen revision

Steps:

1. Install the wheel above into a fresh venv, non-editable. The import must resolve to `site-packages`.
2. Make a clean clone of the frozen revision.
3. Run `l9-semantic-compiler self-host --root .` in that clone.
4. Repeat from source (`PYTHONPATH=src`) and compare the two runs.

| Check | Result |
|---|---|
| Exit status, `fixed_point` | `SH_EXIT`, `SH_FIXED_POINT` |
| `proof_digest` | `SH_PROOF_DIGEST` |
| Installed output equal to source output (stdout and `diff -r` of the self-hosted trees) | `SH_EQUAL` |

## 3. Binding

Both results are bound to `FROZEN_SHA`. The engine's own artifacts at the tag (its `SHA256SUMS`) are expected to equal §1 when it builds the same commit with the same pinned backend. Any difference is reported, never reconciled by hand.
