# SCE-FULL-PRODUCT-REALIZATION-01: record

As of 2026-12-26. **The compiler builds Advertising-Bot's decision core completely, and then compiles its service
against that compiled core. The service stops where Semantic Foundation v3.64.0 has no target binding for its kind.**
Nothing here is released, admitted or deployed.

| | Coordinate |
|---|---|
| Authority | `Quantum-L9/.github@bd9cf664`, Semantic Foundation v3.64.0, admitted |
| Product | l9-wip `Advertising-Bot/` after #56 (`37f2309a`). Its README names the exact state and how to compile it. |
| Judge | `Quantum-L9/l9-conformance@f8410be7` (#38, open) |

## Reproduced from #56, and carried to v3.64.0

| Claim of #56 | Observed |
|---|---|
| Seven functions generated, none left to write | Yes. No gate is needed any more, and the seven modules keep their bytes. |
| 124 conformance cases | 124 of 124 pass, 32 of 32 obligations |
| 17 service operations generated | Yes, in a rehearsal under kind `dependency` |
| 42 witnesses | 42 pass, and 35 sabotaged port requirements are noticed. The same on the two installed wheels. |
| 33 workflow guards unresolved | Yes, unchanged (B10) |

## Composition

| Step | Before | Now |
|---|---|---|
| The core's exports are found | by hand | read from its package manifest ([ADR-0023](../../adr/0023-compiled-packages-as-inputs.md)) |
| Capability, contracts, version and revision are compatible | not checked | checked, or the build is refused |
| The service names the core it was built with | nowhere | by digest, in its manifest and receipt |
| A changed or hand-edited core | not noticed | refused |
| The call from the service's port to the core | glue inside the test | a source of the service, bound as its adapter. The binding forbids generating it (B16). |
| Kind `service` | did not exist | admitted. The compiler enforces what it requires, and refuses a package for want of a binding (B07). |

One rule of the core was changed in a copy to follow a change through: a campaign stops at its daily limit instead of
above it. One generated module of the core changes and seven files do not. The service compiled before is refused with
the new core. Compiled again it names the new digest and its operations keep their bytes. Conformance fails exactly
the three cases that state the old rule. The receipt is `Advertising-Bot/evidence/propagation/` in l9-wip.

A person still does four things in such a change: raise the version, state the new expected answers, write the new
version into the service's dependency, and compile in that order.

## What each compiled artifact is good for

| Artifact | Use | State |
|---|---|---|
| Core package, with manifest and receipt | installed, called, compiled against | consumable, composable, qualifiable |
| Core conformance closure and suite | judged by l9-conformance | qualifiable, as a rehearsal (B09) |
| Service rehearsal package | runs the witnesses on ports in memory | consumable in tests. Not the product: it has the wrong kind. |
| Service manifest of kind `service` | resolves the core and names what is open | stops before lowering (B07, B14) |
| ImplementationIR of both | input of the lowering | lowerable |
| Locks | replay | consumable at their own revision |
| Workflow guards in the residual list | nothing reads them | stranded (B10) |
| Enforcing request schemas (`json-schema-2020-12@2`) | not needed: the contracts check their requests | redundant for this product |
| The gated candidate route for v3.63.0 | none since the admission | redundant for current builds, kept for replay |

## The compiler

- Defects closed and signed text implemented: #245. Admitted generated behavior without a gate: #247,
  [ADR-0021](../../adr/0021-authority-pin-v3.63.0-and-admitted-generated-behavior.md).
- Now: the pin at v3.64.0, the declarations a Service must make, and compiled packages as inputs
  ([ADR-0022](../../adr/0022-authority-pin-v3.64.0-and-service-kind.md),
  [ADR-0023](../../adr/0023-compiled-packages-as-inputs.md), [changes](CONSUMER-CHANGES.md)).
- Existing products keep their generated files. [Evidence](../../evidence/authority-pin-v3.64.0/PIN-MOVE.md).

## The four Dependabot alerts of this repository (2027-01-02)

All four are CVE-2026-106435 (high): pymongo up to 4.18.2 can read outside its buffer when a program hands it a malformed
document in a memory map or an array. What the driver reads from its own connection is not concerned. Each names the `pyproject.toml` of one specimen,
`tests/specimens/l9-state-202a630`, `-281712e`, `-354a177` and `-711da68`. These are copies of old revisions of l9-state. `SPECIMEN.yaml` binds every file by its
digest, so a newer version written there would break what they prove. They stay as they are, and `.github/dependabot.yml` keeps updates away from them. No test and no tool installs from
these four files. **One test installs that version all the same:** `tests/test_born_node_phases.py` generates a node from the `repository-spec.yaml` of `-354a177`, which names the same version,
and runs its `make setup` in a virtual environment that is thrown away. It runs only where `L9_CI_CORE_SOURCE` is set, which no workflow file here does, and it connects to no
database, so nothing foreign is decoded. The compiler itself locks 4.20.3, and l9-state locks 4.18.3 on its `main`. The defect is repaired from 4.18.3 on.

## What is left

[blockers.yaml](blockers.yaml) classifies every item. The first is the target binding for a Service (B07);
[SERVICE-PLAN.md](SERVICE-PLAN.md) says what follows it.

[evidence/advertising_bot_witness.py](evidence/advertising_bot_witness.py) belongs to #246 and its l9-wip revision
`7065a57a`, where only one decision had a contract. It is kept as the record of that state.
