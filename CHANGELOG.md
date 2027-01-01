# Changelog

## 0.27.0 - 2027-01-01

Release notes: `docs/release/v0.27.0/RELEASE-NOTES.md`.

Authority revision: `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff`

This is a minor release. The authority pin does not move. A service no longer needs handwritten storage, tenant separation
or sign-in: it declares them, and the compiler writes the adapters. Its deploy files are written too.

**It refuses products that 0.26.0 built.** The entries marked **Refused** say which. Section 3 of the release notes says what
to do about each.

Consumer-visible changes:

- `port-realize [--check]` writes an outbound adapter from a declaration that RepositorySpec `port_realizations` lists
  (#272, ADR-0036). A product that lists none compiles as before.
  - `l9.record-store/v1`: records, keys, revisions and conditions. The commit protocol comes from the port contract.
    PostgreSQL keeps tenants apart by forced row security. `python -m <package>.<module>` prints the schema.
  - A store with a `credential`: the caller is the verified subject of a signed access token of one configured issuer.
  - `l9.unbound-port/v1`: a port without a provider yet. The service starts, and a call to it is answered as unavailable.
  - `package-build` refuses an adapter whose bytes are not what its declaration generates.
  - `otherwise` applies when `when` fails, on top of a column of `set` as inside an expression. A column that says
    `when` and no `otherwise` keeps its value (#277).
- A field that cannot be declared is a named function of the product. It only reads: it gets copies and single queries
  (#274). The package manifest lists it, and says what the identity of each commit counts within.
- `birth-closure` writes the Dockerfile and `.l9/deployment.yaml` of a service into its `birth-package/`, by the
  emitters a Gate node already uses (#273, ADR-0037). What is not declared is a typed Unknown.
  - It now reads the `uv.lock` and the `deployment` block of a service, which 0.26.0 ignored. When it cannot use what is
    there it refuses and writes no closure, so a service that 0.26.0 built can be refused. Section 3 of the release notes
    names the cases and what to do.
- The generated service logs why it did not start (#272).
- A generated store writes its schema without `print()`, so the repository factory accepts it (#283). A store generated from
  `main` before is stale until `port-realize` writes it again.
- **Refused:** a generated Node action whose request contract is not stated by exactly one complete structure document among
  the declared sources, by `node-build` and by `birth-closure` (#280, ADR-0039). The handler now checks each request against that contract before the behavior runs.
- **Refused:** an adapter or the implementation of an inbound port whose every method only raises (#285, ADR-0039). An
  outbound port that nobody provides yet can be declared with `l9.unbound-port/v1`; an inbound one cannot.
- **Refused:** consumed packages that do not fit together (#287, ADR-0042): one import or distribution name twice, one package in
  two builds, and two providers of one required contract when no declaration says which is meant.
- **Refused:** the package of a product that is named only with `invoke` or only with `provide_to` (#292).
- **Refused:** `repo-contracts` exits 2 for a projection that is declared and names no output (#278).
- A consumed package without readable evidence is refused by name. It ended in a traceback (#289).
- `implementation-build` and `node-build` take `--consumed-package`. `repo-contracts`, and `node-build --birth-ready`, refuse it by
  name (#289).
- A build with a consumed package prints the relations, target binding and kind of each consumed product (#292). A kind that
  could not be read says so (#293).
- `package-build --stage-store` records the package, and `birth-closure --stage-store` uses it in place of building it again
  (#291, ADR-0043). A record that is stale, damaged, partial or of another product is refused,
  and so is one that another working copy of the compiler made or that has no digest of it (#295).
- `birth-closure --birth-ready` of a service lists every requirement the admitted rules state for it as fulfilled, missing or not
  decidable (#294, ADR-0044). It still exits 2 and writes no closure, because no admitted rule says when a service is ready.
- A recorded stage counts source in a folder named `__pycache__`, and a damaged store is refused with the file to remove (#294).
- `--version` prints the version and a digest over the code and packaged data of the compiler, and the five build commands print
  the digest as `compiler_source` (#295, ADR-0045). No file of a build names it.
- The five build commands refuse a damaged installation of the compiler before they write or clear anything, so the output of
  an earlier run stays (#295).
- `local-call-module [--check]` writes the module a product's conformance cases call, for each behavior that reads its request
  only (#284, ADR-0041). A product that does not declare `local_call_module` is not touched.
- A refused build leaves what is sound in `partial/`, and `package-build`, `implementation-build` and `node-build` print
  `unrealized_declarations` (#286, ADR-0040), also in a refusal from after the product model (#295).
  Nothing in `partial/` is accepted as a finished output.
- `unbound_operations`, when it was not computed, names the operations known to be unavailable, or says that none is known and
  why (#296).
- A `security` block that is no mapping, and a number or a flag as `capabilities.requires`, are refused with their path. In a
  service the first, and in every kind the second, ended in a traceback (#296).
- A refused behavior contract names every rule it breaks, with document, line, step and values (#278).
- Every generated node, package and service carries `py.typed` (#285).
- The residual document lists provided capabilities that no operation reaches, as `capabilities_without_operation` (#285).

## 0.26.0 - 2026-12-30

Release notes: `docs/release/v0.26.0/RELEASE-NOTES.md`.

Authority revision: `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff`

This is a minor release. The canonical authority pin moves from `bd9cf664` (Semantic Foundation v3.64.0) to the revision
above (v3.67.1, admitted). A product of kind `service` compiles to an HTTP service, an adapter between two compiled
products is generated from a declaration, and a dependency or a service gets a conformance closure that l9-conformance
judges under an admitted authority.

Consumer-visible changes:

- Authority pin v3.66.0, v3.67.0 and v3.67.1 (#259, #261, #266; ADR-0026, ADR-0028, ADR-0033).
  - With `--authority-root`, a lock derived at an earlier pin is not verified and the product is unresolved. A consumer
    derives its lock again with `product-lock`. Without `--authority-root`, such a lock still replays.
  - A provider the product prohibits refuses the build.
  - A website builds without `--pending-admission-gate`: its binding is admitted.
- Stages (#260, ADR-0027): a stage in which nothing applied reads `not_applicable`. It read `pass` or `unknown`.
- Workflow guards (#262, ADR-0029): a transition may name the behavior and the outcome that decide it (`decided_by`). The
  guard is then no residual obligation. A behavior or outcome that does not exist is refused.
- **Every package with generated behavior gets a new manifest digest** (#262). It now carries its behavior contracts in
  `evidence/behavior-contracts/`. A product that consumes such a package has to be compiled against the new one.
- Services (#263, ADR-0030): `package-build` compiles a product of kind `service` through
  `l9.binding/python-http-service@1`.
  - One closed POST route for each generated behavior, `/health` and `/ready`, the composition root and, when the
    RepositorySpec declares its objects, the process entrypoint.
  - A route whose behavior does not ask the product's authentication port first refuses the package.
- Generated adapters (#264, ADR-0031): an outbound adapter with a `composition` instead of an `implementation_ref` is
  generated. Every answer of the provider has to be mapped, or the build is refused.
- Conformance closures.
  - A dependency's closure is `l9.conformance-closure/v3` (#253, ADR-0025). It names the compiled package, the packages it
    consumes and, for an admitted build, the admitted authority. `birth-closure` takes `--consumed-package`.
  - A service gets the same closure (#265, ADR-0032).
  - A product may declare its own witness suite, `repository_structure.conformance_witnesses` (#267, ADR-0034).
  - `product-lock` states the ledger's status for a conformance profile (#269, ADR-0035). It said
    `candidate_not_admitted` for every one.
- `birth-closure` and `package-build` refuse a consumed package that would be dropped or deleted, or that is missing (#254).
- Installation (#256): `make setup` installs from the committed `uv.lock`. The published package's requirements are the same
  open ranges.

## 0.25.0 - 2026-12-27

Release notes: `docs/release/v0.25.0/RELEASE-NOTES.md`.

Authority revision: `Quantum-L9/.github@bd9cf6641f8cd11837c5abce220381539e862227`

This is a minor release. The canonical authority pin moves from `218057b0` (Semantic Foundation
v3.62.0) to the revision above (v3.64.0, admitted; #247 and #248, ADR-0021 and ADR-0022). A compiled
package can be the input of another build, and a website compiles to its site source. Released through
Core's release engine from this dated section.

Consumer-visible changes:

- Defects the compiler owned (#245). Generated files of well-formed products do not change.
  - A ProductTopology, RepositorySpec or WorkflowSpec that states a mapping key twice is refused
    (`INVALID_SPEC`, with the key and its line). The parser kept the last value in silence. A law
    source, fixture-case document or harness surface that does so is refused with
    `law_source_repeats_a_key` or `product_file_repeats_a_key`.
  - `interfaces`, `ports`, `providers`, `state` or `build` stated as null reads as left out, as the
    pinned topology schema admits. It was refused.
  - An inline entry of `requirements.hard_constraints` is written into the architecture document. It
    used to hide the whole list as "declares no".
  - The enforcing JSON Schema self-check compares required fields and closed objects for every object
    before its budgeted search. Generated assignments with long names are laid out as `ruff format`
    lays them out.
  - Stage 9 and 10 evidence says how many entries were judged. An adapter without `adapter_ref` keeps
    Stage 11 `unknown`. `node-build` reports `residual_obligations`, as `package-build` does.
- The text of Semantic Foundation v3.63.0 (#245).
  - A structural-requirements document whose text states a key twice, has a plain scalar with two
    readings, an explicit tag, a byte order mark or a raw YAML 1.1 line break is refused under the
    rule of the schema.
  - `capability_port_unidentified` and `pattern_role_holder_unidentified` name a port or adapter
    without its ref that declares capabilities or pattern roles. Such an entry was dropped in silence.
  - `principal_ref` is absent when the actor equals the organization, which the Gate SDK fills in.
  - An inbound obligation with an `implementation_ref` is ambiguous only where the binding generates
    it, so a bound inbound adapter of a Dependency stays bound.
  - An external effect settled by its own operation, and two public surfaces with one NFKC form, are
    refused under their own rules.
- Authority pin v3.63.0 (#247, ADR-0021).
  - A product that names `python-dependency-package@2` or `python-gate-node@2` and owns behavior
    contracts gets generated code without a gate. It derives its lock again first. Nothing changes
    for any other product.
  - A product that declares provider inputs or pattern roles has them judged. An incompatible
    provider blocks it.
  - `compile --authority-root` compiles an enforcing JSON Schema from
    `l9.structural-requirements-ir/v1`.
- Authority pin v3.64.0 (#248, ADR-0022).
  - With `--authority-root`, a lock derived at `218057b0` or earlier is not verified and the product
    is unresolved. A consumer derives its lock again with `product-lock`. Without `--authority-root`,
    a lock coherent at an earlier pin still replays with the output it had.
  - A product may be of kind `service` or `website`. A Service that names no entry mode, or no
    authentication contract listed under `contracts`, stays unresolved, and the report names the
    field. No admitted target binding builds a Service yet.
- Compiled packages as inputs (#248, ADR-0023).
  - `product-build` and `package-build` take `--consumed-package <dir>`. The provider is resolved
    against the consumer's own declarations or refused, and the consumer's manifest and receipt name
    its digest.
  - `verify_package_build(..., consumed_packages=[...])` refuses a package compiled against another
    build of its provider.
- Websites (#250, ADR-0024): `package-build` compiles a product of kind `website` to its complete
  static site source, from one site realization contract the product binds by digest.
  - Each semantic input, template and asset is read at its declared digest, and the artifact manifest
    says which inputs each file was read from. A served page no route declares is refused, and so is a
    route no file serves.
  - The binding it implements, `l9.binding/astro-static-website@2`, is a Foundation candidate and not
    admitted. It is read only under `--pending-admission-gate`, and the output is labelled
    `pending_admission` and `built_unrealized`. The compiler does not build or qualify the site.
  - A symlink loop among the site's inputs is refused as `OUTPUT_PATH_FORBIDDEN` on every supported
    Python. On 3.13 it was refused as `UNRESOLVED_REFERENCE`.
- Node deployment (#251): the l9-deploy schemas are pinned at `91104d0f`. Their patterns refuse a
  value that ends in a line feed. Four additions are optional: `operations`, `autonomy`, the backup
  `restore_command` and host prerequisites.

Maintainer changes:

- `ruff` leaves Markdown under `docs/` out of `make check` (#244).
- #249 brought #246, #247 and #248 to `main`. #246 is documentation.

## 0.24.0 - 2026-12-24

Release notes: `docs/release/v0.24.0/RELEASE-NOTES.md`.

Authority revision: `Quantum-L9/.github@218057b03a76f7af51cf51f5cc647831b1de772e`

This release exists to carry #226. A compiler-built conformance closure for a v2 fixture IR was
refused by l9-conformance (#37), and L9 State pins the released compiler, so State's runtime
conformance qualification (STATE-BUDGET-002) is blocked until a release carries the fix.

This is a minor release. The canonical authority pin moves from `88f6f96c` (Semantic Foundation
v3.55.0) to the revision above (v3.62.0, admitted; #229, ADR-0012). Released through Core's release
engine from this dated section.

Consumer-visible changes:

- SCE-CLOSURE-FIXIR2-REF (#226): a conformance closure built for a v2 fixture IR binds
  `schema_binding.schemas.fixture_ir` to `l9.fixture-ir/v2`, the schema of the fixture IR it carries.
  - Before, the entry stayed `l9.fixture-ir/v1` and v2 sat under a separate `fixture_ir_v2` key, so
    `l9-conformance-run --qualify` refused every such closure (l9-conformance #37).
  - The `fixture_ir_v2` key is no longer written. The entry keeps the `{ref, digest}` shape.
  - A closure for a v1 fixture IR is byte-identical apart from the version stamp.
- Authority pin v3.62.0 (#229, ADR-0012): the compiler verifies authority at `218057b0`.
  - With `--authority-root`, a lock derived at `88f6f96c` is no longer verified and the product is
    unresolved. A consumer pinned to `88f6f96c` must derive its lock again with `product-lock`.
  - Without `--authority-root`, a lock coherent at `88f6f96c` (or at an earlier pin) still resolves
    as a historical replay.
  - `l9.implementation-ir/v2` is an admitted route for a binding whose rules declare it (only
    `python-dependency-package@1`). Node products stay on v1.
  - The transport technology id is `gate-sdk-transport`. The old id `gate-sdk` is accepted only from
    a replay binding catalog.
  - Under v2, a public surface that no inbound port serves, a repeated surface id and an id that is
    no reference are refused. A missing or malformed authority lock is a typed refusal, no longer a
    traceback.
- Dependency packages (#230, ADR-0013): a new command, `package-build`, emits the installable Python
  package of a consumer-composed Dependency (`pyproject.toml` and the root `__init__.py`).
  - A WorkflowSpec is lowered to a compiler-internal form, which is never published.
  - Work the compiler cannot derive is listed in a new document, `implementation-residuals.yaml`,
    beside the ImplementationIR. The Stage 14 receipt records its digest, so Stage 14 receipts move.
  - The ProductManifest carries `build.target_binding_refs` when the topology declares it. That
    moves the manifest digest of a product that declares it.
- Dependency conformance closure (#231, ADR-0014): `birth-closure` lowers a Dependency from
  ImplementationIR v2 and emits `l9.conformance-closure/v2`, with a digest-bound source subject and
  a `local-call/v2` case table. The l9-conformance runner loads and executes it.
  - `Repo.mk`, `.l9/ci.json` and `--birth-ready` are implemented for a Dependency.
  - `birth-closure` and `node-build` refuse an output directory that holds the product's own source.
    Before, they deleted it.
  - The unused `local-call/v1` suite renderer is removed. Node closures are unchanged by this change.
- Born repositories (#232): the emitted `Repo.mk` names its mypy roots (`src tests`), and
  `repo-setup` installs the declared dev requirements. The generated `asgi.py` is annotated so
  strict mypy accepts it.
  - Node output moves: `Repo.mk`, `asgi.py` of a node with a declared runtime, and with them the
    node's artifact manifest digest and its closure.
- Provenance by commit (#236): product-authored provenance is read from the committed subtree of the
  enclosing checkout, so generated bytes do not depend on where the engine is invoked.
  - A payload in a subfolder of another repository is named as `<owner/name>@<sha>` of that
    repository. The closure states repository, commit and subfolder.
  - The compiled documents of a Dependency describe its package and no longer speak of a node
    package. Node bytes are unchanged by this change.
- Stage profile (#233, SCE-BR01 C1, ADR-0015): product locks name the two catalogs that carry the
  admitted stage profile, so stages are no longer all `unknown`/`profile_unresolved`.
  - A newly derived lock gains `compilation_profiles.yaml` and `solver_catalog.yaml`. A lock without
    them keeps verifying.
  - A lock that names a stage catalog which does not load leaves the product unresolved.
  - `product-build` prints a `stage_qualification` block. The files it writes are unchanged.
  - The law-ir and port-obligation-ir schemas are pinned.
- Stage 7 laws (#234, SCE-BR01 C2, ADR-0016): the stage follows the query meanings of the admitted
  `l9.law-ir/v1`. For `initial_invariant`, `inductive_preservation` and `refinement` a satisfiable
  answer is a counterexample; before, every satisfiable answer passed.
  - In production the stage stays `unknown`: the admitted solver binding marks its four required
    capabilities unknown, and no product field carries law documents.
- Pattern obligations and providers (#235, SCE-BR01 C3, ADR-0017): the compiler emits the admitted
  `l9.port-obligation-ir/v1` and judges every provider entry at Stage 11.
  - A decided incompatibility leaves the product unresolved. An unknown is never called compatible.
  - Product locks carry the pattern catalogs (`architecture_patterns.yaml`,
    `derivation_profiles.yaml`, `port_obligation_ir.schema.yaml`) as an optional, verified group. A
    compiler older than 0.24.0 refuses a lock that carries it.
  - The topology fields that supply provider inputs and pattern roles are the Foundation v3.66.0
    candidate. They are read only under `--pending-admission-gate`, and what is built from them is
    labelled as not admitted.
- Enforcing JSON Schemas (#237, SCE-BR01 C4, ADR-0018): observation of
  `l9.binding/json-schema-2020-12@1` is `UNRESOLVED` and never passes equivalence. Before, it passed
  whatever the schema enforced. `compile` refuses that binding as before.
  - The successor binding `@2` (Foundation v3.65.0 candidate) renders real 2020-12 keywords. It is
    read only under the pending-admission gate.
  - A prior receipt written by another compiler version is no longer reused. A document whose
    aliases expand past a bound is refused, and the refusal names the file.
- Generated Node behavior (#238, SCE-BR01 C5, ADR-0019): under the pending-admission gate (Foundation
  v3.67.0 candidate), a behavior contract is lowered to one deterministic Python handler.
  - Without the gate the output is unchanged, with one exception: a node with a declared name that
    Python reads as another name is refused.
- Generated Dependency behavior (#240, SCE-BR01 C6, ADR-0020): under the same gate, each public
  surface with a behavior contract becomes one generated callable.
  - Default path: a product that names a target binding its lock does not hold is refused, no longer
    ignored.
  - A malformed product declaration is `INVALID_SPEC` and names the field. Before, it was read as
    absent or ended in a Python error. Null and an empty text, list or mapping still mean "not
    declared"; `false` and `0` do not.
  - A digest, revision, name or path followed by a line feed is refused.
- Typed operating rules (#227, ADR-0011): a repository may declare an optional rules file,
  `l9.operating-rules/v1`, which is compiled into `AGENTS.md` and `CLAUDE.md`. `compiled_documents`
  then holds a fifth entry, `CLAUDE.md`. A repository that declares none compiles byte-identically.
- Seed validation (#228): a malformed WorkflowSpec pass or ordinal, a YAML-only value (an unquoted
  date, a `!!set`) and a document or section that is no mapping are refused as a typed
  `InvalidSpec`. Before, they ended in a bare `TypeError`, `KeyError` or `AttributeError`, or were
  accepted.
- Operating rules (#239, CodeQL #118): rule text or a rule's `authority` that contains an HTML
  comment delimiter (`<!--`, `-->`, `--!>`) is refused. Before, `--!>` passed.

Emitted bytes for an existing Node consumer, measured on l9-state `54a70642` (details in the release
notes, section 3):

- A State build that passes `--authority-root` with its lock at `88f6f96c` is refused (exit 2,
  `UNSATISFIED_PRECONDITION`) until the lock is derived again at `218057b0`.
- The node's artifact manifest digest changes with this release. Six node files move:
  `Repo.mk` and `asgi.py` (#232), and the manifest, the receipt, `composition.py` and
  `.l9/node-runtime.json`, which record the compiler version and the ImplementationIR digest. After
  a re-lock the ImplementationIR also names the new authority revision and `gate-sdk-transport`
  (#229).
- The closure binds `schemas.fixture_ir` to `l9.fixture-ir/v2` and has no `fixture_ir_v2` key (#226).

Other changes:

- Evidence only (#241): the closing record of SCE-BEHAVIORAL-REALIZATION-01
  (`docs/campaigns/SCE-BEHAVIORAL-REALIZATION-01/CLOSURE.md`). Its proposed split into v0.24.0 and
  v0.25.0 is superseded: the whole stack is on `main` and is released as 0.24.0.
- Version 0.24.0 in `pyproject.toml` and `SemanticCompiler.version`. The version-only digest moves
  are re-recorded with their previous values (`docs/release/v0.24.0/VERSION-RESTAMP.md`).

## 0.23.0 - 2026-12-16

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

The canonical authority pin above is unchanged. This is a minor release (CONSTELLATION-ADVANCE-2
L8-PKGDIGEST-RELEASE, MC-A481): #215 adds an optional feature and #214 changes emitted stage
receipts. The authority-pin move moves to 0.24.0. Core's release engine publishes this dated
section only after the Founder separately authorizes the dispatch.

Consumer-visible changes:

- MI-ACTIVATION I0 (#214): stage receipts carry each stage's computed verdict instead of a
  hard-coded `result: pass`.
  - Each receipt names the stage's validator or solver ref, its version, the ruleset digest and
    the constraint refs.
  - A stage is reused only on a genuine pass.
  - The per-stage solver comes from the admitted compilation profile.
  - Stage 4's presence-only check is reported `unresolved`.
  - Stage 7 (laws) is reported `unknown`, naming `logic-sat/v1`.
  - Stage 11 is judged through `provider_compatibility`, with BLK-1 reported as unknown.
  - A consumer that read `result: pass` on every receipt can now see `unknown`, `unresolved` or
    `fail`.
- MI-ACTIVATION I1 (#215): an optional extra, `solver = ["z3-solver==5.5.0.0"]`, and
  `engine/local_sat.py` (LocalSATBinding).
  - With the extra installed and a binding supplied, Stage 7 decides law-set consistency
    deterministically: `sat` passes, `unsat` fails, and a solver `unknown` stays `unknown`.
  - Production stays fail-closed. With no admitted binding the result is
    `unknown`/`binding_unadmitted`. With no admitted `l9.law-ir/v1` it is
    `unknown`/`inputs_unresolved`. Without z3 it is `unknown`/`solver_unregistered`.
  - The core compiler never imports z3.

Other changes:

- L8-PKGDIGEST (#216): `tools/package_digest.py` computes sha256 over `src/l9_semantic_compiler`
  at a commit. It reads raw git objects, excludes `__pycache__` and `*.pyc`, and sorts in code-unit
  order (MC-A448).
- L8-PKGDIGEST-WIRE (#217): `.l9/release.json` declares
  `package_digest_path: src/l9_semantic_compiler`. Core's release engine (#638 and later) then
  attests the package tree in `SHA256SUMS`, and `l9-release.json` carries `package_digest`.
- Evidence only (#212, #213): the SCE-11 authority-convergence record and the SCE-12
  capability-delta assessment, with its correction.
- Version 0.23.0 in `pyproject.toml` and `SemanticCompiler.version`. The version-only digest moves
  are re-recorded with their previous values (`docs/release/v0.23.0/VERSION-RESTAMP.md`).

## 0.22.1 - 2026-12-15

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

The canonical authority pin above is unchanged. Patch release (CONSTELLATION-ADVANCE CA-ANS-STATE-16). The change is additive and
backward-compatible, so this is a patch bump. Core's release engine (`l9 release DISPATCH=1`)
publishes this dated section only after separate authorization.

- SCE-10 (#209, #210): the Gate pytest/v2 conftest asks the driver for an optional
  `subject_identity()`. When `L9_CONFORMANCE_RUN` names a path, it writes a run record with the outcomes,
  `subject`, `subject_status` (identified / absent / malformed / inconsistent) and `qualification`
  (`subject_identified` or `unqualified`).
  - The run record is evidence only and qualifies nothing; runtime qualification is the consumer's
    responsibility.
  - `tools/run_conformance_suite.py` gains `run_record=` / `--run-record`.
  - The outcome record is unchanged.
- Version 0.22.1 in `pyproject.toml` and `SemanticCompiler.version`. The version-only digest moves are
  re-recorded with their previous values (`docs/release/v0.22.1/VERSION-RESTAMP.md`).

## 0.22.0 - 2026-12-14

Release notes: `docs/release/v0.22.0/RELEASE-NOTES.md`.

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

Admitted subjects: Semantic Foundation v3.57.0 release subject
`sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90` (fixture-ir@2 and CNV-17),
admitted at `Quantum-L9/.github@f2e8d0a54562749d16c6aec70a062b09616b8951` (ADR-048); v3.58.0
implementation-ir@2 `consumer_owned` composition root, admitted at
`Quantum-L9/.github@c40374846c35772be570371b50f52d6f4f61417b` (ADR-050). The canonical authority pin
above is unchanged. Dated 2026-12-14 at the exact-revision release preparation (CONSTELLATION-ADVANCE
SCE-05). The merge commit of that preparation is the frozen release revision. Core's release engine
(`l9 release DISPATCH=1`) publishes this dated section only after separate authorization.

- Version 0.22.0 in `pyproject.toml` and `SemanticCompiler.version`; version-only digest moves
  re-recorded with their previous values (`docs/release/v0.22.0/VERSION-RESTAMP.md`).
- Content, carried by its own PRs and not duplicated here: fixture-IR v2 under
  conformance-closure@2 (#171, SCE-FIXIR2), the `consumer_owned` composition root (#167) and
  `product_authored_source` provenance (#175,
  SCE-PROVENANCE, CNV-17).

## 0.21.0 - 2026-12-11

Release notes: `docs/release/v0.21.0/RELEASE-NOTES.md`; version restamp proof:
`docs/release/v0.21.0/VERSION-RESTAMP.md`; content ledger and qualification:
`docs/campaigns/state-first/R1-V0.21.0-PREP.md`.

Authority revision: `Quantum-L9/.github@88f6f96c2c1d7b61d7be3ede05df603f2174110b`

The release at the admitted v3.55.0 pin (SCE-REL-SPLIT, option A). Published by Core's release
engine (`l9 release DISPATCH=1`). Nothing from Semantic Foundation v3.57.0 is in it: that content
is v0.22.0 (#184, HELD on `.github` #371).

One coherent release (settled decision CNV-16): only the authorized corrections listed here, no
unrelated features.

- Version 0.21.0 in `pyproject.toml` and `SemanticCompiler.version`. Every artifact embeds the
  compiler version, so the version-only digest moves are re-recorded with their previous values
  (`docs/release/v0.21.0/VERSION-RESTAMP.md`).
- Authority repin (SCE-REPIN, B12, #176, merge `5226b027`): `_CANONICAL_AUTHORITY_REVISION` moves
  from `575ed15e` (v3.48.0, ADR-045) to `88f6f96c` (admitted v3.55.0, ADR-046); `575ed15e`,
  `95015fcb` and `acbd296b` are historical replays.
- Harness-surface v2 `data_files` on the admitted v3.55.0 pin, with State conformance evidence and
  negatives (SCE-HSV2, B13, #178, merge `1b416f3e`).
- **Breaking (node products):** the node image installs exactly the closure the product's
  `uv.lock` records: registry packages with `pip --require-hashes --no-deps`, and git packages at
  their locked 40-hex commit. A node product without `uv.lock` beside its RepositorySpec gets no
  Dockerfile (typed Unknown `packaging.dependency_lock`), and a stale lock is refused
  (SCE-M2-LOCKED-INSTALL, #180, merge `2b315b9b`).
- Generated node modules pass the Core Ruff preset (SCE-G8-NODE-LINT, #179 superseding #177,
  merge `ef04920f`).
- Fixture-IR schema dispatch with only `l9.fixture-ir/v1` bound (C2 base, #170, `00310d5`).
- Harness-surface v2 `data_files` reach the independent runner (G1-D) and the packaged profile
  catalog root (G8) (#165, `c45df60`).
- CI: `governance-pr.yml` receives `L9_GITHUB_READ_TOKEN` (#166, `7e65737`); governance reusable
  workflow pins bumped (#63 `c11c406`, #64 `2a8fc06`).
- Release enrollment in Core's centralized release engine (`.l9/release.json`, l9.release/v1,
  python-uv); CHANGELOG headings in the engine's `## X.Y.Z - YYYY-MM-DD` format; the stale
  birth-ready test re-baselined to admitted v3.55.0 (SCE-RELEASE-ENROLL, #183, merge `eb102b9e`;
  SCE-STALE-TEST-01, #181, merge `3d94c71e`).

## 0.20.0 - 2026-12-09

Release notes: `docs/release/v0.20.0/RELEASE-NOTES.md`; delta inventory:
`docs/release/v0.20.0/DELTA.md`.

Authority revision: `Quantum-L9/.github@575ed15e534530ae9f94af3b50fbdd37a12535dc`

- Version 0.20.0 in `pyproject.toml` and `SemanticCompiler.version` (SCE-REL, master ruling MR14 (A):
  the restamp is folded into the authority repin). The v0.19.0 tag is not moved: it resolves to
  `9294e4e`, while the v0.19.0 pack is `08e7f34` (#109); the 36 commits between them are carried
  here, and the GitHub Release `v0.19.0` has no wheel or sdist assets.
- Authority repin (SCE-REL AUTHORITY-REPIN): `_CANONICAL_AUTHORITY_REVISION` moves from
  `95015fcb` (v3.47.0, ADR-044) to `575ed15e`, the `.github` main commit (#335) that admits
  v3.48.0 (ADR-045). No consumed catalog changes bytes, so the move relabels the authority;
  `95015fcb` becomes a historical replay with no override. v3.49.0 through v3.55.0 are recorded by
  `.github` as candidates (not admitted) and are not consumed. Evidence:
  `docs/evidence/sce-rel/AUTHORITY-REPIN.md`.
- A declared-absent `projection_compilation` is reported `not_declared`, not malformed (State
  witness W3, C-W3, #151).
- Declared selection also refuses a non-string `unknown_owner` declaration (completes ENGINE-F04-1,
  #148).
- Root `requirements.txt`: a hash-pinned runtime lock (PyYAML, jsonschema and their closure)
  generated by `uv pip compile`, so Core's pip-audit has a locked set to audit (DEPLOCK, #155).
- The rehearsal `product_gate` stage is pinned in both directions (SCE-REL REHEARSAL-GATE-PIN, #156).
- `workflow.calculus_ref` is optional, resolved when declared, and the calculus is read from the
  wheel's own package data (SCE-REL C-W1, #157).
- The generated behavioural suite is traceable: each case names the law it grounds (static,
  compile-time; SCE-REL TEST-COGEN-R2, #158).
- A dated release's authority claim is history and is no longer compared with the moving
  development pin (`tests/test_release_identity.py`, #159).
- Usability (#161): every stage takes its inputs from `--source-root`; `implementation-build`
  selects the unique applicable target binding itself and reports `target_binding_selection`;
  `product-build` names its unrealized roots in `unresolved_detail`; `tools/mutation_witness.py`
  checks that the generated suite kills declared mutants of the product source.
- `tools/evolution_witness.py` records what a bounded, governed product change regenerates, and the
  admitted-capability census records that v3.48.0 is the latest admission (#162).
- `docs/PRODUCT-REHEARSAL-GUIDE.md`: the exact invocation, inputs, outputs and evidence of the
  workflow for downstream products (#163).
- Build backend pins move to `setuptools==84.1.0` and `wheel==0.46.2` (#110, #111), which close the
  open Dependabot alerts on the build backend. The wheel's file list is unchanged.

## 0.19.0 - 2026-12-05

First formal release (operator decision D12, campaign sce-realization-fidelity-w4). Earlier
versions were never tagged; consumers pinned exact commits, and the factory's interim pin is
`6fa635d`. Release notes: `docs/release/v0.19.0/RELEASE-NOTES.md`.

Authority revision: `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598`

- Version 0.19.0 in `pyproject.toml` and `SemanticCompiler.version`; `tests/test_release_identity.py`
  fails when the package version, the runtime `__version__`, this heading or the claimed authority
  revision disagree, and refuses an undated heading when the release is tagged.
- Reproducible release artifacts. The build backend is pinned exactly
  (`setuptools==80.9.0`, `wheel==0.45.1`). `tools/release_build.py` builds the wheel and sdist twice
  from `git archive` exports of one commit with `SOURCE_DATE_EPOCH` set to the commit time, writes
  the sdist as a canonical archive (sorted members, clamped times, neutral ownership, fixed gzip
  header), and records both builds' sha256 (`l9.semantic-compiler.release-build/v1`). This replaces
  the F02 finding that wheel zip bytes differed between rebuilds.
- Dependency realization seam (DEP-C, ADR-0007 amendment 2026-12-05). Target-binding selection is
  product-kind aware: a binding applies when its `applies_to.product_kind` is the product's kind,
  and its technology and transport come from the binding, not from constants. `birth-closure` runs
  the Node stage, strict birth-ready and the node artifact fields only for `node`; any other kind is
  lowered under its own binding without node-build, Gate transport or constellation identity, and is
  refused if it exposes Gate actions. With the admitted catalog (@95015fcb) a `dependency` has no
  binding and is refused at the binding stage with a typed `UNRESOLVED_REFERENCE` naming the kind,
  the revision and `Quantum-L9/.github#305`. Node selection and the node closure are byte-identical
  to before. No dependency binding is admitted; the one used by
  `tests/test_dependency_realization_seam.py` is a test-only `synthetic_*` fixture.
- Closure harness data files (W4-STATE G1-C, ADR-0007 additive note). The emitted
  `l9.conformance-closure/v1` `driver_factory` carries an optional `data_files: [{path, sha256}]`,
  matching l9-conformance@42dcd69a. Entries are only admitted product declarations, today
  `conformance.harness_surface_ref`. They are product-relative, outside `harness_root`, raw-bytes
  `sha256:`, sorted and unique, and the field is omitted when empty. Birth requirements record the
  typed unknown `harness_data_files_undeclared`, because no admitted declaration names the other
  files a harness reads.
- Second real product through the compile path: `tests/specimens/content-to-record/` holds the
  `l9.content-to-record` v1.1 candidate (provider-neutral content to target record) and
  `tests/test_content_to_record_specimen.py` compiles it through `product-lock` and `product-build`
  against the canonical authority store. The candidate needed two source corrections before it
  would compile (a missing `projection_compilation` block and a missing
  `provenance.source_revision`), and its topology revision moved to 0.2.1 so the exact digest
  binding stays current. The test asserts the product identity, the verified authority revision,
  the exact topology binding, and that the unresolved set is exactly the six unknowns the pack
  declares, so a candidate can compile without pretending to be resolved.
  Two further corrections keep its false gates honest: the five domain contracts are each
  declared as a digest-bound `coordinate` in its own file (the custom combined document indexed no
  identity, so contract, port and adapter closure were false by accident), and the inherited
  `l9.pattern/authority-candidate-admission@1` is declared (topology 0.2.2). The only false gates
  left are `repository_structure_realized` (no implementation source) and the declared unknowns.
- Birth-ready acceptance (ADR-0010). `node-build` and `birth-closure` gain `--birth-ready`, a
  strict mode that leaves every existing behaviour and exit status untouched when absent:
  - `passes/birth_ready.py` owns the predicate: no blocking Unknown outside the externally-owned
    coordinates (`node_id`, `internal_url`, and the `deployment` family of the l9-deploy deployment
    profile), the `server_entrypoint` obligation discharged, `src/<package>/asgi.py` defining
    `build_app`, all eleven birth artifacts present, an installable distribution with its
    `pyproject.toml`, and no product flag waiving declared conformance classes.
  - `node-build --birth-ready` verifies the written package byte-for-byte, then binds the closure of
    the same artifact; the two manifests must share a `manifest_digest`, and a refusal clears any
    earlier closure evidence.
  - `passes/binding_selection.py` makes `--target-binding` optional only when the pinned catalog
    declares exactly one applicable binding for the product kind, and refuses with every candidate
    when several do.
  - `--source-root` rebases the five declaration inputs on one bounded source root; the bare
    filename defaults are unchanged.
- `compile_birth_closure` gains `strict`, which refuses a product that declares conformance classes
  without `final_conformance_required: true` instead of returning an unbound requirement record.
- `node_runtime.lifecycle` names one declared object the SDK runs as the node's startup hook. It is
  constructed, passed to `create_app` as `lifecycle_hook`, and recorded in `.l9/node-runtime.json`;
  omitting it leaves the generated entrypoint unchanged. This is generic runtime lifecycle support:
  the compiler knows the protocol, not the product's initialization.
- `--source-root` now bounds *explicit* inputs too: an overridden path is resolved under the root
  and refused with `INVALID_SPEC` when it escapes, instead of being read from the caller's
  directory.
- `--birth-ready` compares the closure's artifact digest with the written node *before* persisting
  anything, and clears the closure on a mismatch, so a refusal cannot leave conformance evidence
  for a different artifact.
- `node-build` reports `target_binding_selection` (`explicit`, or `unique_applicable_catalog_entry`
  with the catalog revision and the single candidate), so an untyped coordinate is never silent.
- The birth-ready vocabulary names the deploy coordinate the compiler actually emits. ADR-0009
  replaced the two pre-0.18.0 literals (`l9-deploy deployment-profile/v2`, `image build contract`)
  with one field family -- `deployment`, `deployment.<field>`, `deployment.environment.<NAME>` --
  so `is_externally_owned()` recognises the family instead of a stale list. Without it a declared
  deployment block was refused at birth for coordinates the compiler must never fabricate.
- `deployment_profile` no longer refuses a declared `deployment.environment` value when no
  `node_runtime` graph is declared: consumption is unknown, not false, so the profile is withheld
  with the `node_runtime` Unknown instead of turning an incomplete declaration into a hard error.
  A value no object consumes is still refused once a graph exists.
- The State specimen overlays the `deployment` block State owns
  (`environment.L9_STATE_MONGO_DATABASE: l9_state`) without touching the immutable 711da68 evidence
  bytes, so the birth-ready and birth-closure paths compile the same declarations State must make.

Release narrative before 0.14.0 lives in `README.md` ("Adversarial hardening") and `docs/adr/`.

## 0.18.0 - 2026-11-16

- Node deploy artifacts (ADR-0009, campaign L9-NODE-PIPELINE-01 lane E). `node-build` now emits
  `.l9/deployment.yaml` and `Dockerfile` from the birth pipeline. The two `undetermined_artifacts()`
  Unknowns are removed:
  - The l9-deploy `l9.deployment-profile/v2` schema, with the `l9.health-probe/v1` schema it
    references, is a pinned compiler input. It is byte-exact from `Quantum-L9/l9-deploy@6a95731` in
    `resources/l9_deploy/` and verified by git blob, SHA-256 and `$id` on every load. The birth
    record carries the pin (`birth.deploy.schema_input`).
  - `.l9/deployment.yaml` holds only the product-determined part (project, artifact image, runtime
    port and user, `/v1/ready` probes, release, migrations disabled, secrets). It never holds
    `targets`, and it is validated against the pinned schema before emission.
  - The candidate binding `l9.binding/python-gate-node-image@1` (extends `python-gate-node@1`)
    determines the base image, the two-stage build and the serving command:
    `uvicorn --factory <package>.asgi:build_app` on `0.0.0.0:8000`.
  - The new RepositorySpec declaration `deployment` (`l9.node-deployment/v1`) holds `owner_team`,
    `secrets_project_slug` and values for the non-secret `node_runtime` variables. Anything
    undeclared is a typed Unknown, and the file it blocks is not emitted.
  - The runtime contract names the SDK verifying keys (`L9_VERIFYING_KEYS_JSON`) and the container
    bind (`HOST=0.0.0.0`).
- New specimen `tests/specimens/l9-state-9c97188` (State's RepositorySpec at the birth-payload head).
- The version-stamped 711da68 rehearsal conformance-IR digest is re-pinned.

## 0.17.0 - 2026-11-15

- Per-class conformance (ADR-0008), contract change to the product lock and the conformance
  closure. A node with several conformance classes declares one fixture profile and one
  fixture-case set per class:
  - Lock: `resolved_product_closure.conformance_profiles`, one coordinate per declared profile ref
    (`semantic_ref`, `conformance_class`, `owner_repository`, `owner_revision`, `path`, `digest`,
    `authority_status: candidate_not_admitted`). `conformance_profile_coordinate_bound` and
    `conformance_profile_artifact_current` verify every coordinate and its raw bytes. The single
    `conformance_profile` binding is unchanged.
  - `product-lock --conformance-root R --conformance-revision C` resolves each profile from the
    owner catalog (`catalog/INDEX.yaml`) in the owner's git object store, then verifies and
    materializes it. `verify_product_lock` accepts this one optional closure key.
  - Rehearsal and `birth-closure` accept one `fixture_case_refs` document per class, keyed by
    `conformance_class` + `profile_ref`. The documents are combined deterministically in
    `required_classes` order into one fixture IR, one conformance IR (every class profile declared)
    and one suite. Fail closed on a class with no set, a set for an undeclared class, a duplicate
    class or profile, a profile bound to another class, and a law or case owned by two sets.
  - `l9.conformance-closure/v1` gains `fixture_case_sets` (keyed products only), one digest-bound
    entry per class with its profile digest and `candidate_not_admitted`.
- The version-stamped 711da68 rehearsal conformance-IR digest is re-pinned.

## 0.16.1 - 2026-11-15

- Fix (`node-build`, `birth-closure`): the compiled node now carries every product module the
  declared conformance driver (`repository_structure.conformance_driver`) imports. The static import
  closure was seeded only from the Gate-bound coordinates and runtime seeds, so a product module
  reached only through the conformance harness was silently dropped (State: `l9_state/retention.py`,
  imported by `l9_state_conformance_harness`, made every executable conformance case `error` against
  the compiled node). The driver module now seeds the closure: harness files are traversed but never
  packaged and add no node dependencies; every product module they reach, and its own closure, is
  packaged. Fail closed: a declared driver that does not resolve, or a harness-imported product
  module with no source file, refuses node-build naming the module and its importer.
- Node manifest `packaging.conformance_driver_seeds` records the driver module that seeded the
  closure (empty when no driver is declared).
- The version-stamped 711da68 rehearsal conformance-IR digest is re-pinned.

## 0.16.0 - 2026-11-15

- New command `birth-closure` (ADR-0007): `birth-requirements.json` (birth class, conformance
  requirement, one profile admission candidate per required class) and, when the topology declares
  `conformance.final_conformance_required: true`, the conformance closure under `conformance/`
  (`closure.json` `l9.conformance-closure/v1`, conformance IR, fixture IR, pytest/v2 suite, node
  artifact). A required closure that cannot be built refuses with exit 2; it is never omitted.
- Compiler-local candidate binding `l9.binding/conformance-closure@1`: byte-exact fixture-IR,
  conformance-IR and harness-surface schemas from `Quantum-L9/.github@41df652b` (v3.40.0
  candidate), verified before use; closures record `candidate_not_admitted`.
- New optional RepositorySpec fields `repository_structure.conformance_driver` and
  `repository.birth_class`.
- `rehearse()` records the validated fixture IR under `artifacts.fixture_ir`.

## 0.15.0 - 2026-11-15

- `.l9/repo-contracts.json` adds `tooling_profile` (`python` | `typescript` |
  `python+typescript`) beside `compiled_documents`, from ProductTopology
  `distribution.artifact_forms` only (ADR-0006); never from file shapes. Undeclared or unmapped
  ecosystems omit the field and record a typed Unknown. Only `python_package -> python` is mapped.
- Stable reader `repo_contracts.declared_tooling_profile`; constant `TOOLING_PROFILES`.
- Evidence: State golden index declares `python`.

## 0.14.0 - 2026-11-14

- Compiled node documentation (ADR-0005, supersedes part of ADR-0004): `node-build` and
  `repo-contracts` emit `README.md`, `AGENTS.md`, `llm.txt` and `ARCHITECTURE.md` from compiled
  facts only; undetermined values are rendered `unresolved`; output is byte-deterministic.
- Product prose: a RepositorySpec `source_surfaces` entry with
  `semantic_role: compiled_document_prose` under a declared documentation root is carried into one
  `l9:product-prose` region with source path and digest.
- `.l9/repo-contracts.json` adds `compiled_documents: [{path, sha256}]`; `.l9/ownership.yaml`
  lists the documents as compiler-derived; `verify_node_build` attests them.
- Drift: `repo_contracts.check_compiled_documents(root)` and `repo-contracts --check`
  (recompile and diff, exit 1 on drift, writes nothing).
- Breaking: `repo-contracts --agents-md` is refused; `RepoContractsBuild.agents_block` and the
  `agents_md_text` argument of `write_repo_contracts` are removed.
- Evidence: State at Quantum-L9/l9-wip `ec92985b` (PR #40), `tests/golden/l9-state-ec92985`.
