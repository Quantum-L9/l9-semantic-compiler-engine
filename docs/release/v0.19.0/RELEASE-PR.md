## Release

Version: `v0.19.0` (previous: none. This is the first formal release. `6fa635d` is the interim exact-commit factory pin.)
Bump rationale: minor, because DEP-C adds kind-aware binding selection and birth closure with a typed Dependency refusal. The change is additive: the realized Node is byte-identical to 0.18.0 apart from the version stamp, and birth-closure evidence gains the additive G1-C `data_files` field and its typed unknown (NODE-IDENTITY.md).

## Changelog

### Added
- Kind-aware target-binding selection and birth closure; a typed refusal for a Dependency product with no admitted binding (lane DEP-C). This is machinery only: nothing is admitted and nothing is operationally verified (RELEASE-NOTES sections 2 and 3).
- `tools/release_build.py`: builds the wheel and sdist twice from one commit and records `l9.semantic-compiler.release-build/v1`.
- `tests/test_release_identity.py` and `tests/test_release_build.py`, both in `repo-test-fast`.
- `docs/release/v0.19.0/`: lane spec, release notes, Node identity proof, harness and record.
### Changed
- Version `0.18.0` to `0.19.0` (`pyproject.toml`, `SemanticCompiler.version`).
- Build backend pinned exactly: `setuptools==80.9.0`, `wheel==0.45.1` (was `setuptools>=75`, `wheel`).
- CHANGELOG `## Unreleased` moved under `## 0.19.0 (DATE-AT-TAG)`. The date is written at tag time, and the identity test refuses the placeholder when tagging.
### Fixed
- Release artifacts are byte-reproducible. F02 had found wheel zip bytes differing across rebuilds.
### Removed or deprecated
- None.
### Breaking
- None for Node products. A Dependency product now fails closed with a typed refusal; before, Dependency was not a supported kind.

## Risk

- [ ] Low: patch, no interface change
- [x] Medium: minor, additive interface change
- [ ] High: breaking change or migration required

Downstream consumers affected: `Quantum-L9/l9-repo-template`, which pins `6fa635d` and moves to `v0.19.0` after the tag.
Rollback tag: none exists (first release). Rollback is the `6fa635d` exact-commit pin.

## Evidence

```
$ python -m pytest -q -p no:cacheprovider tests/test_release_identity.py tests/test_release_build.py tests/test_ci_selection_guard.py
28 passed, 1 skipped    # the skip is the tag-time date gate, strict only when tagging
$ ruff check . && ruff format --check .      # pinned ruff 0.16.1: clean
$ mypy                                        # clean (84 source files)
$ pyright tools/release_build.py tests/test_release_*.py docs/release/v0.19.0/node_identity.py   # 0 errors
$ python tools/release_build.py --output release-build.json   # identical: true
$ python docs/release/v0.19.0/node_identity.py prove ...      # version_restamped identical over 158 files
```

Full suite: NOT RUN locally (gate). CI owns it. CI run: see the checks on this PR.

## Gates

- [x] Version bumped in every manifest (`pyproject.toml`, `SemanticCompiler.version`)
- [ ] CHANGELOG.md updated and dated (updated; dated at tag time, enforced by `tests/test_release_identity.py`)
- [ ] Full CI green on the release branch
- [x] Upgrade or migration notes written for every breaking change (none for Node; Dependency refusal in RELEASE-NOTES)
- [x] Artifacts build reproducibly (wheel and sdist: `tools/release_build.py`, `identical: true`)
- [x] Docs and README reflect the new behavior. The generated root docs were regenerated, never hand-edited:
  - `AGENTS.md`, `CLAUDE.md`: `python -m l9_semantic_compiler self-host` (fixed_point PASS).
  - `tests/specimens/content-to-record/compiled/product-manifest.yaml`: the documented run (`PROVENANCE.md`), `product-lock --authority-root <canonical store> --authority-revision 95015fcb…` then `product-build --authority-lock <that lock> --contract-catalog contracts/compiler-core.yaml` (exit 2, compiled not resolved), with the 0.19.0 compiler at `bbf5c2d` on the raw specimen. Only `compiler_version` and `manifest_digest` changed; the other four compiled files are byte-identical. At the merged head, G10 refuses the raw WorkflowSpec at Stage 1, so the command no longer reproduces there. The merged evidence test needs exactly this file: the compiler block equal to a fresh compile, and the raw `workflow_spec_digest`.
  - `README.md` carries no generated version field. Its `Version 0.18.0 …` line is release history.
  - `tests/test_rehearse_product.py`: the `conformance_ir` pin, taken from the test's own output at the merged head (CTO ANSWER 2(c)).
  - Open: `tests/test_dependency_realization_seam.py::test_1_node_closure_is_byte_identical_to_before` pins 0.18.0 digests. This is a version-only failure, and its file is outside this lane's write paths (CTO-QUESTION).
- [ ] Consumers notified or bump PRs opened (after the tag, by the CTO)

## Reviewer focus

- `tools/release_build.py` `canonicalize_sdist`: it re-serializes the sdist without changing member bytes. Check that this is the only post-build step, and that the wheel is untouched.
- `docs/release/v0.19.0/NODE-IDENTITY.md`: the version_restamped method, and the named version and derived fields.
- RELEASE-NOTES section 1 was written from the merged DEP-C code and tests. Section 4 states the exact identity scope, including the G1-C closure fields.
