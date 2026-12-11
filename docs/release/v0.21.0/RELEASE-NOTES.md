Status: HELD — staged, untagged. Not coherent until Semantic Foundation v3.57.0 is admitted (`Quantum-L9/.github` #370 -> #369). At admission the CTO relays the coordinates and the authority pin and this claim are re-pinned together.

# l9-semantic-compiler v0.21.0: release notes

This document is not authority. Nothing here authorizes a tag, a GitHub Release or any package
publication. No tag and no GitHub Release exist for v0.21.0.

Publication path: Core's centralized release engine (SCE-RELEASE-ENROLL, #183). After the
v3.57.0 re-pin and the dated heading land on `main`, the engine creates the annotated exact tag
`v0.21.0`, the GitHub Release (notes from the dated CHANGELOG section plus a provenance block) and
the reproducible wheel, sdist and `SHA256SUMS`, via `l9 release DISPATCH=1` on CTO GO. No tag is
cut by hand. This PR supersedes #182 (closed; branch `agent/claude-code/SCE-R1-PREP` preserved),
republished fresh from `main` after enrollment.

Version: `0.21.0` (previous `0.20.0`, tag `v0.20.0` at `7d14ca7d`). `pyproject.toml` and
`SemanticCompiler.version` read `0.21.0`.

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

This is `_CANONICAL_AUTHORITY_REVISION` in `src/l9_semantic_compiler/product/compiler.py:157`. It
is the `.github` main commit (#349) that admits v3.55.0 (ADR-046), pinned by SCE-REPIN (#176). It is
the pin the release tree ships today. The R1 release target is v3.57.0, which is not admitted, so
this revision will be superseded before the tag.

One coherent release (settled decision CNV-16). The content is only the authorized corrections
below, with no unrelated features. The full ledger is in
`docs/campaigns/state-first/R1-V0.21.0-PREP.md` section 1.

## 1. Changes

| Area | Change | PR | Merge |
|---|---|---|---|
| Authority | pin `575ed15e` (v3.48.0) -> `88f6f96c` (admitted v3.55.0, ADR-046); `575ed15e`, `95015fcb` and `acbd296b` are historical replays | #176 (SCE-REPIN, B12) | `5226b027` |
| Conformance | harness-surface v2 `data_files` on the admitted pin, with State conformance evidence and negatives | #178 (SCE-HSV2, B13) | `1b416f3e` |
| Node image (**breaking**) | the image installs exactly the closure `uv.lock` records (hash-checked registry packages, git packages at their locked commit); without a lock there is no Dockerfile (`packaging.dependency_lock`); a stale lock is refused | #180 (SCE-M2-LOCKED-INSTALL) | `2b315b9b` |
| Node modules | generated node modules pass the Core Ruff preset | #179 (SCE-G8-NODE-LINT) | `ef04920f` |
| Fixture IR | schema dispatch with only `l9.fixture-ir/v1` bound | #170 (C2 base) | `00310d56` |
| Conformance | harness v2 `data_files` reach the independent runner (G1-D); packaged profile catalog root (G8) | #165 | `c45df60` |
| CI | `governance-pr.yml` receives `L9_GITHUB_READ_TOKEN`; governance workflow pins bumped | #166, #63, #64 | `7e65737`, `c11c406`, `2a8fc06` |
| Release | enrollment in Core's release engine (`.l9/release.json`, python-uv); CHANGELOG headings in the engine format | #183 (SCE-RELEASE-ENROLL) | `eb102b9e` |
| Tests | the stale birth-ready refusal re-baselined to admitted v3.55.0 | #181 (SCE-STALE-TEST-01) | `3d94c71e` |
| Version | `0.20.0` -> `0.21.0`, with every version-only digest re-recorded | this PR | — |

Held and not shipped:
- #171 (fixture-IR v2), held on admission of `.github#356`.
- #174 (C1 provenance), held on CNV-17 / `.github#359`.

Out: #167, Dependency realization, Cog, `.github#350`.

## 2. Consumer impact

- **Node products must commit `uv.lock`** beside their RepositorySpec. It must lock exactly the
  declared `packaging.runtime_dependencies` and the node extras. Without it, `node-build` and
  `birth-closure` emit no Dockerfile, and strict birth-ready refuses
  (`docs/campaigns/state-first/SCE-M2-LOCKED-INSTALL.md`). Memory gates on v0.21.0.
- Every compiled artifact records `compiler_version: 0.21.0` / `generated_by.version: 0.21.0`, so
  consumer digests pinned over compiler output move with the version only
  (`docs/release/v0.21.0/VERSION-RESTAMP.md`).

## 3. Qualification (recorded at the re-cut, not before)

These are the checklist items of `docs/campaigns/state-first/R1-V0.21.0-PREP.md` section 3:
- Q1–Q4: seed validation, static checks, repo-native suite, Core analysis.
- Q5: reproducible build (`tools/release_build.py`).
- Q6: wheel install proof.
- Q7: State re-qualification on the release head (harness v2 + birth-closure).
- Q8: G4/G5 as open obligations.
- M1–M3: the State node-build must-fix items.

None is claimed here. They are run on the final head after the v3.57.0 re-pin.

## 4. Known open items

- `tests/test_birth_ready.py::test_no_applicable_binding_is_a_typed_refusal` (in `REPO_TEST_SLOW`)
  went stale at `a66b3764` (#176). It was re-baselined to admitted v3.55.0 on `main` by #181
  (SCE-STALE-TEST-01, B9, merge `3d94c71e`), test-only, and this branch carries it through the
  merge. B9 is sweeping the remaining `REPO_TEST_SLOW` modules on `main`. Any fix is merged in
  before R1 is coherent.
- Audit: no independent audit PASS is claimed for this revision.
