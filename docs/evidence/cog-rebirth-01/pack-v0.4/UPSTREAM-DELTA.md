# Foundation delta decision ledger (candidate)

Authority baseline: Quantum-L9/.github admitted v3.47.0 at `95015fcb19fa5125073d38b1f706088676853598`. Main observed `7ed3ac561c24443b4d687511beab8be940ef527f`; v3.48.0 is a candidate, excluded. These are source observations, not a producer-validated AuthorityResolution or GARReceipt. Historical semantic review; no repository changes performed. v0.4 campaign routing and the operator-directed birth objective are recorded in COMPILER-CTO-RUNBOOK.md.

## Decision

**Zero demonstrated new global semantic primitives. Zero proposed unconditional Foundation edits.** This is a bounded design conclusion, not proof the native compiler can already realize everything. Start by expressing Cog-local requirements using existing global vocabulary. The Semantic Compiler CTO, working with the relevant semantic and realization owners, must distinguish missing global meaning from a local contract, consumer binding, compiler capability, or conformance gap.

| Existing owner surface | Disposition | Why / trigger for change |
|---|---|---|
| `semantics/product_kinds.yaml`, `dependency_archetypes.yaml`, `architecture_patterns.yaml` | Reuse conditionally | Local composition is already an admitted kind and semantic-subsystem an admitted archetype. Product-specific candidate selection accepted; native resolution/admission still open. No new kind/archetype. |
| `semantics/repository_registry.yaml` | Already registered | `l9-cognitive-runtime` is a current L9 repository entry. Registration is not product admission. Do not duplicate it. |
| `semantics/requirement_model.yaml`, `capability_resolution.yaml`, `capabilities.yaml` | Reuse | Typed requirement predicates, dependencies, evidence requirements, scoped local capability ownership. A local declaration is allowed; global registration is not implied. If context need cannot be represented faithfully, demonstrate a loss-of-meaning example and prefer an owner-local extension before proposing global vocabulary. |
| `semantics/resolution_model.yaml`, `invariants.yaml`, `authority_model.yaml`, `artifact_model.yaml` | Reuse | Outcomes, hard constraints, provenance, evidence vs authority, explicit admission. No new lifecycle, result algebra, receipt class or global invariant. |
| `semantics/domain_projection_model.yaml`, `domain_consumer_bindings.yaml`, `projection_profiles.yaml` | Reuse through verified consumer bindings | Existing baseline belongs to hosts/skills. Cog is not automatically a host or skill. Only if direct consumption cannot be served through existing authorized inputs should the owner assess a new or successor consumer projection/binding and its actual schema, selectors, closure, compatibility and admission. Do not add a ninth domain. |
| `semantics/compilation_profiles.yaml`, `binding_catalog.yaml` | Assess actual lowering | `l9.compilation/product-build@1` is the generic product-build profile; does not prove an executable dependency-package or cognitive transformation binding. A missing lowering is a compiler/target-binding question first, not missing global meaning. Admit a generic target binding only through its owner if a real required output needs it. |
| `semantics/conformance_model.yaml` | Reuse | Cog-local behavioral obligations must have an independently owned profile/fixtures. Route to actual conformance owner, not .github by default. |
| `semantics/packet_catalog.yaml`, `receipt_catalog.yaml` | No change proposed | Derived preparation output is local, not a new globally standardized packet or receipt. Only evaluate cross-product promotion after a concrete interoperability obligation and proof existing families cannot express it. |
| WorkflowSpec / RepositorySpec source ownership | Open | The compiler's `authority/admitted/semantic-compiler-foundation/semantics/workflow_spec.schema.yaml` is from its *assumed-admitted* bundle (`semantics.lock.yaml`). Confirm applicability and exact owner contracts for Cog. Do not promote the bundle into current .github law by reuse. |

## Upstream submission rule

A proposed Foundation delta must include the exact owner and existing semantic reference, the required product behavior, a smallest discriminating counterexample demonstrating representation loss, why local semantics or an existing contract is insufficient, the smallest compatible change, affected consumers, an independent negative and positive witness, and admission requirements. Until that evidence exists, leave the ledger entry unresolved or local. Never patch global law merely to make compilation green.

## Source anchors

All Foundation semantic paths above resolve relative to:
`https://github.com/Quantum-L9/.github/tree/95015fcb19fa5125073d38b1f706088676853598/semantics`

- Admission: https://github.com/Quantum-L9/.github/blob/7ed3ac561c24443b4d687511beab8be940ef527f/docs/adr/ADR-044-admission-of-v3.47.0-stage-provider-bindings-v2.md
- Compiler binding to admitted v3.47.0: https://github.com/Quantum-L9/l9-semantic-compiler-engine/blob/6bc49d8036de663f6baa2c405c0e4347829fd45e/semantics.lock.yaml
- Donor demand/fulfillment split: https://github.com/Quantum-L9/l9-cognitive-runtime/blob/50621935a3b745c52313f443fd802212b6a5daa9/docs/CONTEXT_PLANNING_BRIDGE.md
- Donor plan construction: https://github.com/Quantum-L9/l9-cognitive-runtime/blob/50621935a3b745c52313f443fd802212b6a5daa9/src/l9_cognitive_runtime/compiler/context_requirements.py
- Donor single pipeline: https://github.com/Quantum-L9/l9-cognitive-runtime/blob/50621935a3b745c52313f443fd802212b6a5daa9/src/l9_cognitive_runtime/compiler/pipeline.py
- Legacy keyword intent mechanism (do not preserve as authority): https://github.com/Quantum-L9/l9-cognitive-runtime/blob/50621935a3b745c52313f443fd802212b6a5daa9/src/l9_cognitive_runtime/compiler/objective.py

## Rebirth-specific delta (supersedes earlier in-place repository assumption)

The user explicitly chooses a regular repository, not a Node. Local-composition Dependency / semantic-subsystem is operator-accepted as the candidate kind and archetype, independent of repo class. No global ProductKind, archetype or Gate vocabulary is needed. A separate approved successor may require a normal repository registry entry via the factory's owner-controlled process; this is ordinary repository registration, not new global semantic meaning or product admission. The accepted candidate successor slug is `l9-cognitive-runtime-next`; it is not admitted; v0.4 directs the Semantic Compiler CTO to execute the governed birth when actual prerequisites and publication permissions are satisfied. No edits to `.github` are recommended merely to make the factory accept a dependency. A proven incompatibility in factory activation or target lowering belongs to the factory/compiler owner, respectively, not a synthetic new global law.

The pinned factory uses compiler v0.17.0 `f3883cbbb4f4e982f96bfac0b3eca08ad7e711a6` and Foundation `dcd9d0092740756c19ac681d399bd438409bdc52`. The current compiler observed `6bc49d8036de663f6baa2c405c0e4347829fd45e` binds v3.47.0. Current factory requires the resolved manifest to reproduce at its own pin. The mismatch is a compatibility proof obligation, not authorization to update a pin or substitute an older Foundation as current. The factory's activation of a declared topology uses a Node-specific required conformance target; see `evidence/source-coordinates.md`. Route to the actual owner. Do not mark the product conformance unnecessary or conceal the topology.
