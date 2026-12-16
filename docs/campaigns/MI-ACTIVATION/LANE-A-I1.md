# MI-ACTIVATION Lane A — I1: Stage 7 `logic-sat/v1` via LocalSATBinding

Base `origin/main` @ `bc26118e` (I0, #214). Founder answers D1=1 (local pinned solver provider,
`validation_binding_only`) and D2=1 (minimal QF Bool+LIA LawIR), CTO answers MC-A355 and MC-A436.

## Delivered

| Item | Where |
|---|---|
| Optional extra `solver = ["z3-solver==5.5.0.0"]` (newest release before the 2026-12-08 exclude-newer date) | `pyproject.toml` |
| `requirements.txt` regenerated with the repository's header command plus `--extra solver` (adds only z3-solver, 9 sha256 hashes) | `requirements.txt` |
| CI installs the extra; new test module selected | `Repo.mk:25`, `repo-test-fast` list |
| LocalSATBinding: lazy, version-pinned z3; fixed `random_seed`; deterministic `rlimit` (no wall-clock timeout); sat → pass, unsat → fail, solver unknown → `unknown`/`solver_inconclusive` | `src/l9_semantic_compiler/engine/local_sat.py` |
| Stage 7 registered only under the profile's own solver id, only when a binding is supplied | `product/stage_validation.py` `build_registry(local_sat=…)` |
| Unknown reasons `binding_unadmitted`, `solver_inconclusive` | `engine/solver_profile.py` |
| Tests | `tests/test_mi_activation_i1_local_sat.py` |

## Fail-closed states (production today)

- No admitted binding entry: Stage 7 `unknown` / `binding_unadmitted` (compiler pins UNKNOWN until Lane B's
  LocalSATBinding candidate is admitted).
- No admitted `l9.law-ir/v1` schema and encoder: `unknown` / `inputs_unresolved`. The schema is Lane B's
  Foundation candidate; no competing schema exists in `src/` (test encoders are test doubles).
- Pinned z3 absent: `unknown` / `solver_unregistered`.
- The catalogs are not lock-admitted (MC-A294 blocker, MC-A355 #4): the product-build resolver stays
  `profile_unresolved`; Stage 7 is exercised against the pinned fixtures only.

## Next (on this PR or its successor once Lane B reports)

The LawIR → z3 encoder for the admitted QF Bool+LIA schema at Lane B's exact candidate revision.

## Not done

No admission, merge, release or repin; no Foundation edit; no reasoning-plane import; the core compiler
never imports z3.
