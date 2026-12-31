# ADR-0039: A generated Gate handler enforces its request contract

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane NODE-C2A, finding SCE-1, 2026-12-31. It
implements a map the admitted binding already states; no semantics change.

## Context

- `l9.binding/python-gate-node@2` maps `action_request_contract` to
  `handler_request_validation_against_the_declared_contract`. The generated handler gave the packet's payload
  to the behavior without a check.
- The behavior cannot make up for it. Under `l9.schema/behavior-contract@1` a member no input names is not
  read, and a behavior has no way to bound the length of a text. So a request with an unknown member, an empty
  identifier or one that is too long was answered, and could reach a port.
- The compiler can already write a schema that enforces a contract: `l9.binding/json-schema-2020-12@2`, from
  an `l9.structural-requirements-ir/v1` document (ADR-0018). `node-build` did not use it.

## Decision

1. **The structure comes from a declared source.** The document is the one file under the RepositorySpec's
   `source_surfaces.authoritative` whose `contract.ref` is the action's request contract. It is found by what
   it states; a file nobody declares is not read. The document is checked against the pinned grammar and
   rendered by the binding above, so a node and `compile` enforce the same keywords.
2. **No schema, no node.** An action is refused when no declared source, or more than one, states its request
   contract, when the document is invalid, and when it leaves requirements unresolved. The refusal names the
   action, the contract and the reason. The binding's own rule is that an unresolved action contract fails
   closed. A handler that lets everything pass is never written, and `lower_python_node` refuses it too if a
   caller hands over no schema.
3. **The check is the first statement of the handler.** `request_contracts.py` holds each schema and
   `require_request`. A refused payload raises `ValueError`, which the Gate SDK answers as `invalid_request`
   with status 400. The message names the action and never a value of the request. It is no outcome of the
   behavior, because the behavior did not run.
4. **No new dependency.** The judge is about 80 lines of real source in `passes/payload_validation.py`, copied
   as `ast` nodes, as the helpers of ADR-0019 are. It knows exactly the keywords the binding renders, and a
   changed binding text is refused before it is used. Its tests compare it with two other judges of the same
   contract: `holds`, which reads the document and not the schema, and `jsonschema`.
5. **The lock pins the grammar** for a product whose binding maps `action_request_contract` and generates
   behavior. No other lock changes.

## Consequences

- **`node-build` now refuses a node it used to build.** This concerns only a node with generated behavior
  (`l9.binding/python-gate-node@2`). Before, it compiled without a structure document and accepted every
  request. To compile again it has to:
  1. state the structure of each generated action's request contract in one complete
     `l9.structural-requirements-ir/v1` document, whose `contract.ref` is that request contract;
  2. declare that file under `source_surfaces.authoritative` of its RepositorySpec;
  3. run `product-lock` again, because the lock has to pin `structural_requirements_ir.schema.yaml`.
- No committed node of the organization is affected. On 2026-12-31 a code search over the default branches of
  its repositories found the binding, the generated handler and `behavior_contract_ref` only in the
  Foundation, in projections and validators of it, and in this repository's own fixtures.
- An action bound to product code is unchanged. Its handler is the product's own, and the compiler does not
  see whether it validates.
- Packages and services are unchanged. Their bindings map no request contract to a handler.
- A schema is kept as JSON text, because it may nest deeper than the brackets of a Python source may.
- The judge uses one Python frame for each level of the value. A request nested about as deep as the
  interpreter's recursion limit ends in `RecursionError`, before the behavior runs. It is answered as an
  internal error and not as an invalid request.
- The result contract is not enforced. The binding says the outcome value is returned unchanged.
