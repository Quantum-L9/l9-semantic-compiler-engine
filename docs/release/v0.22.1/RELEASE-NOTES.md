Status: release candidate 2026-12-15, prepared at an exact revision (CONSTELLATION-ADVANCE CA-ANS-STATE-16). The merge commit of this readiness PR is the release revision. Not yet published: no tag, GitHub Release or package exists until Core's release engine is separately authorized and dispatched for that revision.

# l9-semantic-compiler v0.22.1: release notes

This document is not authority. Nothing here authorizes a tag, a GitHub Release or any package
publication. No tag and no GitHub Release exist for v0.22.1.

Version: `0.22.1` (previous `0.22.0`, tag `v0.22.0` at `a4488720`, published by Core's release
engine). `pyproject.toml` and `SemanticCompiler.version` read `0.22.1`.

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

This is `_CANONICAL_AUTHORITY_REVISION`, unchanged in this release. No admitted subject is added or
changed.

## 1. Content

- SCE-10 (#209, with #210 adding its test to the fast selection): the Gate pytest/v2 conftest asks
  the driver for an optional `subject_identity()`, returning exactly `subject_ref`,
  `subject_kind`, `provider` and `provider_server_version`. When `L9_CONFORMANCE_RUN` names a path,
  the conftest writes a run record: the outcomes, `subject`, `subject_status` (identified / absent /
  malformed / inconsistent) and `qualification`. `qualification` is `subject_identified` only when
  every case that requested the driver reported the same well-formed identity. Otherwise it is
  `unqualified`.
- The run record is evidence only and qualifies nothing. Runtime qualification is the consumer's
  responsibility. No compiler path enforces a non-live-subject rule on a run record
  (`passes/provider_compatibility.py` is not wired into an executed path).
- `tools/run_conformance_suite.py` gains `run_record=` / `--run-record`; its return value is
  unchanged.

## 2. Compatibility

Additive and backward-compatible, hence a patch release:
- without `L9_CONFORMANCE_RUN` the conftest writes nothing new;
- the outcome record is unchanged;
- a driver without `subject_identity()` still runs, and its run is reported `absent`.

The Gate suite's `conftest.py` bytes change. Two regression byte pins in this repository re-pinned
them in #209 with a field-by-field closure diff
(`docs/campaigns/CONSTELLATION-ADVANCE/evidence/SCE-10-RUN-SUBJECT.md`).

## 3. Version restamp

Every artifact embeds the compiler version, so every version-pinned digest moves. The moves are
version-only and re-recorded from tool output (`docs/release/v0.22.1/VERSION-RESTAMP.md`).
