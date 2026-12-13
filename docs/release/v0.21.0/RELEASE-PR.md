<!-- The repository release PR template (.github/PULL_REQUEST_TEMPLATE/release.md), filled for v0.21.0.
     `make pr` composes the PR body from the default template; this file carries the release template's
     content, as docs/release/v0.19.0/RELEASE-PR.md did. -->

## Release

Version: `v0.21.0` (previous: `v0.20.0`)
Bump rationale: minor, because the node image install changes behaviour (a node product now needs
`uv.lock`) and the authority pin moves to admitted v3.55.0. Released 2026-12-11 at that pin
(SCE-REL-SPLIT option A); published by Core's release engine. The v3.57.0 content is v0.22.0 (#184).

## Changelog

### Added
- Harness-surface v2 `data_files` on the admitted pin, with State conformance evidence and
  negatives (#178).
- Fixture-IR schema dispatch, with only v1 bound (#170).
- G1-D data files reach the independent runner, plus the packaged profile catalog root (#165).

### Changed
- Authority pin `575ed15e` -> `88f6f96c` (admitted v3.55.0, ADR-046) (#176).
- Generated node modules pass the Core Ruff preset (#179).
- Version `0.20.0` -> `0.21.0`, with version-only digest re-records
  (`docs/release/v0.21.0/VERSION-RESTAMP.md`).
- CI: governance caller token and workflow pins (#166, #63, #64).

### Fixed
- The node image is reproducible from the qualified node artifact. It installs exactly the locked
  closure (#180, CNV-16 qualifiability correction).

### Removed or deprecated
- None.

### Breaking
- A node product without `uv.lock` beside its RepositorySpec gets no Dockerfile (typed Unknown
  `packaging.dependency_lock`), and a stale lock is refused (#180).

## Risk

- [ ] Low — patch, no interface change
- [ ] Medium — minor, additive interface change
- [x] High — breaking change or migration required (node products must commit `uv.lock`)

Downstream consumers affected: every node product built by the compiler (State, Memory).
Rollback tag: `v0.20.0`

## Evidence

The engine build at the merge commit is the release evidence (reproducible across 2 rounds after the make phases); see `docs/campaigns/state-first/R1-V0.21.0-PREP.md`
section 3 (Q1–Q8, M1–M3). Branch-level results are in the PR body.

CI run: the PR's required `Analyze (central Core)`.

## Gates

- [x] Version bumped in every manifest (`pyproject.toml`, `SemanticCompiler.version`)
- [x] CHANGELOG.md updated and dated (`## 0.21.0 - 2026-12-11`)
- [ ] Full CI green on the release branch
- [x] Upgrade or migration notes written for every breaking change (RELEASE-NOTES section 2)
- [x] Artifacts build reproducibly (wheel, sdist): Core release engine, 2 rounds
- [x] Docs and README reflect the new behavior (the self-host projections are regenerated)
- [ ] Consumers notified or bump PRs opened: at the tag

## Reviewer focus

1. `docs/release/v0.21.0/VERSION-RESTAMP.md`: every re-pin is version-only. The proof is that the
   tree with only the version reverted passes every moved test.
2. The CHANGELOG `## 0.21.0` claim equals `_CANONICAL_AUTHORITY_REVISION` (`88f6f96c`) and the
   release notes claim (`tests/test_release_identity.py`).
3. Publication: Core's release engine tags and releases after merge (`l9 release DISPATCH=1`).
