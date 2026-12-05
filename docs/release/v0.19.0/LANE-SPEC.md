# Lane W4-REL: first formal compiler release v0.19.0

Campaign `sce-realization-fidelity-w4`, operator decision D12. The CTO's brief,
recorded verbatim. This file is the lane's specification; the auditor audits
the code against it.

## SPEC
- docs/release/v0.19.0/LANE-SPEC.md: write this brief's SPEC and NON-GOALS into it verbatim as your first commit.
- One source of truth for the version. Bump pyproject.toml to 0.19.0 and make sure the runtime `l9_semantic_compiler.__version__` (SemanticCompiler.version) reports the same value. A new test, tests/test_release_identity.py, fails if they disagree:
  - pyproject `version`;
  - runtime `__version__`;
  - the CHANGELOG release heading;
  - the authority revision the release claims, which equals `_CANONICAL_AUTHORITY_REVISION` in product/compiler.py (95015fcb19fa5125073d38b1f706088676853598 unless DEP-C changes it).
- Reproducible artifacts. Building the wheel and sdist twice from the same commit gives identical sha256. Docs/evidence/realization-gap-2026-12/F02-shadow-compile.md:57 records that wheel zip bytes are currently NOT reproducible, so fix the build inputs rather than the check: pin the build backend, set SOURCE_DATE_EPOCH from the commit time, and sort archive entries, using only the existing packaging toolchain. Script tools/release_build.py builds twice in a clean temp tree and writes a reproducibility record (`l9.semantic-compiler.release-build/v1`) with these fields:
  - commit;
  - version;
  - authority revision;
  - wheel and sdist sha256 for each build;
  - toolchain versions;
  - `identical: true|false`.
  It writes nothing outside a temp dir and its own output path. It is tested in tests/test_release_build.py: same commit twice gives identical output, and a tampered input changes the digest.
- CHANGELOG.md: move "Unreleased" content under a dated `## 0.19.0` heading (dated at tag time; leave the date as a placeholder for now, and make the identity test require it to be filled before the tag). Draft release notes in docs/release/v0.19.0/RELEASE-NOTES.md. They must state explicitly, in separate sections:
  - (1) Dependency machinery implemented in this release (kind-aware selection and closure, the typed refusal shape);
  - (2) NOT admitted: no Dependency target binding exists in authority v3.47.0 (.github#305);
  - (3) NOT operationally verified: no Dependency has been realized, qualified or born; the factory pin and activation are tracked at l9-repo-template#82/#83; core conformance at l9-conformance#13.
  They must also state that Node realization is byte-identical to 0.18.0, and how that was proven.
- Fill in the release PR template .github/PULL_REQUEST_TEMPLATE/release.md completely. Version v0.19.0, previous: none (first formal release; 6fa635d is the interim factory pin). Rollback: the 6fa635d exact-commit pin. Downstream: l9-repo-template.
- Node byte-identity proof: compile the committed Node specimens at 6fa635d and at the release head with identical inputs, and diff the outputs, excluding only documented clock and version fields, each named. The record goes in docs/release/v0.19.0/NODE-IDENTITY.md.
- Register the tests in Repo.mk repo-test-fast and keep the guard green. Run the targeted tests and ruff/pyright. The full suite belongs to CI.

## NON-GOALS
- No tag, GitHub release or package publication by this lane. The CTO publishes the tag and release after audit PASS and required CI pass at the exact merged revision.
- No admitted or real Dependency binding.
- No change to Node behavior.
- No edits to other repositories.
- No Memory writes.
- Do not touch DEP-C's files (passes/binding_selection.py, product/birth_closure.py), G1-C's (driver_factory), T2's (tools/rehearse_product.py) or T3's (tools/suite_baseline.py). After DEP-C merges, merge main and rebase nothing.

## WRITE PATHS
- pyproject.toml
- CHANGELOG.md
- src/l9_semantic_compiler/__init__.py
- src/l9_semantic_compiler/engine/** (version constant only, if that is where SemanticCompiler.version lives)
- tools/release_build.py
- tests/test_release_identity.py
- tests/test_release_build.py
- Repo.mk
- docs/release/v0.19.0/**
