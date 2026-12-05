# Lane W4-WIT2 — second realization witness (campaign sce-realization-fidelity-w4)

Context: State is the first realization subject (lane W4-STATE). The second witness must be an existing product materially different from State in representation, selected by evidence, not preference, and rehearsed with the same installed compiler, authority and conformance runner pins.

## SPEC
- docs/evidence/realization-fidelity-w4/WIT2/LANE-SPEC.md (write this brief's SPEC and NON-GOALS into it verbatim as your first commit)
- docs/evidence/realization-fidelity-w4/WIT2/SELECTION.md inventories at least these candidates, each attached read-only: Quantum-L9/Constellation.Gate, Quantum-L9/Enrichment.Inference.Engine, Quantum-L9/Cognitive.Engine.Graphs, Quantum-L9/platform-state-service, Quantum-L9/l9-observability-core, Quantum-L9/Gate_SDK, Quantum-L9/SEO-Bot. For each it records the revision read, which authoritative compiler inputs exist (repository-spec.yaml, product-topology.yaml, semantics.lock.yaml, fixture cases, conformance driver) with path:line, and its representational dimensions compared with l9-state 354a177: port kinds, provider families, persistence, transport, runtime shape, data model, language.
- The selection is a scored matrix with the scoring rule stated before scores; the chosen witness maximises representational difference among candidates whose authoritative inputs are sufficient for birth-closure; ties break toward fewer missing declarations. If no candidate has sufficient inputs, the doc records that, lists the closest candidate's missing declarations by owner, and the lane stops with CTO-STATUS rather than inventing inputs.
- A specimen tests/specimens/witness2-<repo>-<sha7>/ carries SPECIMEN.yaml in the format of tests/specimens/l9-state-711da68/SPECIMEN.yaml and a source archive in the same form.
- The witness is rehearsed with the compiler installed from this repository at the lane base, Gate SDK pin bc1c74c06d70126e82eba73c47df8f2f2af4bc2b and harness pin l9-conformance@af00129cd6163be41c8fe858baf964fd4424a0f2 (same commands as tools/build_rehearsal_venv.py, birth-closure with the full source revision, l9-conformance-run); every command, exit code, log and receipt is stored under docs/evidence/realization-fidelity-w4/WIT2/rehearsal-<sha7>/. A step the witness cannot reach (for example no conformance driver declared) is recorded as a gap, not worked around.
- docs/evidence/realization-fidelity-w4/WIT2/WITNESS2-realization.md gives fixture case and obligation counts, receipt verdict, a gap table (one taxonomy class, owner repository and evidence per gap), and the same metrics row as W4-STATE: installable, executable, independently verified behaviors, manual engineering steps (enumerated), wall time per step.
- It names which gaps recur in both State and the witness (from W4-STATE's doc once published; until then from docs/evidence/realization-gap-2026-12/E02-generated-suite-baseline.md) versus witness-specific ones.
- ruff check and ruff format --check are clean on any .py you add; existing tests untouched.

## NON-GOALS
- No change to src/, tools/ or existing tests; a compiler defect is a CTO-QUESTION with a minimal reproduction.
- No write to any candidate repository; no new semantics; no production or deployment action.
- No memory writes (decision D3). Lessons go in the realization doc under "Lessons", each tagged with its taxonomy class.
