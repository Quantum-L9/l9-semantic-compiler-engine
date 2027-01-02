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

## Addendum 2026-12-31: what counts as realized (lane NODE-C2B, findings SCE-4 and CG-8)

1. **Code that only raises realizes nothing.** An adapter, or the implementation of an inbound port, whose every
   method ends in `raise` with no return and no yield is `unresolved` (`passes/realized_source.py`). So are the
   actions that need it, and the build is refused. The check reads structure only. The exception, its message
   and comments make no difference.
2. **Having no provider on purpose is declared.** A document `l9.unbound-port/v1` under the RepositorySpec's
   `port_realizations` that names the implementation keeps it accepted (ADR-0036). That field is read by this
   compiler only.
3. **An adapter is judged as a whole.** One operation that raises beside others that answer is accepted as
   before: every operation has a declared outcome for no answer. For a port generated behavior calls, only the
   operations some behavior calls count, so a `close` that does nothing does not make a placeholder real.
4. **What the source does not decide is accepted as before.** Code is refused only when every other way to answer is
   seen to be absent: an operation given in the constructor or to a dataclass, assigned in the class body or from
   outside, passed on by `__getattr__`, supplied by a decorator or metaclass this pass does not know, or inherited from
   a base that is not found. A public attribute the constructor sets counts too, unless its value cannot be called or
   the operations are known and it is none of them. An outbound port names its interface, whose methods need no body,
   so it is not judged. Only the files that define the code are read: one that another file changes is not noticed.
5. **A provided capability nothing reaches is reported, not refused.** ProductTopology relates the two: an
   interface entry names a `capability_ref`, and a provided capability names its `contract_refs`. No admitted
   rule demands that each provided capability is reached. The residual document of Stage 14 lists those that are
   not, as `capabilities_without_operation`. The key is absent when there are none. Of a `website` nothing is said:
   its bindings ask for no interface entry, because it offers its capabilities by its routes.
6. **`boundary.owns` is not judged.** The Foundation declares it as a reference or free text and relates it to no
   operation. Owner of that gap: `Quantum-L9/.github`.
7. **Every generated Python package carries `py.typed`** (PEP 561) and names it as package data. A marker with
   content the product already has stays the product's. The bytes of `pyproject.toml` and of the evidence change
   for every node, package and service.

## Amendment 2027-01-01: the refusal is the one the behavior contract names

Source: the reverse realization audit of 2027-01-01, finding G8. It replaces the second half of decision 3.

**What was wrong.** A refused payload raised `ValueError`, and the caller got a transport error with status 400. But the behavior contract
of every action names an outcome for an input it does not accept (`invalid_input`), with a value in the product's own form. "An input that
is absent and not optional, null and not nullable, not of its sort [...] selects invalid_input" (`program.input_binding`). The handler
judged first and raised, so for those requests the contract's own answer was never given. A wrong context, such as a missing caller, did
get it. l9-state states the same of its actions: an invalid request is answered with the problem `INVALID_REQUEST`.

**Now** the handler answers every payload that the request contract refuses with the value of that outcome. No variable is defined there, so
the value is the same for every call, and the compiler writes it down. The judge still comes first, and no port is called.

- For a payload the behavior itself would refuse, this is what the contract says.
- For one that only the request contract refuses, such as one with an unknown member, no admitted text names the answer. This is the only
  answer to an invalid input the product states. The Foundation is asked to say so (R8), for packages and services too, which have no such
  check yet.
- The Gate runtime refuses what is no packet, or a packet without what it has to have, as before: with a transport error.
- A guard between the request and its packet, such as an operation id that has to equal the transport key, needs nothing new: the key is a
  field of the context, and a guard compares the two.

An adapter that read status 400 as "my request was wrong" has to read the payload now. No node of the organization has generated behavior.
