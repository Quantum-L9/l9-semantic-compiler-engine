# Reverse realization: what a mature node shows about this compiler

Record of the audit of 2027-01-01. The compiler is the product that is improved. l9-state and Advertising-Bot are witnesses: nothing in
either repository was changed, and every experiment ran in a scratch copy.

## Coordinates

| What | Revision |
| --- | --- |
| l9-state | `d8b5c31d260876be270ced6d538fa31055c16d47`, which pins compiler 0.24.0 (`289500ee`) and Foundation `218057b0` |
| Advertising-Bot | `Quantum-L9/l9-wip@14b5e3e1958474a610c04f672971bb42361e5cb1`, branch `nodes` |
| Compiler at the start | `73c552fd2c96aed9871d5fb12c52847a28752d1c` (after 0.27.0) |
| Foundation | `d00784301547a2e3fd97ff2fbb36b22093d7deff` (v3.67.1) |
| l9-conformance | `d3d06f32e986619b676430e5dc1924a47dffb8d1` (0.5.0) |

## Baseline

| Experiment | Result |
| --- | --- |
| l9-state with its own pins | The closure reproduces the committed `node-image/` byte for byte (artifact manifest `sha256:69b7378e…`) |
| l9-state with 0.27.0 and its own lock | Refused, as meant: the lock is of another Foundation |
| l9-state with 0.27.0, its lock moved to v3.67.1 | Builds. Besides revisions and digests the node has one new file, `py.typed`. So nothing of its behavior was waiting for a newer compiler: its 13 actions are bound because it declares no behavior contract |
| Advertising-Bot with 0.27.0 | Builds. 124 of 124 cases, 56 of 56 witnesses, 46 of 46 broken requirements noticed, 135,708 calls answered alike on PostgreSQL 16 |

## The eight findings of the audit

Each was reproduced in the source and by a build before anything was changed.

| | Confirmed as | Disposition |
| --- | --- | --- |
| G1 adapter verification | Fact. And worse: a document for an adapter of a node was never accepted, because only `adapters.outbound` was read | Repaired, #304 ([ADR-0036](../../adr/0036-declared-port-realizations.md)) |
| G2 stage handoff | Fact | Repaired, #304 ([ADR-0043](../../adr/0043-a-stage-given-to-the-next-command.md)). l9-state found one more: recording refused its dates without quotes |
| G4 identity and collision | A lowering gap, not a gap of the grammar: the specimen `slot.revise` states it with admitted forms | Repaired, #305 ([ADR-0048](../../adr/0048-what-a-store-can-promise-about-one-identity.md)) |
| G5 durable refusals | The same | Repaired, #305 (ADR-0048) |
| G6 budget and ambiguity | A lowering gap for one call. What is left of a budget between two calls cannot be said | Repaired for one call, #305 (ADR-0048); the rest is a question for the Foundation |
| G7 delegated context | A gap of the admitted context: its fields are a closed list | Open, the Foundation's |
| G8 typed refusal at the entrance | Fact. The behavior contract names the answer, and the handler did not give it | Repaired, #306 ([ADR-0039](../../adr/0039-generated-request-contracts.md), amendment). That an operation id equals its transport key needs nothing new: a guard compares the two |
| G3 provider | Fact. `l9.binding/provider/mongodb@1` is admitted, and no lowering used it | Repaired for a declared store, #307 ([ADR-0049](../../adr/0049-a-declared-store-in-mongodb.md)). The adapter of l9-state does more than such a store, and stays bound source |

## Transfer to Advertising-Bot

Its source is unchanged in every run: `compile.sh` of the product, with the compiler before and after.

| Run | Store of 0.27.0 | Store of ADR-0048 |
| --- | --- | --- |
| Its 124 cases and 56 witnesses on ports in memory | all pass | all pass |
| The witnesses with the ledger and the sign-in on PostgreSQL 16 beside the ports in memory | 135,708 calls answered alike | the same number, alike |
| The same, and the connection dies after every third COMMIT took effect | **53 of 56 witnesses fail**: the ledger has no answer where the port in memory has one | **none fails**, 135,708 calls answered alike |
| Digest of the database schema of the ledger | `DIGEST` of `ledger_store.py` | the same, so a ledger that holds data still starts |

After #304 to #309 the first two rows were run once more with `922afdd4`: 124 cases, 56 witnesses and 135,708 calls, all as before.

**The audit of 2027-01-02 found three defects in two of these repairs**, each of which could answer or do something wrong. They were on `main` from the merge on and are
repaired (ADR-0048, point 9; ADR-0049, points 3, 8 and 9). **One half of F305-1 is also in v0.27.0**, published on 2027-01-01, and in no release before it. The rest is in
no release:

- F305-1: a store that held data started with another identity space, and a repeat was committed a second time. In v0.27.0 the same happens when `identity_within`
  is changed. [CONSUMER-CHANGES.md](CONSUMER-CHANGES.md) says what a user of that release does.
- F307-1: a MongoDB primary without its majority answered a repeat, or refused one, by what was gone after the failover.
- F307-2: the clock of a MongoDB store was off by the time zone of the process.

Two more were found beside them: without a declared limit a commit waited for the majority without end, and a needed value that was missing was kept as a null. None
of the five concerned Advertising-Bot: its store is on PostgreSQL, declares no space, and keeps its digest.

Its generated sign-in was also asked by the probe of l9-conformance (l9-conformance#64), with an issuer and a PostgreSQL of the run: **`qualified`**. A
copy that compares no audience is `failed`. The product has no `uv.lock`, so one was made for the run, in scratch.

What moved from a person to the compiler: after a lost answer the service said `unknown`, and somebody had to call its reconciling
operation. Now the answer is the true one. The primitive came from l9-state (G6), and nothing in it names a product. Three other primitives
of ADR-0048 are there for the product to declare. They are not used in its source, so they are not counted as a transfer.

A ninth gap was found by compiling l9-state: `port-realize` looked for behavior contracts only in a source group called `domain`, and l9-state
calls it `state_domain`. Repaired, #308 (ADR-0036, amendment of 2027-01-02).

## l9-state with generated behavior

In a scratch copy of `d8b5c31d`, four actions were stated as behavior contracts: `state.get`, `state.create`, `state.transition` and
`state.operation.inspect`. The other nine stayed bound. [`state-witness/`](state-witness/) holds the contracts, the adapter that puts the store,
the catalog and the scope policy of l9-state behind their ports, and the two scripts that judged the node. The contracts are candidates of this
campaign. Only the owner of l9-state can make them its own, and nothing of it changed.

| Run | Result |
| --- | --- |
| The 78 cases of l9-state, all actions bound, as it is today | 78 pass |
| The same cases on the mixed node, in memory | **78 pass**, with 180 calls of generated behavior |
| The same on a replica set of MongoDB 9.0.9, with the store of l9-state | **78 pass** |
| 3,830 further calls, answered by its own service and by the generated behavior | alike, but for 417: points 1 to 3 below, and `1.0` |
| `state.get` and `state.create` on a generated MongoDB store ([declaration](state-witness/declared-store.yaml)) against its own adapter: 1,829 calls | alike, but for 159 of the same kinds |
| Twelve callers at once, three times: one operation id, and one object | one receipt; one commit and eleven conflicts, from both stores |
| Fourteen contracts with one rule broken, two actions or four | One is refused at compile time. Twelve fail cases. One fails none of the 78 and is noticed by the further calls |

Identifiers, instants and the authorization reference are each side's own, and were not compared. The cases also found a mistake in a contract written here:
a claim of another holder is a refusal, not a conflict.

What the contracts of l9-state need and cannot say: who acted for whom and which packet was the cause (R21), and what is left of a budget after the first
call (R42). In the witness every call gets the whole budget, and the authorization does not see the delegation. A commit that ran out of time has
the same outcome as one that was interrupted, where l9-state names two codes with one retry class.

### For the owner of l9-state

Nothing was written there. Each was reproduced on `d8b5c31d`.

1. **Its models accept what its published schemas refuse.** `StateReadRequest.revision` and `StateTransitionRequest.expected_revision` accept `"1"` and
   `true` as 1. The JSON Schema of both says `integer`. The generated handler refuses them, as the schema does. Either is a decision of its owner.
   For this compiler the schema is the contract, and the coercion was not copied.
2. **An integer above 2^53 - 1 in a payload ends in an exception.** The digest (`src/l9_state/digests.py`, `rfc8785`) raises `IntegerDomainError` out of `state.create`,
   and no `StateProblem` is returned. The contract has to name an answer (`undigestible`), so the generated behavior says `INVALID_REQUEST`.
3. **A `revision` of 2^64 or more** is `OBJECT_NOT_FOUND` in memory and an `OverflowError` on MongoDB. Generated: `INVALID_REQUEST`.
4. **No case repeats a refused `state.create`.** A receipt that is kept with another reason than the one that was returned passes all 78.
5. **The port `ScopeAuthorization`** names no adapter in the topology, and is the one unresolved entry of its implementation record.

`1.0` stands beside the first point. The published schema accepts it, and so does the structure of a request contract. The sort `int` of a behavior contract does not,
so a request can satisfy its contract and still be answered as invalid. This is admitted as it is, and l9-state has no case for it.

## Every obligation of l9-state

Each has one disposition, for l9-state at `d8b5c31d` and this compiler. "Declaration missing" means that the compiler realizes it once it is
stated, and the witness above is the proof.

| Obligation | Disposition | Why, and what comes next |
| --- | --- | --- |
| Composition, entry point, runtime configuration, packaging, documents, Dockerfile | Generated | Byte for byte what is committed, with its own pins |
| STATE-GATE-001 | Generated | The composition registers exactly the declared actions with the Gate SDK |
| The conformance suite | Generated | From its 78 cases. The cases stay its own |
| `state.get`, `state.create`, `state.transition`, `state.operation.inspect` | Declaration missing | Generated in the witness |
| Their request contracts; STATE-SCHEMA-001, STATE-READ-001, STATE-PROBLEM-001, STATE-RETRY-001, STATE-OUTCOME-002 | Declaration missing | Each is a guard, an outcome or a shape of those contracts |
| `state.tombstone`, `state.restore`, `state.claim`, `state.renew`, `state.release`, `state.ack` | Bound source of the product | Not tried as contracts. Their store takes the request and makes the receipt itself, and a contract states every write before the commit. They need a port as `state.transition` has it, which takes the receipt |
| `state.list`, `state.events`, `state.history`; STATE-CURSOR-001 | Bound source of the product | A contract has no iteration. A page and its signed cursor can only be what a port returns |
| The store; STATE-ATOMIC-001, STATE-IDEMP-001, STATE-TENANT-001, STATE-OUTCOME-001, STATE-OUTCOME-003, STATE-AMBIGUITY-001, STATE-RECOVERY-001 | Bound source of the product | A generated store keeps these for `state.get` and `state.create`. Its collections are others than those of l9-state, so replacing the store means moving data |
| STATE-REV-001, STATE-LIFECYCLE-001, STATE-RESTORE-001, STATE-FENCE-001, STATE-CLAIM-001, STATE-JOURNAL-001, STATE-EVENT-001, STATE-RETENTION-001, STATE-RETENTION-002 | Declaration missing | A declared store keeps each on PostgreSQL, and on MongoDB ([STATE-STORE-INVARIANTS](lanes/STATE-STORE-INVARIANTS.md)). Here they live in its store, and replacing that means moving data |
| STATE-ERASE-001 | Unsupported lowering | The own store of l9-state keeps it today. A declared store keeps it when one row holds every payload. With a row for each revision, as here, no commit can clear them all (the same lane, GAP-1) |
| The catalog of payload schemas, the scope policy, the cursor codec, the startup, the client | Bound source of the product | |
| STATE-BUDGET-001 | Bound source of the product | The Gate runtime ends the request. Its reserves are its own |
| STATE-BUDGET-002 | Blocked, the Foundation | R42 |
| Who acted for whom, and the packet as the cause | Blocked, the Foundation | R21 (G7) |
| `ScopeAuthorization` without an adapter | Declaration missing | Its owner, point 5 above |
| A change of the database schema under stored data | Unsupported lowering | [MANUAL-IMPLEMENTATION.md](MANUAL-IMPLEMENTATION.md). Nothing in this snapshot asks for it |
| STATE-DOMAIN-001, STATE-PROVIDER-001, STATE-BIRTH-001, STATE-EVENT-OPT-001, STATE-RETRY-002 | Excluded, the product's own | They say what l9-state does not do, or advise a caller |

Of its 31 invariants: 1 is generated, 14 wait for a declaration, 9 are kept by bound source, 1 has no lowering, 1 is blocked, and 5 are excluded.
