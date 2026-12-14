# SCE-05: v0.22.0 frozen release revision, reproducible build, installed-wheel self-host and publication

- **Campaign:** CONSTELLATION-ADVANCE, day 2
- **Lane:** SCE
- **Package:** SCE-05 (C1), released under the operator's CA9 ruling

This record is evidence, not authority. It is deliberately kept outside the release subject: `tools/release_build.py` derives `SOURCE_DATE_EPOCH` from the commit time, so any commit, this one included, moves the artifact digests. It merges only after tag `v0.22.0` exists, because Core's release engine releases the default-branch HEAD (C1-TAG-MODE `head`).

**Result label: released.** v0.22.0 is tagged and published, and both verifiers pass (§4). It is not deployed.

## Frozen revision

| Field | Value |
|---|---|
| Release preparation PR | Quantum-L9/l9-semantic-compiler-engine#201 (CHANGELOG `## 0.22.0 - 2026-12-14`, release notes status, lane spec) |
| Frozen revision (squash-merge commit of #201) | `a44887207b2aa2b7b27acfd88984f68a23fc82c4` |
| Version | `0.22.0` |
| Authority revision | `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b` |
| Tag `v0.22.0` | annotated tag object `0ec3d4f490888ffafef21db10f6a5e936fbd6ede`, which peels to `a44887207b2aa2b7b27acfd88984f68a23fc82c4` |
| GitHub Release | https://github.com/Quantum-L9/l9-semantic-compiler-engine/releases/tag/v0.22.0 (not a draft, not a prerelease) |
| Release run | `Quantum-L9/l9-repo-template` `release-schedule.yml` run `49375687997`. It was dispatched by the master session under CA9 and completed `success` (discover, release, result) |

Main was held at the frozen revision from the merge of #201 until the tag existed.

## Tag mode (C1-TAG-MODE `head`)

Core's release runner checks out and releases the target's default-branch HEAD. These lines are at `Quantum-L9/l9-ci-core@a33d890e606aa124cdb366240c416a901c0ef345`, and the same lines are at the runner revision the factory pins, `56e9c493bd5690f916b07c67ceea07322797a841`:

| Location | What it does |
|---|---|
| `.github/workflows/release-runner.yml:238` | "Check out the target default branch head" |
| `.github/workflows/release-runner.yml:254` | fetches `refs/heads/${BRANCH}` |
| `.github/workflows/release-runner.yml:260` | records `commit=$(git rev-parse HEAD)` |
| `.github/workflows/release-runner.yml:269` | passes `--commit "${COMMIT}"` to the engine |

The engine CLI accepts an explicit `--commit` (`tools/l9_release/__main__.py:39`, default `HEAD`), but the dispatched runner always passes the branch head.

## 1. Compiler self-qualification at the frozen revision

**Reproducible build.** Command: `python tools/release_build.py --revision a44887207b2aa2b7b27acfd88984f68a23fc82c4`.

| Check | Result |
|---|---|
| Exit status, `identical` | `0`, `true` |
| `source_date_epoch` | `1797274655` |
| Wheel `l9_semantic_compiler-0.22.0-py3-none-any.whl` | `sha256:874ada5b88292ec6da1c244ad7f0ef20c78b53599ab370eabe900df836dd9fcd` (both builds, and a third rebuild) |
| sdist `l9_semantic_compiler-0.22.0.tar.gz` | `sha256:4fcb52040c390eed2e81010ecbd80fac05d29c15132d2d584ebf42472eb14a88` (both builds, and a third rebuild) |
| Toolchain | Python 3.13.18, pip 26.2.2, `setuptools==84.1.0`, `wheel==0.46.2` |

**Installed-wheel self-host.** The wheel above was installed non-editable into a fresh venv; the import resolves to `site-packages`. Then `l9-semantic-compiler self-host --root .` ran on a clean clone of `a4488720`.

| Check | Result |
|---|---|
| Exit status, `fixed_point` | `0`, `PASS` |
| `proof_digest` | `sha256:4b3ff21bf561ca0bf54cc251169df5bb1ac3d3e7dc19bf714641250fe17e3e12` |
| Installed output equals the source run (`PYTHONPATH=src`) | stdout byte-identical; `diff -r` of the two self-hosted trees is empty |

## 2. Release engine trial at the frozen revision

These steps follow skill `l9-release-publication`.

**Preconditions, all passed.**

- (a) Core's runner (`tools.l9_release.runner members` at the pinned `c11817bc2113472037ee8c1716337f841f8f203f`) lists `l9-semantic-compiler-engine` as a candidate.
- (b) `.l9/release.json` is a valid `l9.release/v1` declaration: `python-uv`, `pyproject.toml`, `CHANGELOG.md`, no major tag.
- (c) The checkout is at the main tip `a4488720`.
- Version `0.22.0` is above `v0.21.0`, and `## 0.22.0 - 2026-12-14` is present.

**Plan.** Exact tag `v0.22.0` at `a4488720`; the tag, the GitHub Release and the assets are all outstanding.

**Trial.** `make release DRY_RUN=1` ran inside the Python 3.12 sandbox image `l9-ci-toolchain:core-c11817bc2113`. It exited 0: the make-v1 phases passed, and the build was "reproducible across 2 rounds".

- wheel: `874ada5b88292ec6da1c244ad7f0ef20c78b53599ab370eabe900df836dd9fcd`
- sdist: `e97c7f7d143c467eb64c231effeb0ae2091e93b4be5f9859be0cc3a4ccd41253`

A first trial attempt run from a git worktree refused before building ("origin '' … is not a GitHub repository"). The worktree's `.git` points into a parent clone that the container did not mount. The trial was repeated from a standalone clone at the same commit.

## 3. Published artifacts compared with the compiler's own build

| Asset | Published (GitHub Release) | Engine trial | Compiler `tools/release_build.py` | Verdict |
|---|---|---|---|---|
| wheel | `sha256:874ada5b88292ec6da1c244ad7f0ef20c78b53599ab370eabe900df836dd9fcd` | same | same | **identical** across all three |
| sdist | `sha256:e97c7f7d143c467eb64c231effeb0ae2091e93b4be5f9859be0cc3a4ccd41253` | same | `sha256:4fcb52040c390eed2e81010ecbd80fac05d29c15132d2d584ebf42472eb14a88` | **differs**, by serialization |
| `l9-release.json` | `sha256:08dcdcc846e01fd3deb0f6a46ead1d6e2eea3f754f64072e1318ca7f06dc8875` | n/a | n/a | engine record |
| `SHA256SUMS` | `sha256:3879bb5b273f5d05e39aec63fd3d10465b16db64a4f0e1e079de74601a118d48` | n/a | n/a | engine record |

**Why the sdist differs.** This is recorded, not reconciled. Both tools build the sdist from the same commit, with the same pinned backend and the same commit-time epoch. Each tool is reproducible across its own two rounds. But each tool serializes the archive its own way, and the tools are separate:

- The compiler's `tools/release_build.py` rewrites the sdist with its own canonical form (sorted members, mtime = epoch, uid/gid 0 with empty owner names, gzip header mtime = epoch and empty file name; `canonicalize_sdist`).
- Core's engine produces and publishes its own reproducible sdist.

The published sdist is the engine's, and it equals the engine trial byte for byte. The wheels agree everywhere. The difference is a property of two release tools, not of the released tree.

## 4. Verification of what was published

| Verifier (skill `l9-release-publication`) | Status |
|---|---|
| `verify_release_tag.py --remote Quantum-L9/l9-semantic-compiler-engine --tag v0.22.0 --kind any --peeled-commit a44887207b2aa2b7b27acfd88984f68a23fc82c4 --require-remote` | `MATCH`: `remote_kind: tag`, `remote_ref_target 0ec3d4f490888ffafef21db10f6a5e936fbd6ede`, `remote_peeled a44887207b2aa2b7b27acfd88984f68a23fc82c4` |
| `verify_github_release.py --remote Quantum-L9/l9-semantic-compiler-engine --tag v0.22.0 --peeled-commit a44887207b2aa2b7b27acfd88984f68a23fc82c4` | `RELEASE_VERIFIED`: assets `SHA256SUMS`, `l9-release.json`, wheel and sdist; not a draft, not a prerelease |

## 5. Compiler capability gained (v0.22.0)

Any node compiled with v0.22.0 can now realize:

- the admitted `l9.fixture-ir/v2` (conformance-closure@2), including fixture idempotency context carried to the driver;
- `product_authored_source` provenance;
- the `consumer_owned` composition root at v3.58.0.

It also gains the narrowed exception boundaries from #195. All of this is in a published, verified, reproducible release, where v0.21.0 carried none of it.
