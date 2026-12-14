Status: release candidate 2026-12-14, prepared at an exact revision (CONSTELLATION-ADVANCE SCE-05) — release identity for the admitted Semantic Foundation v3.57.0 content and the v3.58.0 composition-root alignment. The merge commit of the SCE-05 preparation PR is the frozen release revision; its reproducible build and installed-wheel self-host are recorded outside the release subject (`docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-05-*`). Not yet published: no tag, GitHub Release or package exists until Core's release engine is separately authorized and dispatched for that revision.

# l9-semantic-compiler v0.22.0: release notes

This document is not authority. Nothing here authorizes a tag, a GitHub Release or any package
publication. No tag and no GitHub Release exist for v0.22.0.

Version: `0.22.0` (previous `0.21.0`, tag `v0.21.0` at `0f3e789f`, published by Core's release
engine). `pyproject.toml` and `SemanticCompiler.version` read `0.22.0`.

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

This is `_CANONICAL_AUTHORITY_REVISION` (admitted v3.55.0), unchanged in this release. The v3.57.0
content is consumed through compiler-local bindings that name their own admitted coordinates; the
canonical authority pin moves only in a separate re-pin.

Admitted subjects consumed:

- Semantic Foundation v3.57.0, release subject
  `sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90` (subject 1 fixture-ir@2
  `sha256:16ca9937…`, subject 2 CNV-17 `sha256:28c9e9df…`), ADMITTED by the merge of
  `Quantum-L9/.github#391` at `f2e8d0a54562749d16c6aec70a062b09616b8951` (2026-12-12, ADR-048;
  AdmissionDecisionPacket `docs/semantic-foundation/v3.57.0/admission-decision.json`, verified by the
  packet runtime `verify_released.py`). Bound by `l9.binding/conformance-closure@2`
  (`FIXTURE_IR_V2.yaml`) and by `passes/product_authored_source.py` `ADMISSION`.
- Semantic Foundation v3.58.0, subject `sha256:a82698a2d6005e81aeecde7d5350a854ef63207ecaab27f9f7a7e915aa2544ac`,
  ADMITTED at `c40374846c35772be570371b50f52d6f4f61417b` (ADR-050): the implementation-ir@2
  composition-root disposition `consumer_owned`, applied whenever the loaded schema admits it.

## 1. Content

The v3.57.0 content lands through its own PRs, not through this wrapper:

| Change | PR | Gate |
|---|---|---|
| Emit `l9.fixture-ir/v2` under conformance-closure@2 (SCE-FIXIR2, C2) | #171 (with #187) | v3.57.0 admitted |
| `product_authored_source` provenance (SCE-PROVENANCE, C1, CNV-17) | #175 (with #188, #191, #192, #193) | v3.57.0 admitted |
| `consumer_owned` composition root for a consumer-lifecycle binding | #167 | v3.58.0 admitted |

This wrapper carries only the release identity: the version, the CHANGELOG section, these notes and
the version-only digest re-records (`docs/release/v0.22.0/VERSION-RESTAMP.md`). It merges after the
content. The content's own pin-derived digest moves stay in those PRs.

## 2. Publication

Core's centralized release engine publishes v0.22.0 after the dated section lands on `main`
(`l9 release DISPATCH=1`): an annotated exact tag `v0.22.0`, the GitHub Release and the reproducible
wheel, sdist and `SHA256SUMS`. No tag is cut by hand.

## 3. Supersedes

The v3.57.0 half of the R1 staging, previously in #182 and #184 (both closed; branches preserved).
v0.21.0 shipped the v3.55.0 half (#185).
