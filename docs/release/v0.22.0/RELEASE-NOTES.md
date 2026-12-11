Status: HELD — the release-identity wrapper for the Semantic Foundation v3.57.0 content. Not coherent until v3.57.0 is admitted (`Quantum-L9/.github` #369, #371) and its content PRs (#171, #175) have merged.

# l9-semantic-compiler v0.22.0: release notes

This document is not authority. Nothing here authorizes a tag, a GitHub Release or any package
publication. No tag and no GitHub Release exist for v0.22.0.

Version: `0.22.0` (previous `0.21.0`, tag `v0.21.0` at `0f3e789f`, published by Core's release
engine). `pyproject.toml` and `SemanticCompiler.version` read `0.22.0`.

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

This is `_CANONICAL_AUTHORITY_REVISION` today (admitted v3.55.0). At v3.57.0 admission the pin moves
and this claim moves with it, in the same commit.

Admission subject (candidate, not admitted): the Semantic Foundation v3.57.0 release subject
`sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90` (subjects 1 and 2,
`RELEASE_VALIDATION.md`), at `Quantum-L9/.github#369` head `d8ad1454894df20046941ca3c7f4dc93a0ca067a`,
the subject #171 and #175 bind. Admission of exactly this subject is what this wrapper waits for.

## 1. Content

The v3.57.0 content lands through its own PRs, not through this wrapper:

| Change | PR | Gate |
|---|---|---|
| Emit `l9.fixture-ir/v2` under conformance-closure@2 (SCE-FIXIR2, C2) | #171 | v3.57.0 admission |
| `product_authored_source` provenance (SCE-PROVENANCE, C1, CNV-17) | #175 | v3.57.0 admission |

This wrapper carries only the release identity: the version, the CHANGELOG section, these notes and
the version-only digest re-records (`docs/release/v0.22.0/VERSION-RESTAMP.md`). It merges after the
content and the re-pin. The content's own pin-derived digest moves stay in those PRs.

## 2. Publication

Core's centralized release engine publishes v0.22.0 after the dated section lands on `main`
(`l9 release DISPATCH=1`): an annotated exact tag `v0.22.0`, the GitHub Release and the reproducible
wheel, sdist and `SHA256SUMS`. No tag is cut by hand.

## 3. Supersedes

The v3.57.0 half of the R1 staging, previously in #182 and #184 (both closed; branches preserved).
v0.21.0 shipped the v3.55.0 half (#185).
