# B01 — Provider closure: what the compiler checks (independence) vs. what it does not (per-token compatibility)

This record traces a product's `providers` requirement from `product-topology.yaml` through
`src/l9_semantic_compiler/product/compiler.py` (`required_checks["provider_bindings_admissible"]`),
`src/l9_semantic_compiler/passes/implementation.py` (`classify_obligations`), and
`src/l9_semantic_compiler/passes/binding_selection.py`, and states exactly which property each
touchpoint verifies. It uses `tests/specimens/l9-state` as the known-bad witness: a product that
declares provider independence *and* binds a named provider adapter, and therefore passes every
provider check this compiler has while no per-token (per-capability-token) compatibility is ever
evaluated.

Every claim is cited as a repo-relative `path:line` at the campaign base revision
`197150f35707e507e84a314d06624b759dd17fdb` (this worktree's `HEAD`, equal to the contract
`base_sha`). This file changes no code; it is the only writable artifact of this task.

## 1. Source shape of the provider requirement

The `providers` section is defined in the pinned ProductTopology schema as four fields —
`allowed`, `prohibited`, `substitution_contract_refs`, and `provider_independence_required`
(boolean) — `authority/admitted/.github/product_topology.schema.yaml:227-233`. It is a
structural declaration: nothing in the schema expresses a capability or compatibility relation.

This repository's own product declares an empty allow-list and a true independence flag:

- `providers.allowed: []`, `providers.prohibited: [provider_as_compiler_semantic_owner,
  llm_as_canonical_compilation_engine, database_provider_in_compiler_core,
  target_provider_package_in_compiler_core,
  live_mutable_provider_documentation_as_compile_authority]`,
  `providers.provider_independence_required: true` — `product-topology.yaml:265-273`.

## 2. Touchpoint 1 — `product/compiler.py` (manifest gate)

The topology's `providers` block is read in three places, all under the ProductManifest gate.

1. `_allowed_provider_refs(providers)` collects the `provider` value of each `providers.allowed`
   entry into a set of refs — `src/l9_semantic_compiler/product/compiler.py:960-966`.
2. `_adapters_resolved(...)` requires that any adapter key named by `_ADAPTER_PROVIDER_KEYS`
   (`provider_ref`/`provider`) carry an explicit ref that is a member of that allow-set:
   `src/l9_semantic_compiler/product/compiler.py:1020-1025` (function at `:969-1029`, key alias
   table at `:956-957`). `_adapters_resolved` is invoked with
   `_allowed_provider_refs(t.get("providers", {}) or {})` — `product/compiler.py:2153-2159`.
3. `required_checks["provider_bindings_admissible"]` is exactly
   `t.get("providers", {}).get("provider_independence_required") is True` —
   `product/compiler.py:2294-2297`.

The gate folds this boolean into `failed_checks` and `resolved` —
`product/compiler.py:2406-2409` — and a failure is named in the manifest's unresolved list as
`resolved_manifest_gate:provider_bindings_admissible` — `product/compiler.py:2431-2439`. The
manifest then carries the topology's `providers` block verbatim to later stages —
`product/compiler.py:2482`.

What this touchpoint checks is therefore **two facts only**: (a) the topology asserts
`provider_independence_required: true` (a self-declared boolean), and (b) any adapter that names
a provider names one that appears in `providers.allowed` (set membership on a ref/string). It
does not inspect the provider's capabilities and does not compare any requirement against them.

## 3. Touchpoint 2 — `passes/implementation.py` (Stage 14)

Stage 14 reads the already-emitted ProductManifest, not the raw topology.

- `adapter_provider(adapter)` reads `provider_ref` or `provider` —
  `src/l9_semantic_compiler/passes/implementation.py:235-236`.
- `allowed_providers(manifest)` reads `manifest.providers.allowed` into a set of refs —
  `implementation.py:239-245`.
- `classify_obligations(...)` classifies each declared adapter; when an adapter names a provider
  that is not in `allowed`, it records `("incompatible", "adapter provider is not admitted")` —
  `implementation.py:602-624` (the admission check itself at `:610-612`). This is the same
  set-membership admission as §2.2, re-derived from the manifest.
- The binding the stage consumes is admitted only if `class == "target"` and
  `source_ir == "implementation_ir"` — `implementation.py:415` (function), `:469-476` (the
  class/source check). No `class: provider` binding is ever admitted.
- The IR validator's no-invention rule re-checks the same name membership: a bound adapter's
  `provider_ref` must equal the manifest's, and must be in `allowed_providers` or `None` —
  `implementation.py:1134-1148`.

So Stage 14's provider logic is, again, **name admission only** (`provider_ref ∈ providers.allowed`);
it never computes the provider's capability coverage.

## 4. Touchpoint 3 — `passes/binding_selection.py`

`binding_selection.py` selects the *target* binding (the `python` + `gate-sdk` lowering target),
not a provider binding.

- `applicable_bindings` filters the catalog by `applies_to.product_kind == product_kind`,
  `target.technology == "python"`, and `target.transport_technology == "gate-sdk"` —
  `src/l9_semantic_compiler/passes/binding_selection.py:26-44` (filter at `:38-42`).
- `select_target_binding` requires exactly one such candidate and otherwise raises
  `UnresolvedReference` / `AmbiguousSemantics` — `binding_selection.py:54-95`.

The two hardcoded selectors are `TARGET_TECHNOLOGY = "python"` and
`TARGET_TRANSPORT = "gate-sdk"` — `binding_selection.py:22-23`. The module reads nothing about
providers and evaluates no compatibility relation.

## 5. What is checked vs. what is not checked

### Checked — provider independence (a boolean) and provider name admission (set membership)

- `provider_bindings_admissible`: `providers.provider_independence_required is True` —
  `product/compiler.py:2294-2297`. The compiler trusts the product's own declaration; it does
  not derive independence from the product's adapter/provider structure.
- Adapter-provider admission: `adapter_provider(adapter) ∈ allowed_providers(manifest)`, at
  `product/compiler.py:1020-1025`, `implementation.py:610-612`, and `implementation.py:1143-1148`.
  This is a ref/string membership test, not a capability test.

### Not checked — per-token (per-capability-token) provider compatibility

The pinned authority *declares* a provider compatibility model that no pass consumes:

- The binding catalog defines a `provider` binding family ("Map an abstract semantic port or
  capability requirement onto a concrete implementation provider") and a compatibility contract
  `compatibility.provider: RequiredCapabilities ⊆ ProviderCapabilities`, plus
  `provider_does_not_become_semantic_owner: true` —
  `authority/admitted/.github/binding_catalog.yaml:12-13`, `:162`, `:166`.
- The technology catalog states `provider_binding_requires_capability_coverage: true` and
  `binding_rules.provider_compatibility.expression: RequiredCapabilities ⊆ ProviderCapabilities`,
  with `unknown_capability.result: incompatible_until_resolved` —
  `authority/admitted/.github/technology_capabilities.yaml:17`, `:161-166`, `:172-173`.

Yet no source file under `src/l9_semantic_compiler/` references `RequiredCapabilities`,
`ProviderCapabilities`, `provider_compatibility`, or `capability_coverage`; the only provider
logic present is the two name-membership helpers cited in §3. `binding_selection.py` admits only
`class: target` bindings (§4), and `implementation.py:469-476` admits only `class == "target"`.
The admitted binding catalog contains five `class: target` entries and **zero** `class: provider`
entries — `binding_catalog.yaml:21`, `:55`, `:69`, `:98`, `:120`. Consequently the subset
relation `RequiredCapabilities ⊆ ProviderCapabilities` is pinned bytes no pass interprets: the
compiler never gathers a product's required capability tokens, never gathers a provider's
declared capability tokens, and never compares the two.

## 6. `l9-state` as the known-bad witness

The State specimen is the concrete case that separates "independence" from "compatibility":

- It declares `providers.allowed: [{provider: MongoDB, role: private StateStorePort realization,
  semantic_authority: none}]`, `providers.prohibited: [provider_becomes_state_semantic_owner,
  provider_identifiers_in_public_contracts]`, and `provider_independence_required: true` —
  `tests/specimens/l9-state/product-topology.yaml:369-377`.
- It binds an adapter to that provider: `adapters.provider` lists `MongoStateStore` with
  `provider: MongoDB` (plus `MemoryStateStore` with no provider) —
  `tests/specimens/l9-state/product-topology.yaml:347-357`. The inbound Gate SDK adapter names no
  provider — `tests/specimens/l9-state/product-topology.yaml:341-346`.

Under the compiler's actual checks, this product **passes**: the independence flag is `true`
(§5, checked), and `MongoDB` is a member of `providers.allowed` (§5, checked). What the compiler
does *not* do is evaluate `RequiredCapabilities(StateStorePort) ⊆ ProviderCapabilities(mongodb)`.
That gap is exactly the "known-bad" property the specimen witnesses:

- The pinned catalog registers `mongodb` with capability tokens `transactions`,
  `conditional_updates`, `unique_indexes`, `document_storage`, `change_notifications`, and
  `semantic_ownership.implied: false` — `technology_capabilities.yaml:61-72` — but none of these
  tokens is matched against StateStorePort's requirements by any pass.
- The campaign's own sufficiency review records the consequence: "MongoDB multi-document
  transaction semantics are **not** determined by any admitted capability or binding. The only
  admitted fact is the undefined token `transactions`, and the provider binding family has zero
  entries." — `reports/r5/README.md:48`; and "`RequiredCapabilities(StateStorePort) ⊆
  ProviderCapabilities(mongodb)` cannot be evaluated" — `reports/r5/r5a/sufficiency_and_irreducibility.md:100`,
  with the same conclusion at `reports/r5/r5a/sufficiency_and_irreducibility.md:119`.

## 7. Unknowns and external owners

- Whether any per-token definition of the datastore capability tokens (what `transactions`,
  isolation, durability, commit-ambiguity signal, server-authoritative time mean) exists outside
  this repository is **Unknown — not provable from this repository.** The pinned catalogs name
  the tokens without definitions, and no provider binding entry supplies one. External owner:
  Quantum-L9/.github (canonical authority: `binding_catalog.yaml`, `technology_capabilities.yaml`),
  per `reports/r5/r5a/sufficiency_and_irreducibility.md:101`, `:103`.
- Whether MongoDB actually realizes `STATE-ATOMIC-001` / `STATE-AMBIGUITY-001` at runtime is
  **Unknown — not provable from this repository** (this repository holds the adapter source only
  as a digest-bound specimen, not an executed conformance result). External owner: the l9-state
  product owner / runtime conformance authority
  (`tests/specimens/l9-state/product-topology.yaml:482` names `source_revision: d246afe0…` in
  `Quantum-L9/l9-wip`).
- Whether the pinned authority bytes resolve byte-identically in the external Quantum-L9/.github
  object store is **Unknown — not vendored here.** External owner: Quantum-L9/.github (same
  external store question recorded in
  `docs/evidence/realization-gap-2026-12/A02-authority-delta.md:228-232`).

Every other claim above is provable from this repository at `197150f35707e507e84a314d06624b759dd17fdb`
via the cited `path:line` references.
