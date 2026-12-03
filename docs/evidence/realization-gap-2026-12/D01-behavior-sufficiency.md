# D01 — State-owned behavior concerns C1–C18: operation law, compiler binding, and lowering sufficiency

This record maps each of the eighteen State-owned behavior concerns C1–C18 (listed in
`reports/r5/r5a/candidates/STATE-owned-behavior-handoff.md:7-26`) to five facts: the operation law
that currently governs it, the compiler implementation binding that would realize it, the expected
observable, a counterexample that would falsify a lowering, and a sufficiency verdict.

Every claim is cited as a repo-relative `path:line` at the campaign base revision
`49e547ebb3eac328d1a208f69a0d0c798e0fa781` (this worktree's `HEAD`, equal to the contract
`base_sha`). Anything not provable from this repository is marked **Unknown** and its external
owner is named. This file changes no code; it is the only writable artifact of this task.

## Method note — what this repository can and cannot prove about State

State's authoritative surfaces are carried into this repository only as a digest-bound specimen at
`tests/specimens/l9-state/`, whose provenance is pinned to `Quantum-L9/l9-wip@ce0c4973`
(`tests/specimens/l9-state/SPECIMEN.yaml:12-16`) and whose bytes are explicitly
"evidence not semantic authority" (`tests/specimens/l9-state/SPECIMEN.yaml:8`). The carried subset
is root contracts, the invariant catalog, the reason-code catalog and the public JSON Schemas; the
implementation, docs and fixtures are **not** carried
(`tests/specimens/l9-state/SPECIMEN.yaml:22-24`). Therefore:

- Where a governing law lives in a carried authoritative surface, this record cites that surface's
  repo-relative `path:line` and names its semantic owner (`l9-state`); the specimen is evidence of
  that law, not an independent restatement of it.
- Where a governing detail lives only in State source code (`svc`, `mem`, `mdb`, `cursor.py`,
  `digests.py`, `execution.py`, `lifecycle.py`) or non-authoritative docs, it is **Unknown** from
  this repository and the owner is `l9-state` (source `Quantum-L9/l9-wip@ce0c4973`).

## Shared binding surface (cited compactly in the table)

The compiler's Stage 14/15 machinery fixes, once for every row, what "realize" can mean here:

- No behavior-contract kind is admitted at any revision this compiler pins, so
  `ImplementationAuthority.behavior_contracts` is empty and a reference outside it never supports
  `generable` — `src/l9_semantic_compiler/passes/implementation.py:56-58`. The canonical
  classification is `generable` only via an admitted behavior contract, else `bound` through a
  bound inbound port, else `unresolved` — `implementation.py:629-648`.
- The Python target's behavior-kind table is empty by authority, not omission —
  `src/l9_semantic_compiler/passes/python_node.py:317-323` — and a generable action is refused,
  never re-routed to a bound implementation — `python_node.py:341-390`.
- `l9.binding/python-gate-node@1` maps registration, request-contract validation, the
  consequential→idempotency requirement, forbidden-action absence, and the composition root; its
  rule `behavior_code_is_emitted_only_where_an_admitted_behavior_contract_determines_it` —
  `authority/admitted/.github/binding_catalog.yaml:130-146` — and it emits no auth/routing logic —
  `binding_catalog.yaml:149`.
- The ImplementationIR dispositions and rules — `authority/admitted/.github/implementation_ir.schema.yaml:23-29`,
  `:117-130`, `:304-312` (in particular `implementation_ir_adds_no_product_meaning_and_is_never_semantic_authority`, `:312`).
- Provider compatibility (`RequiredCapabilities ⊆ ProviderCapabilities`) is declared but no pass
  consumes it — `authority/admitted/.github/binding_catalog.yaml:162-167`,
  `authority/admitted/.github/technology_capabilities.yaml:161-179`; the `mongodb` registration
  carries only bare tokens with no isolation/durability semantics and
  `semantic_ownership.implied: false` — `technology_capabilities.yaml:61-72` (see
  `docs/evidence/realization-gap-2026-12/B01-provider-closure.md:119-127`).

Consequence: for every C-item, the compiler has **no** behavior lowering (the binding column is
`none`); the only realizable disposition is `bound` via the product's `implementation_ref`
(`tests/specimens/l9-state/product-topology.yaml:320` names
`src/l9_state/service.py::StateService`). The verdict "needs authority" therefore means: the
concern can only enter compilation once the named owner authors an authoritative surface (State
contract, or a global behavior-contract kind for `generable`).

## C1–C18 table

Legend: `topo` = `tests/specimens/l9-state/product-topology.yaml`; `INV` = `tests/specimens/l9-state/invariants.yaml`;
`ERR` = `tests/specimens/l9-state/contracts/ERRORS_AND_REASON_CODES.yaml`; `wf` = `tests/specimens/l9-state/workflow-spec.yaml`.

| id | Current operation law (repo path:line, or Unknown + owner) | Compiler implementation binding | Expected observable | Falsifying counterexample | Sufficiency verdict |
|---|---|---|---|---|---|
| C1 | **Unknown** — owner `l9-state` (`Quantum-L9/l9-wip@ce0c4973`). Ordered guard sequences live only in `mem`/`mdb` code, not carried (`SPECIMEN.yaml:22-24`); `ERR:40-112` lists terminal reasons but no per-action guard order. | `none` — no behavior-contract kind encodes ordered guards (`implementation.py:56-58`, `python_node.py:317-323`); action is only `bound` (`implementation.py:641-648`). | A table-driven test asserts the first failing guard's reason code for each of the 13 actions plus internal erase. | A request failing two guards at once (e.g. revision mismatch + stale fence on `transition`) returning the second guard's code instead of the first. | needs authority |
| C2 | Partial: `INV:18` (STATE-ATOMIC-001), `INV:25` (STATE-JOURNAL-001 "journal is the sole authoritative mutation-event/outbox source"), `topo:153-154` (every mutation commits projection+revision+event+receipt atomically). The four-unit partition and the JournalEvent↔OutboxIntent identity are **Unknown** — owner `l9-state`. | `none` for the unit partition. The atomic *commit* capability is provider-bound (D2): `technology_capabilities.yaml:61-72` (bare `transactions` token), `binding_catalog.yaml:162-167` (subset rule, no provider entry consumes it). | Each unit commits all of its records or none under a fault injected between writes; journal event realizes OutboxIntent. | A fault between the revision insert and the receipt insert leaving the revision visible with no receipt. | needs authority (provider commit fact stays provider-bound, D2) |
| C3 | Partial: `topo:381` (RFC 8785 JCS + SHA-256 digests). The per-action projection and null-omission policy are **Unknown** — owner `l9-state` (`digests.py`/`svc`, not carried). | `none` — no compiler representation of the request-digest projection; the IR binds only behavior-contract digests (`implementation_ir.schema.yaml:274-286`). | `fixtures/DIGEST_VECTORS.json` covers every action; `operation_id` excluded, null fields omitted per the declared per-action policy. | A `transition` with an explicit null optional field yielding a digest that differs from its vector (or collides with a non-null value). | needs authority |
| C4 | Partial: `INV:26` (STATE-CURSOR-001 "cursors are State-issued and provider-independent"). Purposes, claims, HMAC-SHA256, secret length, 512-char bound, rotation, and canonicalization are **Unknown** — owner `l9-state` (`cursor.py`, not carried). | `none` — no global cursor construct and no admitted behavior-contract kind. | Vectors per cursor purpose; opaque token ≤512 chars, fail-closed, HMAC-SHA256 with secret ≥32 bytes. | A cursor canonical form that differs between `json.dumps(sort_keys)` and JCS for the same claims (e.g. a float or `\u` escape) verifying on one codec and failing on the other. | needs authority |
| C5 | Partial: `ERR:25` defines `CURSOR_RESYNC_REQUIRED` (`retry_class: cold_resync`); the code-side `coverage=resync_required` page is **Unknown** — owner `l9-state` (`svc` L891-905, not carried). The choice between the two is an owner decision. | `none`. | Exactly one representation survives: either the problem code or the page-coverage page, pinned by a test; the brand-new-consumer rule (`retained_from-1`) is stated. | A stale consumer after retention receiving both a `CURSOR_RESYNC_REQUIRED` problem and a `coverage=resync_required` page (or neither). | needs authority |
| C6 | **Unknown** — owner `l9-state` (`svc` L1060-1099 + `docs/CURSOR_RUNTIME.md`, not carried). | `none`. | One test per predicate: `complete`, `bounded`, `history_unavailable`. | `history` with `after_revision < oldest_available-1` returning `bounded` instead of `history_unavailable`. | needs authority |
| C7 | **Unknown** — owner `l9-state` (`svc` L402-420, not carried). `INV:45` (STATE-LIFECYCLE-001) does not state read suppression. | `none`. | Get on a current tombstoned object ⇒ `OBJECT_NOT_FOUND`; on a current erased object ⇒ `payload_status=erased`; named revisions unrestricted. | A current read of a tombstoned object returning its payload, or a named-revision read being suppressed. | needs authority |
| C8 | Partial: `INV:27` (STATE-CLAIM-001), `INV:20` (STATE-FENCE-001). Tombstoned-claimable, fence=highest+1, TTL 1–3600 s, time authority, and expired-release outcome are **Unknown** — owner `l9-state` (`mem::claim`/`mdb::claim`, not carried). | `none`. | Claim on a tombstoned object succeeds; fence is monotonic highest+1; TTL outside [1,3600] refused; expired release ⇒ `CLAIM_EXPIRED`. | Two claims succeeding with the same fence value, or a claim on an erased object succeeding. | needs authority |
| C9 | Partial, provable here: `ERR:40-112` (`terminal_receipt_recovery`). The gaps are visible in the same file: `INVALID_REQUEST` appears only as a problem code (`ERR:19`), not in the terminal list; `OBJECT_ALREADY_EXISTS` guidance is `inspect_existing_object` (`ERR:57-60`), not "restore on active"; `ACK_REGRESSION` is problem-only (`ERR:26`). Completing the catalogue is **Unknown** — owner `l9-state`. | `none` — the reason-code catalogue is product content; no compiler map consumes it. | Catalogue ⇔ emitted-reason-set equality. | `state.create` with a catalog refusal recording a durable `refused` receipt whose reason `INVALID_REQUEST` is absent from `terminal_receipt_recovery`. | needs authority |
| C10 | **Unknown** — owner `l9-state`. No authoritative rule states whether a negative terminal receipt may carry a claim-lineage guard write; the adapter divergence lives in `mdb::_run_mutation`/`mem` (not carried). | `none`. The Mongo-side commit-within-transaction behavior is provider-bound (D2; `technology_capabilities.yaml:61-72`). | The same scenario on both adapters yields identical persisted state. | A logical refusal on `transition` advancing `guard_version` in Mongo but not in memory for the same inputs. | needs authority (underlying Mongo txn behavior provider-bound) |
| C11 | Partial: `INV:36` (STATE-BUDGET-001), `INV:37` (STATE-BUDGET-002). The reserve partition (500/100/50/25 ms) and `retryWrites` policy are **Unknown** — owner `l9-state` (`execution.py`/`mdb`, not carried). Gate timeout ownership is external (`wf:29-35`). | `none`. | Budget exhaustion gives a typed `DEADLINE_EXCEEDED` with no extra retry beyond the declared reserves. | A driver-level `retryWrites` completing a commit after the ExecutionBudget expired and still producing a durable receipt. | needs authority |
| C12 | **Unknown** — owner `l9-state`. The policy coordinate `l9.state.authorization/tenant-base@1` is minted in `gate.py` (not carried) and appears in no ledger; auth-before-replay and inspect visibility are code-only. | `none` — the binding emits no auth/routing logic (`binding_catalog.yaml:149`). | Unauthorized replay is refused; cross-principal inspect follows the declared visibility rule. | An exact-retry replay succeeding for a now-unauthorized principal (auth not before replay). | needs authority |
| C13 | **Unknown** — owner `l9-state`. Timestamp sources (`issued_at`/`committed_at` service clock, claim `$$NOW` storage) live only in code (not carried). | `none`. | Timestamps sourced exactly as declared per timestamp kind. | A `committed_at` bearing storage server time instead of the declared service clock (or vice versa) for the same mutation. | needs authority |
| C14 | **Unknown** — owner `l9-state` (`lifecycle.py` L43-69, not carried). `INV:45` (STATE-LIFECYCLE-001) is silent on `reason_code` persistence. | `none`. | Round-trip test pins either "persist it" or "digest-only". | A tombstone whose `reason_code` is requested but absent from event/receipt after round-trip while the digest still differs between two different reason codes. | needs authority |
| C15 | Partial, provable here: the names and their exact partition are pinned — `topo:282-295` (13 actions with `effect_class`), `topo:412-415` (`effect_classes: [state_mutation, read_observation]`), `topo:416-424` (8 consequential operations), `wf:158-182` (mutation vs read branches; reads `binds_operation_identity: false`), `INV:29` (STATE-READ-001: reads write no receipt). The authoritative *definition* in the global effect-class model is **Unknown** — owner `l9-state` (State content) and `Quantum-L9/.github` (`effect_class_model`). | The compiler already consumes the names deterministically: it validates each action's `effect_class` against `effects.effect_classes` (`implementation.py:513-523`), copies it into the IR (`:735`), and derives `consequential` from `effects.consequential_operations` (`:205-207`, `:736`) — but it never defines the classes. | `state_mutation` ⇔ the 8 consequential, idempotency-required, receipt-emitting actions; `read_observation` ⇔ the 5 read actions with no receipt. | An action declared `read_observation` yet listed in `effects.consequential_operations` (so the compiler emits a consequential read). | needs authority (named as the deterministic pilot, § below) |
| C16 | Partial: the port's provider-neutral boundary is prose-only — `contracts/schemas/StateStorePort.schema.json:710-718` (no capability tokens; the schema itself "does not independently validate ... runtime behavior", `:5`); port ref at `topo:322-327`. The `required_capabilities` token list is **Unknown** — owner `l9-state` (the port-catalog entry template is global, owner `Quantum-L9/.github`). | Declared but unconsumed compatibility model: `binding_catalog.yaml:162` (`RequiredCapabilities ⊆ ProviderCapabilities`), `technology_capabilities.yaml:161-179`; no pass evaluates it (per `B01-provider-closure.md:119-127`). | `RequiredCapabilities(StateStorePort) ⊆ ProviderCapabilities(mongodb)` evaluable against provider-neutral tokens (atomic multi-record commit, snapshot reads, majority-durable commit, conditional update, unique constraint, commit-outcome-unknown signal, server-time predicates). | A provider lacking `conditional_updates` yet admitted as satisfying StateStorePort. | needs authority (provider fact side stays provider-bound, D2) |
| C17 | Fully observable here: `INV:4-7` (INV pins `.github@08912f39…`), `topo:484` (topo `semantic_authority` pins `.github@976eedb5…`), `INV:13-16` (legacy aliases L9-008/009/010), `wf:10` (`calculus_ref: l9.workflow-calculus/global@1`, dangling). The re-pin target is **Unknown** — owner `l9-state` (the `l9.workflow-calculus/global@1` coordinate is owner `Quantum-L9/.github`). | `none` — authority-pin hygiene is product metadata; the compiler never re-pins authority. | Lock verification at one revision; no legacy aliases; no dangling `calculus_ref`. | A State revision whose INV and topo pins name two different global revisions yet pass "single-revision" verification. | needs authority |
| C18 | Partial: `INV:47` (STATE-ERASE-001: scrub retained payload bytes while preserving identity, revision continuity, fence lineage, journal metadata and replay safety), `INV:48` (STATE-RETENTION-002). The retention-decision contract is externally owned — `topo:509-519` (`RETENTION_EXECUTION_POLICY_INTERFACE`, owner `external_retention_or_policy_authority`). Whether a `state_digest` over scrubbed payload counts as retained bytes is **Unknown** — owner `l9-state` + external retention authority. | `none`. | An erase test asserting the chosen rule for digest-vs-bytes. | A hard-erased object whose prior revision still carries a `state_digest` computed over the scrubbed payload while the chosen rule says digests count as retained bytes (or its inverse). | needs authority |

## D1 treatment — historical statement only

The D1 candidate (`reports/r5/r5a/candidates/D1-behavior-contract-kind.candidate.md`) records that no
behavior-contract coordinate kind was admitted at the time it was written. This record treats that
as a **historical statement**, not as a proof of current exhaustive absence.

What this repository **does** prove: at the authority revision this compiler pins, no
behavior-contract kind is admitted and none is consumable — `implementation.py:56-58`,
`python_node.py:317-323`, and the binding rule at `binding_catalog.yaml:146`.

What this repository does **not** prove: whether a behavior-contract kind has since been admitted
anywhere current outside the pinned revision. That is **Unknown** — owner `Quantum-L9/.github`
(canonical owner of the kind, its `l9.schema/behavior-contract@1` content schema, and the ADR-027
admission mechanism, per `D1-behavior-contract-kind.candidate.md:11-17`).

## Deterministic pilot concern

At most one concern qualifies, and it is **C15** (definitions of the effect classes
`state_mutation` / `read_observation`). Reason: its meaning, *as this compiler consumes it*, is
fully determined by repository facts with no further product input:

- the two class names and their exact partition of the 13 actions are pinned —
  `topo:282-295`, `topo:412-424`;
- the operational consequence of the partition is pinned — the 8 consequential mutations require
  gate idempotency (`binding_catalog.yaml:133`, `wf:159-171`) and the 5 reads bind no operation
  identity and write no receipt (`wf:179-180`, `INV:29`);
- the compiler already consumes these facts deterministically — it validates effect-class
  membership (`implementation.py:513-523`) and emits `effect_class` plus the derived `consequential`
  flag (`implementation.py:735-736`).

A behavior-contract kind therefore needs no new State input merely to know which actions are
mutations and which are reads. The row verdict stays **needs authority** because the *authoritative*
definition of the two classes still must be authored by `l9-state` (owner-scoped classes are
permitted but not yet defined), and the global effect-class model is owned by `Quantum-L9/.github`.

## Unknowns and external owners (summary)

- State operation code and non-authoritative docs (`svc`, `mem`, `mdb`, `cursor.py`, `digests.py`,
  `execution.py`, `lifecycle.py`, `docs/*`) are not carried in this repository
  (`SPECIMEN.yaml:22-24`); every detail that lives only there is **Unknown — owner `l9-state`**
  (source `Quantum-L9/l9-wip@ce0c4973`, `SPECIMEN.yaml:12-16`).
- Whether a behavior-contract kind has been admitted anywhere current is **Unknown — owner
  `Quantum-L9/.github`** (§ D1 above).
- The provider transaction facts behind C2/C10/C16 (multi-document ACID, snapshot isolation,
  commit-ambiguity signaling, server time) are **Unknown — owner `Quantum-L9/.github`** for the
  token semantics and the provider itself for the runtime facts; the compiler's pinned catalogs
  register the tokens without definitions (`technology_capabilities.yaml:61-72`).
- The retention-decision contract behind C18 is **Unknown — owner `external_retention_or_policy_authority`**
  (`topo:509-519`).

Every other claim above is provable from this repository at
`49e547ebb3eac328d1a208f69a0d0c798e0fa781` via the cited `path:line` references.

## Publication note — revision binding (added at publication)

The worker cited `49e547e`, the campaign integration commit. That commit was not merged; this
document was published on `main` after PR #70 (A04). Neither A04 (`engine/registry.py`,
`engine/candidate_authority.py`) nor C05 (`passes/realization_closure.py`, `product/compiler.py`)
changes any line this record cites. Every `authority/admitted/.github/**` citation describes the
authority bytes this compiler pins (`.github` `dcd9d009`, v3.36.0,
`src/l9_semantic_compiler/product/compiler.py:129`), not current `.github` main. The same holds for
the A02 delta D2 and the B01 citations. Per-token provider-compatibility semantics are admitted on
current `.github` main (v3.44.0), but this compiler does not consume them until its pin moves. Read
"no pass consumes it" and "tokens without definitions" (C2, C10 and C16 above) as statements about
the pinned revision.
