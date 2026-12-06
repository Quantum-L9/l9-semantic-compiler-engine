# A4 — Obligation-to-binding satisfaction: specification

Campaign `scu-2026-12`, lane A4, builder. This spec restates the CTO's lane brief as acceptance criteria,
records the lane-local decisions, and tabulates which of A0's hand-built realizations the derivation now
reproduces.

**Base.** Built on #118's head, the A3 branch `claude/scu-2026-12-a3-pattern-port-obligations` at
`f07d7db`. #118 has since merged as `9208b98`, and `main` was merged in, not rebased.

**Inputs:**
- `port_obligation_ir` from A3: `src/l9_semantic_compiler/passes/pattern_port_obligations.py`.
- The pinned `l9.binding-catalog/global@1` at `authority/admitted/.github/binding_catalog.yaml`, blob
  `55ba048`, already in `_CANONICAL_CATALOG_PINS` and unchanged.
- The subject's declared ProductTopology.

## Acceptance criteria

1. Every obligation derived for the State witness (`tests/specimens/l9-state-354a177`) and the Cog
   declared candidate gets exactly one status: `SATISFIED` with binding ids, `UNSATISFIED`, or
   `UNRESOLVED`. Each status carries a field-level trace.
2. A `forbidden_surface` obligation is `SATISFIED` only by proven absence in the declared topology.
   Missing evidence is `UNRESOLVED`.
3. An AST test asserts the new module has no branch on a product, pattern or binding id. A test
   asserts no binding or binding kind is added: the catalog blob is unchanged, it holds 7 bindings, and
   its families are `provider`, `target` and `validation`.
4. This spec tabulates which of A0's hand-built realizations the derivation reproduces and which it
   does not, with reasons.
5. Output is produced only behind A3's pending-admission gate. A3's IR, its default command output,
   existing receipts and admitted outputs stay byte-identical.

## Decisions (lane-local)

- **Matching** is exact equality of a normalized token: lower case, with whitespace, `-`, `.`, `/` and
  `:` replaced by `_`. It compares the obligation's value with a declared key or scalar value of a
  binding, or of the topology. Nothing is fuzzy or substring-based.
- **Declaration by key name is boolean-only and fails closed.** This is the CTO decision on audit
  F120-3, which supersedes the F120-1 and F120-2 rules. Those rules used a value grammar and a
  denylist; F120-3 showed a denylist cannot be sound, so both are deleted.
  - A mapping key whose name equals an obligation token declares that token only when its value is
    the boolean literal `true`.
  - Every other value never declares the key's token, in a binding or in the topology: strings of
    any content (`Unknown`, `UNRESOLVED`, `forbidden`, `deferred`, identifiers), numbers, `null`,
    `false`, and collections, empty or not. Such a value never SATISFIES an obligation and never
    marks a forbidden surface present. The obligation stays UNRESOLVED unless a forbidden list
    proves absence.
  - Declaration by value is a separate rule and is unchanged. A scalar field value that equals a
    token is an explicit declaration of it, for example State's
    `python-gate-node@1 target.transport_technology: gate-sdk`.
  - The witness tables did not change: State is 2/0/52 and Cog is 1/10/1. No witness result came
    from key-name affirmation or from a collection value. Both State SATISFIED results come from a
    declared scalar value, and the Cog result comes from a forbidden list.
  - The auditor tests for F120-1, F120-2 and F120-3 are kept byte-identical, all three pass, and
    each is registered in `repo-test-fast`.
- **Binding applicability** uses only declared fields:
  - When a binding declares `applies_to`, every key must equal its declared topology counterpart. The
    only key the catalog uses, `product_kind`, is compared with `product.kind`. An `applies_to` key with
    no known counterpart leaves the binding not applicable, and the reason is recorded.
  - A `provider`-class binding applies when `provider.technology` equals a declared
    `providers.allowed[].provider`.
  - Every other binding maps IR classes, not products, so it is not applicable to a product subject.
- **Structural and capability status:**
  - `SATISFIED`: an applicable binding declares the token. The binding id and field path are recorded.
  - `UNRESOLVED`: applicable bindings exist, but none declares the token. The candidate ids are listed.
  - `UNSATISFIED`: no catalog binding applies to the subject at all.
- **`forbidden_surface` status:**
  - `SATISFIED`: the topology declares the token only inside a list held under a key containing
    `forbidden` or `prohibited`.
  - `UNSATISFIED`: the topology declares the token anywhere else.
  - `UNRESOLVED`: the topology does not declare the token.
- **Wiring:** `l9-semantic-compiler pattern-port-obligations --with-binding-satisfaction` emits
  `{port_obligation_ir, binding_satisfaction}` and requires `--topology`. Without the flag, the
  command's output is A3's IR, byte for byte.

## Witness results (at `main` `9208b98`)

| Witness | Obligations | SATISFIED | UNSATISFIED | UNRESOLVED | Applicable bindings |
|---|---|---|---|---|---|
| State (`l9.state`, kind `node`) | 54 | 2 | 0 | 52 | `l9.binding/python-gate-node@1` (via `applies_to.product_kind`), `l9.binding/provider/mongodb@1` (via `providers.allowed[0].provider`) |
| Cog declared candidate (kind `dependency`) | 12 | 1 | 10 | 1 | none |

- **State, SATISFIED:** `runnable-node@1` and `semantic-core-gate-adapter@1` both have `role:gate_sdk`.
  `python-gate-node@1` declares `target.transport_technology: gate-sdk`.
- **State, UNRESOLVED:** all 7 `forbidden_surface` obligations. The State topology's forbidden lists
  name related surfaces, such as `direct_peer_routing`, but never the pattern's exact tokens, such as
  `direct_peer_routing_when_gate_is_required`.
- **Cog, SATISFIED:** `implicit_gate_registration`, declared absent in
  `consumption.forbidden_consumption_modes[1]`.
- **Cog, UNRESOLVED:** `separate_runtime_identity_without_explicit_node_binding`. Nothing declares it.
- **Cog, UNSATISFIED:** the 10 non-forbidden obligations. No catalog binding applies to a dependency
  product.

## A0 hand-built realizations: reproduced or not

A0 found 9 realizations written by hand against bindings or inside the compiler (A0 census,
Realization column).

| A0 row | Pattern | A0 realization | Reproduced by derivation + A4? | Reason |
|---|---|---|---|---|
| 2, 4 | `semantic-core-gate-adapter@1`, `runnable-node@1` | R1 `node_birth.py:535,560,597` via `l9.binding/python-gate-node@1` | **Partly** (State) | The binding is found applicable to the State node from its declared `applies_to`. Only `role:gate_sdk` is declared verbatim. The binding's `maps` vocabulary (`composition_root`, `inbound_interface_action`, …) differs from the pattern vocabulary, such as `health_readiness`, `capability_manifest` and `node_adapter`, so the rest stay UNRESOLVED. No canonical record relates the two vocabularies, and A4 invents none. |
| 1 | `semantic-core-provider-adapter@1` | R8 `provider_compatibility.py:120` | **No** | Neither witness selects the pattern (A5 M4). `mongodb@1` is found applicable to State, but no selected obligation names a token it declares. |
| 5 | `reference-model-conformance@1` | R3 compiler self-check (`engine/compiler.py:15,38`) | **No** | Not selected by either witness (Cog lists it as optional only), and it is compiler-internal machinery, not a catalog binding. |
| 6 | `fixture-backed-conformance@1` | R2 `fixture_ir.py`, `conformance.py` | **No** | Not selected by either witness. The realization runs through `l9.derivation/law-to-fixture@1` and the `pytest/v*` bindings, which map IR classes and do not apply to a product subject. |
| 7 | `canonical-source-derived-projections@1` | R7 `projection.py:190,352` | **No** | Not selected, and the realization is compiler-internal. |
| 19 | `stage-scoped-semantic-compilation@1` | R4 `engine/stages.py` | **No** | Not selected, and compiler-internal. |
| 20 | `proof-carrying-stage-state@1` | R5 `engine/receipts.py` | **No** | Not selected, and compiler-internal. |
| 21 | `incremental-semantic-recompilation@1` | R6 `engine/incremental.py` | **No** | Not selected by either witness (only the compiler's own topology declares it), and compiler-internal. |
| 3 | `dependency-package@1` | A0: MISSING | **Confirmed missing** | For Cog, every non-forbidden obligation is UNSATISFIED, because no catalog binding applies to a dependency product. |

## Out of scope

- Relating a binding's `maps` vocabulary to pattern role or obligation names. That needs a canonical
  mapping record, a `.github` successor that is not written here.
- Proving that a surface is absent by exhaustive topology search.
- Qualifying or executing any binding.
