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

Its source is unchanged in every run: `compile.sh` of the product, with the compiler before and after. One command repeats the table
([AB-TRANSFER-PROOF](lanes/AB-TRANSFER-PROOF.md)). It measured the same numbers on 2027-01-02 with `v0.27.0` and `afc96b19`.

| Run | Store of 0.27.0 | Store of ADR-0048 |
| --- | --- | --- |
| Its 124 cases and 56 witnesses on ports in memory | all pass | all pass |
| The witnesses with the ledger and the sign-in on PostgreSQL 16 beside the ports in memory | 135,708 calls answered alike | the same number, alike |
| The same, and the connection dies after every third COMMIT took effect | **53 of 56 witnesses fail**: the ledger has no answer where the port in memory has one | **none fails**, 135,708 calls answered alike |
| The server is killed and started again after every tenth COMMIT, 3 witnesses | **3 of 3 fail** | **none fails** |
| A database that the store of 0.27.0 filled: 35 commits sent again | each answered as a repeat | the same answers, and no row changes |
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

What moved from a person to the compiler: after a lost answer the service said `unknown`, and somebody had to ask the same again. That is one
obligation at 17 commits of its service. Now the answer is the true one, as long as the server can be asked within the time of the call. The
primitive came from l9-state (G6), and nothing in it names a product. Three other primitives of ADR-0048 are there for the product to declare.
They are not used in its source, so they are not counted as a transfer. #304, #306, #307 and #308 change nothing for it: it is no node, its
provider is PostgreSQL, and its contracts stand in the group that was always read.

#314 does concern it. Its ledger declares `identity_within` for two commits. With 0.27.0 a later change of that opens the stored data, and an
identity that was used is no longer known. The store of today refuses to start. In the run nothing took effect twice, because the commit also
compares a revision. A database that 0.27.0 created makes the store of today log a warning until its owner adds the lines the warning names.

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

### The other nine actions

The nine actions that stayed bound above were then stated the same way, so **all 13 actions of the witness node are generated**, and nothing calls
`StateService` or its Gate module any more. The compiler is `6ea0fa53`, unchanged. [`scratch.py`](state-witness/scratch.py) makes the copy that was compiled, from a checkout of
l9-state and the contracts of that folder. It says what it changes: above all it writes `authoritative` into the candidates, because the compiler generates from nothing
else, and only the owner of l9-state can say that in earnest. It also holds every broken rule below by name.

| Run | Result |
| --- | --- |
| The 78 cases, in memory and on a replica set of MongoDB 9.0.9 | **78 pass** on both, and every action is called |
| 10,321 further calls in memory ([`alike_nine.py`](state-witness/alike_nine.py)), the clock of the service five hours ahead of the store's, so a time also shows where it came from; the same with three other seeds | alike, but for 59: points 1 and 2 above, and `1.0`. The receipts of [point 7](#for-the-owner-of-l9-state) are moved by these five hours before they are compared |
| 1,073 further calls on MongoDB, with the store of l9-state under both and the same two clocks, compared to the hour; the same with three other seeds | alike, but for 13 of the same kinds. Nothing is moved. A run can report hundreds, as one of the 44 of the audit did: see below |
| Twelve callers at once, three times, on MongoDB: one claim operation, and then twelve claims around one release | one receipt; never two claims, and never a fence used twice, from both |
| The first four actions once more, on this node | 3,830 calls, alike but for the same 417 |
| Twenty-six contracts of the nine with one rule broken ([`scratch.py`](state-witness/scratch.py), `BROKEN`) | Two are refused at compile time. Eighteen fail cases. Six fail none of the 78 and are noticed by the further calls: `tombstone_digest`, `list_resume`, `ack_ahead`, `cursor_object`, and two with the other clock |

What was written by hand for it:

- Three commits of the store that take their receipt ([`receipt_commits.py`](state-witness/receipt_commits.py)): for restore, for claim, and one for renew and release.
- Ports over what l9-state has ([`behavior_ports.py`](state-witness/behavior_ports.py)). They translate. Two of them also compute what a contract cannot: the end of a claim, and the short
  form in which a cursor says whom it was given to. Whether that is this request is compared in the contracts, and so is that a caller without a policy reads only as itself.

- One small rule is in an adapter and not in a contract: `ScopeDecisionsAdapter` refuses when a policy allows with a blank reference. In l9-state that is a rule of `StateService`, and the
  answers are the same.

**The comparison on MongoDB can waver, and then it is run again.** Some claims last one real second, and the two sides are asked one after the other. So a claim can end between them, and every
later identifier is numbered differently. In the audit l9-state differed from itself in the same way, once there was a short random pause before the second side.

**One difference that the comparison does not show,** because it uses no policy: when a configured policy refuses with a reason of its own, l9-state returns that reason, and the generated
action says `SCOPE_FORBIDDEN`. The policy that l9-state ships gives no other reason.

Not compared: identifiers and the authorization reference, which are each side's own, and the packet that caused an event (`causation_ref`), which is missing from
the generated events (R21).

Four things cannot be said. None was repaired.

| What | Smallest witness | What it costs | Would Advertising-Bot use a repair? |
| --- | --- | --- | --- |
| A value that only the commit can know, in a record that the contract writes | The fence of `state.claim` is the highest one and one more. It has to be read first, and the commit then holds only if it still is the highest ([`fence_moved.py`](state-witness/fence_moved.py)) | When somebody takes and releases the claim between the two, l9-state answers `claimed`, and the generated action answers that the same operation can be tried again. Nothing was kept, and the next try gets the fence. It did not happen in the races above and was forced. The sequence number of a journal event is the same gap: the store puts it in after the contract wrote the event | No. Its ledger reads a revision and commits if it still holds, and every job of it can be repeated |
| Something about each entry of a list | A page of `state.events`: that it is in order, holds at most `limit` entries and starts after the position. The contract gets the list and the last position, and trusts both | The store keeps these rules, and the 78 cases check them. A declared store states them itself ([ADR-0051](../../adr/0051-a-read-that-answers-with-a-page.md)) | Not for an action. Its `schedule.yaml` runs a job for each tenant and operation, and nothing generates that yet ([MANUAL-IMPLEMENTATION.md](MANUAL-IMPLEMENTATION.md)). Stating it needs a port that lists them, which it does not have. It can be declared now |
| Adding seconds to an instant | The end of a claim: the time of the store and `ttl_seconds`. l9-state writes an instant as text, and the grammar adds integers | The port adds them | No. Its times are whole seconds, and its contract `derive_signals` adds to one |
| Signing and opening a cursor | `CursorCodec` of l9-state: an HMAC with a secret | It stays a port. A secret has no place in a contract | No. It has no cursor |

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
6. **Four rules of the nine actions have no case.** Each of these passes all 78: a tombstoned revision whose `state_digest` was made with `active`; a second page of `state.list` whose resume
   cursor stands at the present end of the journal and not where the first page stood; a `state.ack` of a signed cursor from ahead of the journal; and a `state.history` with the
   cursor of another object.
7. **Its adapter in memory dates some receipts by another clock.** The operation semantics say that `issued_at` and `committed_at` are of the service. For a tombstone, a restore, and a
   refused claim, renewal or release the adapter in memory takes the clock of the store. The MongoDB adapter takes the service's. In production both are close, and no case tells them apart.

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
| `state.tombstone`, `state.restore`, `state.claim`, `state.renew`, `state.release`, `state.ack` | Declaration missing | Generated in the witness, behind a port whose commits take the receipt. `state.tombstone` and `state.ack` use a commit that l9-state has. The other four need one that takes the receipt, as its `transition` does |
| `state.list`, `state.events`, `state.history`; STATE-CURSOR-001 | Declaration missing. The signature stays bound source | Generated in the witness: where a page starts and ends, what it says about its coverage, and when there is a next one. The contracts also compare what a cursor was given out for. A declared store makes the page, as its own adapter does ([STORE-PAGES](lanes/STORE-PAGES.md)). The codec signs and opens |
| The store; STATE-ATOMIC-001, STATE-IDEMP-001, STATE-TENANT-001, STATE-OUTCOME-001, STATE-OUTCOME-003, STATE-AMBIGUITY-001, STATE-RECOVERY-001 | Bound source of the product | A generated store keeps these for `state.get` and `state.create`. Its collections are others than those of l9-state, so replacing the store means moving data |
| STATE-REV-001, STATE-LIFECYCLE-001, STATE-RESTORE-001, STATE-FENCE-001, STATE-CLAIM-001, STATE-JOURNAL-001, STATE-EVENT-001, STATE-RETENTION-001, STATE-RETENTION-002 | Declaration missing | A declared store keeps each on PostgreSQL, and on MongoDB ([STATE-STORE-INVARIANTS](lanes/STATE-STORE-INVARIANTS.md)). Here they live in its store, and replacing that means moving data |
| STATE-ERASE-001 | Declaration missing | A declared store keeps it too, also with a row for each revision, as here: one commit clears them all ([ADR-0050](../../adr/0050-what-a-commit-answers-with-and-writes-at-once.md)). `most` is also a limit on erasing: an object with more revisions than it says is refused whole, until the declaration says more (1000 in the witness). The own store of l9-state keeps it today |
| The catalog of payload schemas, the scope policy, the cursor codec, the startup, the client | Bound source of the product | |
| STATE-BUDGET-001 | Bound source of the product | The Gate runtime ends the request. Its reserves are its own |
| STATE-BUDGET-002 | Blocked, the Foundation | R42 |
| Who acted for whom, and the packet as the cause | Blocked, the Foundation | R21 (G7) |
| `ScopeAuthorization` without an adapter | Declaration missing | Its owner, point 5 above |
| A change of the database schema under stored data | Generated where it only adds: `store-upgrade` ([ADR-0052](../../adr/0052-a-store-that-holds-data-gets-what-its-declaration-adds.md)). The rest is refused by name | [lanes/STORE-UPGRADE.md](lanes/STORE-UPGRADE.md). Nothing in this snapshot asks for it |
| STATE-DOMAIN-001, STATE-PROVIDER-001, STATE-BIRTH-001, STATE-EVENT-OPT-001, STATE-RETRY-002 | Excluded, the product's own | They say what l9-state does not do, or advise a caller |

Of its 31 invariants: 1 is generated, 15 wait for a declaration, 9 are kept by bound source, 1 is blocked, and 5 are excluded.
