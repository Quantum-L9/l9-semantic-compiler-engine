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
- **Only affirming declarations count.** This follows audit F120-1. A mapping key declares its own
  token only when its value affirms it: `true`, a non-empty mapping or list, or a non-empty string
  that is not a negation (`false`, `no`, `none`, `absent`, `disabled`, `off`, `null`). Other values
  never count:
  - `false`, `null`, an empty collection, a negating string, or a value whose meaning is unknown
    here, such as a number, never declares the key's token.
  - On a binding, such a value cannot SATISFY an obligation, so the result stays UNRESOLVED.
  - On the topology, such a value is neither declared presence nor proven absence, so a
    `forbidden_surface` obligation stays UNRESOLVED unless a forbidden list proves its absence.
  - Negating scalar values are never tokens.

- **Unknown is never evidence.** This follows audit F120-2, and the rule is bounded by a grammar
  rather than left open:
  - A string affirms its key only when it is one identifier-like value matching
    `[A-Za-z0-9][A-Za-z0-9_.:/@+-]*`: a technology, ref or name, never prose.
  - The string must also not be a non-evidence value, compared case-insensitively after
    normalization. The non-evidence values are:
    - the negations above;
    - L9's Unknown marker, `UNKNOWN_TOKEN = "Unknown"`;
    - this module's own status names (`SATISFIED`, `UNSATISFIED`, `UNRESOLVED`, from its constants);
    - the placeholders `tbd`, `todo`, `pending`, `unspecified`, `undetermined` and `n/a`.
  - Non-evidence scalar values are never tokens either.
  - The compiler defines no shared constant for L9's Unknown token. It writes the literal `"Unknown"`
    for unresolved coordinates (`src/l9_semantic_compiler/cli.py:557-559`, `:1016-1020`), and
    declared topologies carry it, for example `identity_ref: Unknown` in the State witness. The
    module therefore defines `UNKNOWN_TOKEN` once, with that citation.

  Neither change altered the witness tables: both SATISFIED results for State come from a declared scalar
  value, and the Cog result comes from a forbidden list.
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
