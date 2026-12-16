Status: release candidate 2026-12-16, prepared at an exact revision (CONSTELLATION-ADVANCE-2 L8-PKGDIGEST-RELEASE, MC-A476, MC-A480, MC-A481). The merge commit of this readiness PR is the release revision. Not yet published: no tag, GitHub Release or package exists until the Founder authorizes and dispatches Core's release engine for that revision.

# l9-semantic-compiler v0.23.0: release notes

This document is not authority. Nothing here authorizes a tag, a GitHub Release or any package
publication. No tag and no GitHub Release exist for v0.23.0.

Version: `0.23.0` (previous `0.22.1`, tag `v0.22.1` at `2b50c319`, published by Core's release
engine). `pyproject.toml` and `SemanticCompiler.version` read `0.23.0`.

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

This is `_CANONICAL_AUTHORITY_REVISION`, unchanged in this release. No admitted subject is added or
changed. The authority-pin move (SCE-06 groundwork) moves to 0.24.0.

## 1. Consumer-visible changes

### Stage receipts carry computed verdicts (#214, MI-ACTIVATION I0)

- Every stage receipt carries the stage's computed verdict. Before this release it carried a
  hard-coded `result: pass`.
- Each receipt names:
  - the validator or solver ref;
  - its version;
  - the ruleset digest;
  - the constraint refs.
- A stage is reused only on a genuine pass.
- The per-stage solver comes from the admitted compilation profile (`compilation_profiles.yaml`,
  `solver_catalog.yaml`).
- Stage 4's presence-only check is reported `unresolved`.
- Stage 7 (laws) is reported `unknown`, naming `logic-sat/v1`.
- Stage 11 is judged through `provider_compatibility`, with BLK-1 reported as unknown.
- A consumer that read `result: pass` on every receipt can now see `unknown`, `unresolved` or
  `fail`. That is the intended, honest verdict, not a regression.

### Optional solver extra (#215, MI-ACTIVATION I1)

- `pip install 'l9-semantic-compiler[solver]'` adds `z3-solver==5.5.0.0`, and `engine/local_sat.py`
  provides a LocalSATBinding.
- With the extra installed and a binding supplied, Stage 7 decides law-set consistency
  deterministically: fixed seed, `rlimit`, no wall-clock timeout. `sat` passes, `unsat` fails, and
  a solver `unknown` stays `unknown` (`solver_inconclusive`).
- Production stays fail-closed:
  - with no admitted binding entry, Stage 7 is `unknown`/`binding_unadmitted`;
  - with no admitted `l9.law-ir/v1` schema and encoder, it is `unknown`/`inputs_unresolved`;
  - without the pinned z3, it is `unknown`/`solver_unregistered`.
- The core compiler never imports z3. Without the extra, behaviour is unchanged apart from the
  receipt verdicts above.

## 2. Release attestation

- `tools/package_digest.py` (#216) computes sha256 over `src/l9_semantic_compiler` at a commit. It
  reads raw git objects, excludes `__pycache__` and `*.pyc`, and sorts in code-unit order
  (MC-A448).
- `.l9/release.json` declares `package_digest_path: src/l9_semantic_compiler` (#217). A Core release
  engine at #638 (`f10c68f3`) or later therefore publishes `l9_semantic_compiler-0.23.0.package-tree`
  in `SHA256SUMS`, and `l9-release.json` carries `package_digest`. That value equals
  `tools/package_digest.py` at the release commit, as proven locally in #217.

## 3. Evidence-only changes

- #212: SCE-11 authority convergence at `.github@56e0bb25` and the SCE-12 capability-delta
  assessment.
- #213: the SCE-12 correction (dependency realization is blocked at the pin by the ADR-046
  composition-root gap).

## 4. Compatibility

This is a minor release (MC-A481): #215 adds an optional feature, and #214 changes the content of
emitted stage receipts. No CLI, input contract or authority pin changes.

## 5. Version restamp

Every artifact embeds the compiler version, so every version-pinned digest moves. The moves are
version-only and re-recorded from tool output (`docs/release/v0.23.0/VERSION-RESTAMP.md`).

## 6. Downstream

STN-L3-SCE-REPIN-PREP (State campaign): the State repin target is 0.23.0.
