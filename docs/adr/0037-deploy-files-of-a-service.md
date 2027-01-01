# ADR-0037: The deploy files of a service

## Status

Proposed (candidate). Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-30. Extends ADR-0009 to products of kind
`service`. Nothing here deploys, and the binding is recorded `candidate_not_admitted`.

## Context

A service compiles to an ASGI application and its entrypoint (ADR-0030). Nothing said how it is installed and served, so
each service would have written its Dockerfile and `.l9/deployment.yaml` by hand. The birth of a Gate node already writes
both (ADR-0009): from the locked dependencies, the declared environment and l9-deploy's own pinned schema.

## Decision

1. The same two emitters write them for a service, into its `birth-package/`. The binding is
   `l9.binding/python-http-service-image@1`, over the same base image, user, port and locked install.
2. It differs from the node's in three things: the service declares `uvicorn` itself, because no Gate SDK brings it. The
   probes ask the readiness path of `l9.binding/python-http-service@1`. No environment is added.
3. The inputs are the node's: `node_runtime`, `deployment` (`l9.node-deployment/v1`) and `uv.lock`. What they leave open is
   a typed Unknown of the birth requirements, and the file it blocks is not written.
4. `targets` stays human-owned.

## Not here

- The schema of a declared store (ADR-0036). The service does not start on a database without it, so a deployment that
  forgot it fails and is rolled back. `python -m <package>.<module>`, run from the image, prints it for the owner role.
- `--birth-ready` for a service. It stays undefined, because no admitted rule says what a service needs for it.
  Superseded by ADR-0044: the mode lists what the admitted rules ask of a service, and stays refused.

## Evidence

`tests/test_service_deploy.py`. On 2026-12-30 the image of the synthetic register service was built from the generated file
and run on PostgreSQL 16: it exits without its schema, and with it answers `/ready`, refuses a caller without a token, runs
as uid 10001 and stops within a second.
