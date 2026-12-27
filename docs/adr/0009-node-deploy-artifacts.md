# ADR-0009: Node deploy artifacts — deployment profile and image build from the birth pipeline

## Status

Proposed (candidate). Source: campaign L9-NODE-PIPELINE-01, lane E. CTO ruling: node deploy files
come from the birth pipeline, never hand-added to node repositories. Supersedes the part of
ADR-0004 that recorded `.l9/deployment.yaml` and `Dockerfile` as permanently undetermined. Nothing
here admits a binding or a deployment.

## Context

At 0.17.0 `passes/node_birth.py:undetermined_artifacts()` recorded two typed Unknowns on every
birth:

- `.l9/deployment.yaml`: "the l9-deploy v2 deployment-profile schema is not an input of this
  compiler";
- `Dockerfile`: "`l9.binding/python-gate-node@1` determines no base image, interpreter build or
  serving command".

The generated composition root already existed: `src/<package>/asgi.py` (`build_app`) constructs
the RepositorySpec `node_runtime` graph from environment variables and composes it through
`create_app` (ADR-0004). What was missing was a pinned deployment-profile schema, a binding that
determines how that root is built and served, and a product declaration for deployment values no
other input determines.

## Decision

### 1. The l9-deploy schema is a pinned compiler input

`schemas/v2/deployment-profile.schema.json` and the `schemas/v1/health-probe.schema.json` it
references are copied byte for byte from `Quantum-L9/l9-deploy` at
`6a9573145619d4febc7e3337e543903d8b9f60aa` into
`src/l9_semantic_compiler/resources/l9_deploy/`. `passes/node_deploy.py` pins each file by its git
blob identity, its SHA-256 and its `$id`. Every load verifies all three and refuses on any
mismatch (`UnresolvedReference`, naming the owner, path and revision). l9-deploy stays the only
owner. The birth record carries the pin as `birth.deploy.schema_input`. When a sibling l9-deploy
checkout is present, a test also checks the pins against the owner bytes at that revision.

### 2. Candidate binding `l9.binding/python-gate-node-image@1`

This is a compiler-local, versioned extension of `l9.binding/python-gate-node@1`, recorded
`candidate_not_admitted`. It fixes facts about the binding mechanism, in the same way the Gate SDK
route and port facts in `node_birth.py` are fixed:

| Fact | Value | Basis |
| --- | --- | --- |
| base image | `python:3.12-slim` pinned by digest `sha256:5b5fe805…5016` (interpreter 3.12) | refused (Unknown) unless the declared `requires_python` admits 3.12 |
| build | two-stage: install `.[<node extras>]` into `/opt/node` venv, copy the venv into the runtime stage | same install target as the generated `Repo.mk` `repo-setup` |
| build tools | `git`, build stage only, and only when a declared requirement is a `git+` URL | declared dependencies |
| user | uid 10001, `non_root` | — |
| bind | `HOST=0.0.0.0`, `PORT=8000` | Gate SDK runtime config: `HOST` defaults to loopback and "containers must set HOST=0.0.0.0"; `PORT` defaults to 8000 |
| serve | `python -m uvicorn --factory <package>.asgi:build_app --host 0.0.0.0 --port 8000` | uvicorn is a declared dependency of `constellation-node-sdk`. Refused (Unknown) unless the node declares that SDK |
| runtime profile | `container-service`, `linux/amd64`, stop grace 30 s | — |
| probes | startup and post-deploy are both `http GET /v1/ready`, expecting 200, timeout 10 s | Gate SDK: `/v1/ready` returns 200 only once the runtime is ready (503 before); `/v1/health` always returns 200 |
| release / migrations | `replace` with automatic rollback, stabilization 30 s; migrations disabled | python-gate-node@1 declares no migration step |
| secrets | `infisical`, `deploy_render` | l9-deploy schema constants |
| required env | `L9_REQUIRE_SIGNATURE=true` | runtime contract `gate_ingress_security.required` |

All interpolated Dockerfile tokens are checked against a safe alphabet before rendering.

### 3. Product declaration `deployment` (`l9.node-deployment/v1`)

Three values come from neither the topology nor the SDK, so the RepositorySpec declares them:

```yaml
deployment:
  schema: l9.node-deployment/v1
  owner_team: <team>                 # -> project.owner_team
  secrets_project_slug: <slug>       # -> secrets.project_slug
  environment:                       # every NON-secret variable the node_runtime graph consumes
    L9_STATE_MONGO_DATABASE: l9_state
```

A missing block or field is a typed Unknown. So is any non-secret `node_runtime` variable without
a declared value. These are refused outright: a value for a secret variable, a value for a variable
the binding owns, a value for a variable no object consumes, and any unknown field. Secret
variables are only ever named (runtime contract). Their values come from the Infisical render.

### 4. What is emitted

`.l9/deployment.yaml` contains only the product-determined part: `schema`, `project` (id is the
repository name, `repository` is the coordinate), `artifact` (`ghcr.io/<owner>/<name>`,
lower-cased), `runtime`, `health`, `release`, `migrations` and `secrets`. **`targets` is
human-owned and never written.** Before emission the document is validated against the pinned
schema with only `targets` dropped from `required`. A violation is a `RenderFailed` defect and is
never repaired. Tests add a fixture target and check that the full schema then passes.

`Dockerfile` is the rendered image build.

Each file is emitted only when fully determined. Otherwise the typed Unknowns name what would
determine it, and birth fails closed. The deployment profile is indexed in
`.l9/repo-contracts.json` (`l9.deployment-profile/v2`), and both files are listed as
compiler-derived in `.l9/ownership.yaml`. The `undetermined_artifacts()` Unknowns are removed. An
absent `node_runtime` stays one Unknown, whose `blocks` now also names both deploy files.

The runtime contract (`.l9/node-runtime.json`) gains the SDK verifying-keys name
(`gate_ingress_security.verifying_keys: L9_VERIFYING_KEYS_JSON`) and the container bind
(`bind: HOST=0.0.0.0`).

## Consequences

- State at `l9-wip 9c97188` determines neither file. It declares no `node_runtime` (so there is no
  composition root) and no `deployment` block. Its packaging already determines the image. To be
  born deployable, State must declare:
  `node_runtime` (Mongo client from `L9_STATE_MONGO_URI` (secret), `MongoStateStore`,
  `ConfiguredContractCatalog`, `CursorCodec` from `L9_STATE_CURSOR_SECRET` (secret),
  `StateService`), and `deployment` with `owner_team`, `secrets_project_slug` and
  `environment.L9_STATE_MONGO_DATABASE` (the database name, which is not guessed).
- Gate signing material (`L9_SIGNING_KEY` / `L9_SIGNING_PRIVATE_KEY`, `L9_VERIFYING_KEYS_JSON`)
  and `L9_ENVIRONMENT` / `L9_NODE_NAME` stay per-environment inputs. They are never emitted as
  values.
- The base image is pinned by tag, not by digest. The git build tool assumes an anonymous fetch.
  A private `git+` dependency needs build credentials from CI, which this binding does not
  determine.
- Required external services (Mongo) are not declared under `services`. A required service needs a
  tcp or command probe naming its own target, and that target is per environment.

## Amendment, 2026-12-27: schema pin moved to `91104d0f`

The pin of decision 1 moves from `6a957314` to
`Quantum-L9/l9-deploy@91104d0fdc668a3f81a759664efd0f831b16e2f4` (l9-deploy #239).

- Every pattern that ended in a bare `$` now ends in `$(?!\n)`. Python's `re` also matches `$`
  before one trailing line feed, so this compiler's validator accepted values that other engines
  refuse. Such a value is now refused.
- The revision also carries optional additions made in between: `operations`, `autonomy`, the
  `restore_command` of a backup, the host `prerequisites` of a target, and the `version_field` of
  an HTTP probe. The compiler emits none of them, and no field became required.
- The `$id` values are unchanged. Emitted profiles are unchanged. `birth.deploy.schema_input`
  states the new pin.
