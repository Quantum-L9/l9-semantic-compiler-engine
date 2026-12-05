# Lane W4-STATE — fresh read-only realization of current l9-state (campaign sce-realization-fidelity-w4)

Context: the historical E02 run on specimen l9-state-711da68 was blocked by two l9-state refusals: conformance_driver_not_declared and UNRESOLVED_REFERENCE (path-only Gate implementation_ref). Quantum-L9/l9-state HEAD 354a177 (ADR-015) now declares repository-spec.yaml:130 conformance_driver l9_state_conformance_harness.driver:create_driver and product-topology.yaml:348 src/l9_state/bindings/gate.py::bind_handlers, plus node_runtime (repository-spec.yaml:176-225). Rehearse it with the installed compiler, admitted authority, real product declarations and the independent conformance runner.

## SPEC
- docs/evidence/realization-fidelity-w4/STATE/LANE-SPEC.md (write this brief's SPEC and NON-GOALS into it verbatim as your first commit)
- A new specimen tests/specimens/l9-state-354a177/ carries the full 40-hex l9-state revision starting 354a177, with SPECIMEN.yaml in the same format and immutability statement as tests/specimens/l9-state-711da68/SPECIMEN.yaml and a source archive in the same form; tests/specimens/l9-state-711da68/** and docs/evidence/realization-gap-2026-12/E02/** are byte-unchanged (git diff against base is empty for them).
- The compiler is installed from this repository at the lane base into a fresh venv; the installed version and the installed RECORD digest are recorded.
- tools/build_rehearsal_venv.py is run with --pin constellation-node-sdk=git+https://github.com/Quantum-L9/Gate_SDK.git@bc1c74c06d70126e82eba73c47df8f2f2af4bc2b --with pytest==9.1.1 --harness-pin l9-conformance@af00129cd6163be41c8fe858baf964fd4424a0f2; then birth-closure on the prepared specimen copy with --source-revision set to the full 354a177 sha; then l9-conformance-run --timeout 60 in the run directory; then tools/rehearse_product.py with driver l9_state_conformance_harness.driver:create_driver where its inputs exist. Every command, exit code, log and receipt is stored under docs/evidence/realization-fidelity-w4/STATE/rehearsal-354a177/.
- Authority used is the compiler's semantics.lock.yaml (.github 95015fcb, v3.47.0) applied by the rehearsal copy; separately, a direct node-build/birth-closure against l9-state's own lock (pinned dcd9d009) is run once and its outcome recorded, without editing l9-state.
- docs/evidence/realization-fidelity-w4/STATE/STATE-354a177-realization.md states, with evidence: whether each of the two historical E02 refusals is cleared at 354a177; fixture case and obligation counts (total, resolved, unresolved, by class); the conformance receipt verdict; a gap table where each gap carries one taxonomy class, owner repository and evidence path.
- A suite baseline record for 354a177 is produced and evaluated with tools/suite_baseline.py; its exit code and verdict are recorded as observed (a blocked record stays BLOCKED, never coerced to PASS). If suite_baseline.py cannot accept a new specimen without a code change, that is recorded as a compiler-repo gap and raised as CTO-QUESTION, not patched.
- A metrics row is recorded: installable (yes/no), executable (yes/no), independently verified behaviors (count from the runner receipt), manual engineering steps required (enumerated list), wall time per step.
- The stale pin in docs/evidence/realization-gap-2026-12/E02/LANE-SPEC.md (b9d8153, superseded by af00129c under DEC-10 OPT-10B) is noted in the realization doc, not edited.
- python -m pytest tests/test_suite_baseline.py tests/test_birth_closure.py passes; ruff check and ruff format --check are clean on any .py you add.

## NON-GOALS
- No change to src/, tools/ or existing tests; a compiler defect is a CTO-QUESTION with a minimal reproduction.
- No write to Quantum-L9/l9-state, l9-conformance or Gate_SDK; no new semantics; no production or deployment action.
- No memory writes (decision D3). Lessons go in the realization doc under a "Lessons" heading, each tagged with its taxonomy class.
