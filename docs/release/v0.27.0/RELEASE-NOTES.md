Status: prepared for 2027-01-01 and held. The release is the operator's decision. The merge commit of this pull request is the release revision, unless `main` moves before Core's release engine runs.

# l9-semantic-compiler v0.27.0: release notes

This document is not authority. Nothing here authorizes a tag, a GitHub Release or any package
publication.

Version: `0.27.0` (previous `0.26.0`, tag `v0.26.0`, published by Core's release engine). `pyproject.toml` and
`SemanticCompiler.version` read `0.27.0`.

Authority revision: `Quantum-L9/.github@d00784301547a2e3fd97ff2fbb36b22093d7deff`

This is `_CANONICAL_AUTHORITY_REVISION`. It is the pin of 0.26.0 (Semantic Foundation v3.67.1, admitted).

## 1. Why this release exists

A service compiled at 0.26.0 has routes, behavior and an entrypoint, and nothing behind its ports. Each product would write
storage, transactions, tenant separation and sign-in by hand. A product that declares them needs a released compiler that
reads the declaration.

It also closes defects found when whole products were compiled: a node that answered requests its contract refuses, code
that only raises counted as an implementation, and compiled packages that do not fit together were accepted. So 0.27.0
refuses products that 0.26.0 built. Section 3 names the cases.

## 2. Consumer-visible changes

`CHANGELOG.md` `## 0.27.0` states them in full.

| Pull request | Change |
|---|---|
| #272 | Outbound adapters written from a declaration: a record store on PostgreSQL, sign-in, and a port without a provider. |
| #273 | The deploy files of a service, from its `uv.lock` and `deployment` block, which 0.26.0 did not read. |
| #274 | A function of the product inside a declared store only reads. |
| #277 | `when` and `otherwise` mean one thing wherever they stand in a store declaration (ADR-0036, amendment). |
| #278 | A refused behavior contract says every rule it breaks and where. `repo-contracts` refuses a projection that is declared and names no output. |
| #280 | The handler of a generated Node checks the request against its contract before the behavior runs (ADR-0039). |
| #283 | A generated store writes its schema without `print()`, which a repository made by the factory may not call. |
| #284 | The command `local-call-module` writes the module the conformance cases of a product call (ADR-0041). |
| #285 | Code that only raises is not an implementation. Generated packages carry `py.typed` (ADR-0039, addendum). |
| #286 | A refused build leaves what is sound in `partial/`, and every build says what it leaves unrealized (ADR-0040). |
| #287 | Packages that fit alone and not together are refused (ADR-0042). |
| #289 | `implementation-build` and `node-build` take `--consumed-package`. |
| #291 | `birth-closure` takes the package that `package-build` recorded, with `--stage-store` (ADR-0043). |
| #292, #293 | A package is judged by the relation the product declares, and the output says what was consumed. |
| #294 | `birth-closure --birth-ready` of a service lists what it still has to fulfil, and still refuses it (ADR-0044). |
| #295 | The output names the source of the compiler, so two working copies of one version are told apart (ADR-0045). |
| #296 | Damaged declarations are refused by name, and a refused build names the unavailable operations it knows. |

#275 runs the acceptance on PostgreSQL in the nightly suite. #281 and #288 change tests only. #271, #279, #282 and #290 are
documents.

## 3. What a consumer has to do

Every artifact embeds the compiler version, so every manifest digest is new. A product that consumes a compiled package is
compiled against the package this release makes. Every generated node, package and service also gets a `py.typed` file, and its
`pyproject.toml` names it (#285).

### What 0.26.0 accepted and 0.27.0 refuses

This concerns every kind of product. No other case is known.

| Who | Refused | What to do |
|---|---|---|
| A node with generated behavior (#280) | `node-build`, and `birth-closure` of a node that requires final conformance, refuse a generated action when no declared source, or more than one, states its request contract, or when that document is invalid or leaves something unresolved | state each request contract in one complete `l9.structural-requirements-ir/v1` document, declare the file under `source_surfaces.authoritative` of the RepositorySpec, and run `product-lock` again: the lock that 0.26.0 derived does not pin the schema of that document |
| Any product with an adapter or an inbound port whose every method only raises (#285) | it counts as unresolved, and the build that needs it is refused. Code that can answer in any way this check cannot rule out is accepted as before | write the implementation. For an outbound port, and only for one, the product can declare that nobody provides it yet: see below |
| A product that consumes packages (#287) | two packages with one import name or one distribution name; one package in two builds; two packages that provide one required contract, when no declaration says which is meant | one name twice: the owner of one package renames it. Two builds: compile every consumer of the shared package against the same build of it. Two providers: consume one of the two products only, or see below |
| A product that consumes packages (#292) | the package of a product it names only with `invoke` or only with `provide_to` | do not pass that package: an `invoke` is a remote call, and `provide_to` says who may use this product. When the package does run inside the product, declare `compose` |
| A RepositorySpec with `projection_compilation: {status: declared}` and no output (#278) | `repo-contracts`, with and without `--check`, exits 2. It still writes or compares the documents | name the outputs, or state that none is declared |
| A service with a `uv.lock` or a `deployment` block (#273) | `birth-closure` refuses what it cannot use | see below |

**An outbound port that nobody provides yet (#285).** `port-realize` writes a whole file and never replaces one it did not
generate. So the placeholder has to go first:

1. Give the adapter a file of its own. Bind it as `implementation_ref` of the port and of its adapter, which stands under
   `adapters.outbound`, and as `call` of its object in `node_runtime`, when the product has one. Remove `args` and
   `kwargs` from that object: the generated class takes none. No check sees them, and the service then fails at its start with a
   `TypeError`. Update the digest of the topology in the RepositorySpec.
2. Delete the placeholder. No file may stand at the new path.
3. Write a document with `schema: l9.unbound-port/v1`, `port_ref`, `implementation_ref` and `reason`, and list its path under
   `port_realizations.documents` of the RepositorySpec, beside `schema: l9.port-realizations/v1`.
4. Run `port-realize`, commit what it writes, and build. A call of the port is then answered as unavailable.

For an inbound port `port-realize` refuses such a document. It needs an implementation.

**Two providers of one contract (#287).** A service whose adapter is generated names the product it means in the `composition`
of that adapter. A product that writes its adapters itself has no field for it. It can consume both packages only when each
provides the contract under a capability of its own, and the product requires both capabilities. That is a change of one of the
two packages, not only of the product that consumes them.

A consumed package whose evidence is missing or cannot be read is refused by name (#289). 0.26.0 ended there with a traceback.

A Node with generated behavior that builds also answers differently. Compiled at 0.26.0, its handler passed a request on without
checking it. Now a request that the contract refuses is answered as `invalid_request` with status 400.

### What else a reader of the output sees

- A build that is refused over a behavior contract or an open implementation may leave a folder `partial/` beside its refusal
  (#286). Nothing in it is a finished output, and every command that reads one refuses it.
- `package-build`, `implementation-build` and `node-build` print `unrealized_declarations`, what a product declares and no
  output realizes (#286), and since #295 also in a refusal from after the product model. A build with a consumed
  package prints `consumed_products`: the relations, the target binding and the kind of each (#292). A kind reads `not_stated`
  when the catalog states no single one, and `not_readable` when the catalog cannot be read (#293).
- The five build commands print `compiler_source`, a digest over the code and the packaged data of the installed compiler, and
  `--version` prints version and digest (#295). These do not print it: a refusal from before the product model, every
  typed refusal of `product-build`, every refusal of `birth-closure`, and `node-build --birth-ready`. An unresolved product also
  ends `product-build` with exit 2, and that report has the digest. No file of a build names the digest.
- `birth-closure --stage-store` takes a recorded package only from the same source of the compiler (#295). A record of another
  one, or a record without this digest, is refused as `predecessor_stale`. Run `package-build --stage-store` again.
- `birth-closure --birth-ready` of a service still exits 2 and writes no closure, as in 0.26.0, but it now says what is open
  (#294). `diagnostics.birth_ready` lists every requirement the admitted rules state for a service: `fulfilled` with its
  evidence, `missing` with the field or artifact, or `not_decidable` with the question and who answers it. What this compiler
  itself asks of a birth package is a list of its own. A service is refused even when nothing is missing, because no admitted
  rule says when one is ready. The last refusal says so, with the code 0.26.0 used. Who reads only the exit code or that code
  sees no difference; who reads `diagnostics.refusals` gets more entries.
- A recorded stage also counts source in a folder named `__pycache__`; only bytecode is left out. Recording over a damaged
  store is refused and names the file to remove (#294).
- More refused builds print `unrealized_declarations` than before #295: those with a refused composition, a target binding that
  does not apply, or an unknown that blocks the stage. A list that nobody computed says so.
- A list `unbound_operations` that was not computed says what is known (#296): `known` with `complete: false`, or
  `none_known` with the reason. `realizations_not_read` beside `known` says why the declared port realizations are not in it.
  Neither is a full list.
- `diagnostics.birth_ready.not_applicable` of a service names the requirements that do not apply to it, with the reason (#294).
- Two damaged sections are refused with their path instead of a traceback (#296): a `security` block of a service that is no
  mapping, and a number or a flag as `capabilities.requires`. A dependency or a node with such a `security` block was
  refused before too, without the path. A port realization that is no YAML, or holds a date that does not exist, is refused
  by name.
- On a damaged installation, where a file of the compiler cannot be read, these five commands exit 2 and name the file before
  they write or clear anything (#295). So the output of an earlier run is still there after such a refusal. Who reads the
  output folder looks at the exit code first.
- The residual document lists provided capabilities that no operation reaches, as `capabilities_without_operation`. It refuses
  nothing (#285).
- An unknown that blocks `node-build` no longer stops `implementation-build`, which lists what is still missing (#286).

### A service

A service gets two more lines in its generated runtime, an import and the call that logs a failed start. When it has no
generated adapter, the empty `GENERATED_ADAPTERS` of its service module also gets a type.

`birth-closure` now reads the `uv.lock` beside the RepositorySpec of a service, and its `deployment` block. 0.26.0 ignored
both. What is missing there is a typed Unknown, and the closure is written without the deploy file it blocks. What is there
and cannot be used is refused: the command exits 2 and writes nothing, the conformance closure included. So a service that
0.26.0 built can be refused. Three cases, and what to do about each:

| Refused | What to do |
|---|---|
| "a locked package has a source this binding cannot pin": a `directory`, `path` or `url` source in `uv.lock` | take the package from an index, or from git, and lock again |
| "the lock holds a package more than once": one package locked in two versions, for two interpreters or platforms | narrow `requires-python` or the requirements until one version is left, and lock again |
| "deployment.environment values a variable no node_runtime object consumes" | delete the variable, or let an object of `node_runtime` take it with `env` |

These are not all. By the same rule it refuses:

- a `uv.lock` that is stale against the declared requirements, is not readable, is of another lock version than 1, does not
  hold the service as its own project, or holds a package without a sha256 hash;
- a `deployment` block of another schema than `l9.node-deployment/v1`, with a field that schema does not have, with a value
  of the wrong form, or with a value for a secret variable.

The report says what is wrong and where. The lock is read when the service declares `node_runtime`, requires `uvicorn` and
allows Python 3.12, which the image has. A service that cannot correct its lock yet, and does not need the Dockerfile, gets its
closure as before when no `uv.lock` stands beside its RepositorySpec.

A service that declares a store:

1. runs `port-realize` and commits what it writes, and `port-realize --check` afterwards;
2. declares `psycopg[binary,pool]>=3.2` and, for sign-in, `PyJWT>=2.12` and `cryptography`. An older PyJWT accepts a token
   with a `crit` header it does not know;
3. creates the schema as its owner role from what `python -m <package>.<module>` prints. The service refuses to start on
   another schema, with a role that is exempt from row security, on a database that does not keep text as UTF-8, or on a
   server that is not PostgreSQL 15 to 19.

No release before this one reads a store declaration, so none that a release accepted is refused or changes its meaning.
Who generated a store from `main` before #283 runs `port-realize --check` again:

- Every such store is reported as stale, because two lines that print the schema changed (#283). The schema and its digest did
  not, so a store that holds data still starts.
- Before #277: a column of `set` that says `when` and `otherwise` gets another adapter, because `otherwise` stood there for a missing
  value only. The file is reported as stale, and `package-build` refuses it until it is generated again.
- Before #277: two declarations that were accepted are refused: a `when` with nothing after it, and a needed column whose `otherwise` can
  itself have no value.

## 4. What is not in it

- Changing the schema of a store that holds data.
- A provider besides PostgreSQL, and any adapter to a provider of something else than storage and sign-in.
- A service that `--birth-ready` accepts. It says what is open and refuses, because no admitted rule says when a service is
  ready (ADR-0044).
- A consumed package in the contracts of `repo-contracts` or in the closure of a node. Both commands refuse
  `--consumed-package` by name instead of ignoring it (#289).
- A refusal of two identity dimensions with one identity. The admitted text can be read both ways, so such a product is
  built as before, and the Foundation is asked (#296, R36 in FOUNDATION-REQUESTS.md).
- A way for a dependency to say which of two providers of one contract it means. The Foundation has no field for it (ADR-0042).
- Who made a consumed package. What is checked is that it is unchanged, and the help of `--consumed-package` says so (#292).
- The image binding `l9.binding/python-http-service-image@1` is recorded `candidate_not_admitted`. The declarations of
  ADR-0036 are the compiler's own and need no admission.

## 5. Evidence

- The synthetic register service, on PostgreSQL 16: racing writers, connections that die while they commit, another tenant,
  forged tokens, an issuer that is down, a counted window that ends and begins again
  (`tests/test_port_realization_postgres.py`). Its image was built and run.
- One real service that shares nothing with it: of 43 port operations 33 had no code; 35 need none now, five call one
  function of the product, and three are its adapter to another product. Its witnesses give the same answers on the
  generated store and on ports in memory.
- Two readers attacked the generated store and sign-in. Every defect they found is closed.

## 6. Compatibility

This is a minor release. It adds two commands, declarations, options and generated files.

It refuses products that 0.26.0 built, in the cases of section 3. The report names what is refused and why.

`birth-closure` refuses a service when its `uv.lock` or its `deployment` block cannot be used. `package-build` does not read
either, and is not affected by them.

## 7. Version restamp

Every artifact embeds the compiler version, so every version-pinned digest moves. The moves are version-only and
re-recorded from tool output (`docs/release/v0.27.0/VERSION-RESTAMP.md`).
