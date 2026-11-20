# ADR-0010: Birth-ready acceptance as a strict mode of the existing build command

- Status: accepted (compiler-local; no canonical authority claimed)
- Date: 2026-11-19
- Supersedes: nothing. Extends ADR-0004 (birth-ready node package) and ADR-0007 (birth closure).

## Context

`node-build` compiles a product into a node package that is *useful while incomplete*: a product
that declares no `node_runtime` still gets `__init__.py` and `composition.py`, a typed Unknown
naming `src/<package>/asgi.py`, and exit status 0. That is the right ABI for exploration and it
must not change. It is the wrong ABI for a factory: the caller cannot tell "compiled" from
"complete", and the conformance closure is a second command with a second compile.

The campaign that produced this decision (State compiler integration, LCTO v1.3.0) states the
requirement as one command that either produces the complete artifact and its closure or refuses
with the exact missing obligation, and forbids three shortcuts: a second bespoke birth engine, a
compiler-side State special case, and any pretense that a build is admitted, realized or deployed.

## Decision

### 1. One command, two claims

`node-build` gains `--birth-ready` (and `birth-closure` gains the same flag). Without it, every
current behaviour, output layout and exit status is unchanged. With it:

* the ordinary build runs exactly as before and is written to `<out>/node`;
* `verify_node_build` re-reads that directory and proves every generated file, bound source,
  `pyproject.toml` and birth artifact still has the bytes its manifest and receipt claim;
* `verify_birth_ready` (`passes/birth_ready.py`) returns the verdict;
* on a ready verdict, `compile_birth_closure(strict=True)` compiles the closure of the same
  product and writes `<out>/conformance/` plus `<out>/birth-requirements.json`;
* the two manifests must have the same `manifest_digest`, so the artifact the closure binds is the
  artifact this command wrote. A difference is `REVISION_MISMATCH`, never a warning.

A refusal clears `<out>/conformance` and `<out>/birth-requirements.json` first, so no earlier run's
success evidence survives.

### 2. The predicate is derived, never listed

`verify_birth_ready` reads one compiled node manifest plus the product's own topology, and refuses
on four grounds:

| Ground | Rule |
| --- | --- |
| `node.birth.unknown` | every Unknown except `EXTERNALLY_OWNED_UNKNOWNS` |
| `node.server_entrypoint` | `birth.generated_obligations` must discharge `server_entrypoint` |
| `node.asgi_factory` | the rendered ASGI module must define a top-level `build_app` |
| `node.birth_artifact` | the eleven artifacts the birth binding emits must all be present |
| `node.distribution` | an installable distribution with an emitted `pyproject.toml` |
| `node.conformance_requirement` | declared classes with `final_conformance_required` not `true` |

`EXTERNALLY_OWNED_UNKNOWNS` is exactly four coordinates: `node_id`, `internal_url`, the
`l9-deploy deployment-profile/v2` and the `image build contract`. They are runtime identity,
routing, deployment and release facts that this compiler must never fabricate, so they are
reported (`externally_owned_unknowns`) rather than refused. No other coordinate is exempt, and the
set is a closed literal precisely so that widening it is a visible, reviewable change.

The conformance rule needs no authority read. `compile_product` already makes
`conformance_requirements_resolved` a hard requirement, defined as the archetype's own
`conformance_classes` being a subset of the declared `conformance.required_classes`. A successful
product build therefore *is* the proof that the declared classes are the canonical obligation, and
a product flag that disables the final proof cannot waive them. A product that declares no classes
has no waiver and no closure to bind; `strict` refuses that case rather than emitting a claim it
cannot back.

### 3. Target binding is optional only when the choice is not a choice

`--target-binding` was mandatory. It stays mandatory wherever the pinned catalog offers more than
one applicable binding, because an implicit "latest" is a moving target. `passes/binding_selection`
resolves the one case where the coordinate carries no information: exactly one catalog entry whose
`applies_to.product_kind` equals the product kind and whose `target` is the Python Gate lowering.
Zero candidates is `UNRESOLVED_REFERENCE`; several is `AMBIGUOUS_SEMANTICS` naming every candidate.
The answer is a fact of the pinned, byte-verified catalog, not a default.

### 4. `--source-root` bounds the inputs

The five declaration inputs keep their bare-filename defaults, so existing invocations mean exactly
what they meant. `--source-root R` resolves the same names under `R`, which lets one command run
from any directory against one bounded, version-controlled source root. Nothing outside `R` is
read as product input: an explicit `--topology`, `--repository-spec`, `--workflow-spec`,
`--authority-lock` or `--contract-catalog` is resolved *under* the root, and a path that escapes it
is refused with `INVALID_SPEC` rather than silently read from the caller's directory. A build that
mixed inputs from two trees would not describe the revision it claims to describe.

### 5. The closure is compared before it is written
`--birth-ready` compiles the node, then recompiles it through the shared birth path to bind the
closure. If a source changed in between, the two manifests differ. The comparison now happens
before anything is persisted: a mismatch clears the closure directory and refuses, so a refused run
can never leave behind conformance evidence that reads as a pass for a different artifact.

### 6. A product may declare one startup object
`node_runtime.lifecycle` names a declared object that satisfies the SDK's `LifecycleHook` protocol.
The compiler constructs it, passes it to `create_app` as `lifecycle_hook`, and records it in
`.l9/node-runtime.json`. It knows nothing about what startup does; the SDK runs the hook inside the
ASGI lifespan *before* readiness and aborts startup if it raises, so "initialization happened" is a
precondition of serving rather than a deployment convention. Omitting the key leaves the generated
entrypoint byte-identical to before, which is why the existing products and specimens are
unaffected.

## Consequences

* A factory can now treat exit status 0 from `node-build --birth-ready` as "the declared build
  contract is complete", and 2 as "here is the obligation that is not".
* The closure and the node are one artifact set with one digest, so a conformance receipt can
  never describe a package the factory did not write.
* `birth-closure --birth-ready` refuses a product whose declared classes have no final proof
  instead of reporting `conformance_not_required`; the non-strict command keeps reporting it.
* Exploration keeps its partial build. Nothing about admission, realization or deployment changed:
  the verdict carries `grants_authority: false`, and the closure remains
  `candidate_not_admitted` while its schemas are candidates.
* The predicate is a manifest reader. It cannot detect a product that *declares* a wrong runtime
  graph; only execution and conformance can, which is why the verdict is evidence and not a
  receipt.
* A resolved target binding is reported with its reason (`target_binding_selection`): either
  `explicit`, or `unique_applicable_catalog_entry` with the catalog revision and the single
  candidate. The build never silently picks a coordinate; it says why no choice was made.
* The lifecycle hook is the only startup mechanism the compiler knows. A product that needs
  initialization declares an object; the compiler does not grow per-product startup logic.

## Amendment 2026-11-20: the deploy coordinate is a family

ADR-0009 merged after this ADR was written and replaced the two deploy Unknowns it had recorded
(`l9-deploy deployment-profile/v2`, `image build contract`) with one field family emitted by
`deployment_profile`: `deployment`, `deployment.<field>` and `deployment.environment.<NAME>`. The
closed literal therefore exempted names the compiler no longer emits and blocked the names it does,
which is what turned `main` red once both decisions were on it.

`is_externally_owned(field)` now recognises the family. The decision is unchanged -- a coordinate
this compiler must never fabricate is reported, never refused -- but the vocabulary follows the
emitter, and widening it further is still a visible change to that one function. The image build is
binding-determined (ADR-0009), so no Unknown carries it any more. A declared but incomplete
`deployment` block is therefore reported rather than refused at birth: whether the node is
deployable is admitted by l9-deploy, not by this predicate.

The same amendment records one emitter correction: `deployment_profile` withholds the profile when
no `node_runtime` graph is declared instead of refusing a declared `deployment.environment` value.
Consumption is unknown without a graph, the `node_runtime` Unknown already blocks the artifact, and
a hard refusal turned an incomplete declaration into an error the ADR-0009 contract does not
describe. A value no object consumes is still refused once a graph exists.
