# ADR-0019: Generated behavior for Gate Nodes, behind a pending-admission gate

## Status

Proposed. Source: campaign SCE-BEHAVIORAL-REALIZATION-01, lane C5, 2026-12-23. The semantics it
implements are a Foundation candidate (`l9.schema/behavior-contract@1`, `l9.binding/python-behavior@1`,
`l9.binding/python-gate-node@2`; Quantum-L9/.github branch `agent/claude-code/sce-br01-fs3`, ADR-057
there). Nothing here is admitted.

## Context

- `classify_obligations` has marked an action `generable` when its contract is in
  `ImplementationAuthority.behavior_contracts` since the first Stage 14. Nothing filled that field.
- Stage 15 rebuilds the authority, so a contract supplied only at Stage 14 would fail the revalidation.
- `_refuse_undetermined_behavior` refused every generable action without reading its own table of
  supported kinds, and the inbound port and adapter of an action had to be bound.

## Decision

1. **One gate, one exact revision.** `product/behavior_candidate.py` reads the behavior-contract
   schema, the binding catalog and the topology schema from git objects at one full commit id, under
   `l9.semantic-compiler.gate/behavior-contract-pending-foundation-admission@1`. The ImplementationIR
   contract and the technology catalog stay the admitted ones and must be byte-identical there. The
   schema's rules must be exactly the ones implemented, and the maps and rules of both bindings must
   have the digests the lowering was written against. The maps are prose, so a key check would miss a
   changed meaning.
2. **One resolution, at every authority site.** `bind_behavior_contracts` resolves the documents the
   topology names. `compile_implementation`, `compile_node` and `compile_package` call it with the
   authority they use. Stage 15 reads the files again, so a changed byte or a changed document breaks
   the stale rule of the ImplementationIR.
3. **A document that does not support generable leaves its operation unresolved** with the failed
   condition as the reason. It is never bound in its place. A malformed `contracts.behavior` list
   refuses the whole build.
4. **Stage 14 follows the binding's own rules.** An inbound port or adapter is generable exactly when
   every action routed to the port is and the manifest gives it no `implementation_ref`; with one it is
   `ambiguous`. A called outbound port needs exactly one bound adapter whose class defines each
   declared operation with exactly the declared parameters, read with `ast`. A parameter the call may
   leave out needs a default, because a call the method rejects would count as unanswered.
5. **A generated or bound adapter satisfies its port** in `composition.dependencies`. The admitted
   schema only says that an unresolved one never does.
6. **The module is built as `ast` nodes** and printed by the existing emitter, which gained the
   statements and operators it needs. The fixed helpers are real source in
   `passes/behavior_runtime.py`, copied as `ast`. RFC 8785 is one of them, carried only by a module
   whose document names it, so no node gains a dependency. Every helper that walks a value is iterative,
   both serializers included: an admitted port answer may nest 1024 levels, and `json.dumps` raises
   `RecursionError` there on Python 3.11.
7. **Some forms differ from the literal map and are equal in effect.** An operator expression inside a
   record or list is computed into a local just before it. A test against null, absence or a boolean
   constant is written with `is`, because the organization lint preset refuses `not x is y` and
   `x == True`. A valid document is lowered whatever its size: a sum of more than 16 operands is
   `sum((...))`, a value under 40 brackets goes through a local, and an outcome or effect whose text
   would be repeated at many sites is one local function. A document below those sizes is written
   as before. The compiler's own recursive passes over a document run on a thread of their own, so the
   caller's depth does not decide; the recursion limit stays, and what does not fit is a typed refusal.
8. **The composition root takes the port objects** as one mapping from `port_ref`, checks that each has
   its declared methods, and registers one handler per generated action through
   `constellation_node_sdk.register_handler`. The server entrypoint fills the mapping from the adapters
   that `node_runtime` constructs.
9. **The label travels.** The Stage 14 receipt, the node manifest, the node receipt and the birth
   requirements carry it. An admitted consumer refuses the output, another candidate revision refuses
   it, and no birth-ready claim is made under the gate.
10. **A name that Python would read as another is refused**, for an object of the construction graph, a keyword
    argument and a bound source module. Python normalizes identifiers to NFKC, and two ids that normalize to
    one were one variable of the entrypoint. This holds for a node without generated behavior too.
11. **A gate emits only the ImplementationIR the binding consumes.** Each pending-admission gate refuses a
    binding whose own rules name another contract than the gate brings.
12. **A binding that is selected only when named** stays out of `applicable_bindings`, so a catalog that
    holds it still offers one implied choice.

## Consequences

- Without the gate every emitted byte is unchanged (evidence in the lane record).
- `python_node.SUPPORTED_BEHAVIOR_KINDS` stays empty. Admission moves the kind there, retires the gate
  and re-measures the two binding digests.
- A port method is never retried and its exception text is not logged or returned. An operator sees
  only the unanswered outcome.
- A dependency is refused until lane C6: its binding lowers only `l9.implementation-ir/v3`.
