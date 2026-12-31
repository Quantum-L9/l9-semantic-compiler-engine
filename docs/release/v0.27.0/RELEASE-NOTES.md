Status: prepared 2026-12-30 and held. The release is the operator's decision. The merge commit of this pull request is the release revision, unless `main` moves before Core's release engine runs.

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

## 2. Consumer-visible changes

`CHANGELOG.md` `## 0.27.0` states them in full.

| Pull request | Change |
|---|---|
| #272 | Outbound adapters written from a declaration: a record store on PostgreSQL, sign-in, and a port without a provider. |
| #273 | The deploy files of a service, from its `uv.lock` and `deployment` block, which 0.26.0 did not read. |
| #274 | A function of the product inside a declared store only reads. |
| #277 | `when` and `otherwise` mean one thing wherever they stand in a store declaration (ADR-0036, amendment). |

#275 runs the acceptance on PostgreSQL in the nightly suite. #271, #279 and #282 are documents.

## 3. What a consumer has to do

A product that is no service, and declares no port realization, has nothing to do. Its manifest digests are new, because
every artifact embeds the compiler version.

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
Who generated a store from `main` before #277 runs `port-realize --check` again:

- A column of `set` that says `when` and `otherwise` gets another adapter, because `otherwise` stood there for a missing
  value only. The file is reported as stale, and `package-build` refuses it until it is generated again.
- Two declarations that were accepted are refused: a `when` with nothing after it, and a needed column whose `otherwise` can
  itself have no value.

## 4. What is not in it

- Changing the schema of a store that holds data.
- A provider besides PostgreSQL, and any adapter to a provider of something else than storage and sign-in.
- `--birth-ready` for a service.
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

This is a minor release. It adds a command, declarations and generated files.

`birth-closure` refuses a service that 0.26.0 built when its `uv.lock` or its `deployment` block cannot be used (section 3).
`package-build` does not read either, and builds it as before.

## 7. Version restamp

Every artifact embeds the compiler version, so every version-pinned digest moves. The moves are version-only and
re-recorded from tool output (`docs/release/v0.27.0/VERSION-RESTAMP.md`).
