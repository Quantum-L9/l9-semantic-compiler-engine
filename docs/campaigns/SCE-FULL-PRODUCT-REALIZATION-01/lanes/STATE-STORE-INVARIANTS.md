# STATE-STORE-INVARIANTS: which rules of a mature store can a declared store keep
Brief-SHA256: ac56194745d9edc47d24af55f2ab71d744aeaf0ebf50bff79b63fa2bdc81e860

[REVERSE-REALIZATION.md](../REVERSE-REALIZATION.md) left ten invariants of l9-state with the words "Whether a declared store can keep them was
not tried". They were tried. No file under `src/` changed.

**A declared store can keep all ten on PostgreSQL 16 and on MongoDB 9.0.9.** On MongoDB this needed the repairs of F307-1 and F307-2, which came with GAP-2 on the same
day ([below](#repeated-after-the-repair)). One of them, STATE-ERASE-001, it cannot keep in the form l9-state has: a row for each revision. Three gaps of the compiler
were found. GAP-2 was closed the same day.

> Since then GAP-1 and GAP-3 are closed too, by [STORE-LOWERINGS](STORE-LOWERINGS.md) (ADR-0050), and a declared store keeps STATE-ERASE-001 also with a row for
> each revision, up to the number of rows that it declares as `most`. `state-witness/store/` shows what is true now. What is said of these two gaps below is the record of the day they were found.

| | Gap | Reason | Used by Advertising-Bot | State |
| --- | --- | --- | --- | --- |
| GAP-1 | A commit cannot write every row that shares a part of a key | no admitted form | no | **closed** (ADR-0050, `every`) |
| GAP-2 | In MongoDB a needed column without a value was stored as null, and the commit was answered `committed` | no lowering for an admitted form | no: its store is in PostgreSQL, which refuses | **closed**: the commit is refused (ADR-0049, point 8) |
| GAP-3 | A commit cannot answer with a value that it made itself | no lowering for an admitted form | no | **closed** (ADR-0050, `committed`) |

## The witness

[`state-witness/store/`](../state-witness/store/) is a generic product, `example.objects`. Nothing in it names l9-state.

| File | What |
| --- | --- |
| [`objects.yaml`](../state-witness/store/objects.yaml) | the declared store: an object, its claim, a journal and its events |
| [`contracts.py`](../state-witness/store/contracts.py) | the nine behavior contracts, and the frame they share written once. They are judged by the admitted schema |
| [`checks.py`](../state-witness/store/checks.py) | what is asked of each rule, on a real database |
| [`folded.py`](../state-witness/store/folded.py) | two functions of the product, for one of the other forms below |
| [`witness.py`](../state-witness/store/witness.py) | generates, starts both databases, runs everything and compares it with what is recorded |

One command runs all of it, in about a minute with `L9_MONGOD`, and in about three with `L9_MONGO_URI`:

```bash
L9_STORE_PYTHON=<python with psycopg[binary,pool] and pymongo> L9_MONGOD=<mongod of MongoDB 9.0> \
  uv run python docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/state-witness/store/witness.py
```

It needs PostgreSQL under `/usr/lib/postgresql` or in `L9_POSTGRES_BIN`. `L9_MONGO_URI` can name a throwaway replica set in place of
`L9_MONGOD`; the database `example_objects` in it is deleted. The exit code is 0 only when everything ends as recorded. So it also fails once a
gap is closed, and then the record has to be changed.

Both databases are real. Callers that race are twelve at once, over the connections of three stores. Only who may change an object and which
erasure was decided are answered in memory: in l9-state that is another port too, and no rule here is about its provider.

## The ten rules (AC-1, AC-2)

The clauses are those of `invariants.yaml` and `contracts/STATE_OPERATION_SEMANTICS.yaml` (here: OS) in l9-state at
`d8b5c31d260876be270ced6d538fa31055c16d47`. Each was run on both databases. "Broken" is one change of the declaration or the contract, and the check
of that rule notices it on both, for the reason that is recorded.

| Rule | Clause | What states it in `objects.yaml` and the contracts | Goes through | Is refused | Broken |
| --- | --- | --- | --- | --- | --- |
| STATE-REV-001 | invariants 30; OS 104 to 124 | `object.counter: revision` with `absent: -1`. `create` is conditional on `known_before`. No operation takes a row away | 0, then one more for each change. A repeat, a refusal and a claim add nothing | eleven of twelve changes at one revision; a tombstone, a restore and an erasure at another revision; an id used again after a tombstone and after an erasure | the first revision is 1; a tombstone, a restore or an erasure ignores the expected revision |
| STATE-LIFECYCLE-001 | invariants 53; OS 107 to 136, 157 to 164 | the condition `lifecycle` of each operation | active, tombstoned, active, erased | nine steps that the rule does not have, five of them from erased. Of a change and a tombstone at one revision, one | `change` takes any lifecycle |
| STATE-RESTORE-001 | invariants 54; OS 126 to 136 | `object.retained`, which `tombstone` writes, and the condition `source_revision` of `restore` | a new active revision with the retained payload | another source; an object that is not tombstoned; one that somebody else claimed; eleven of twelve at once | any source will do |
| STATE-ERASE-001 | invariants 55; OS 47 to 49, 157 to 164, 365 to 370 | `erase` writes `payload` and `retained` without a value. Only the object holds a payload | no table holds the text any more. Revision, fence and events go on, a claim that held ends, and operations from before are answered with their receipts | every operation after it | `erase` leaves the payload; `erase` leaves the claim |
| STATE-FENCE-001 | invariants 28; OS 137 to 149, 174 to 184, 279 to 282 | `claim.fence` is written by `claim` alone, as one more. Each commit compares `claim_id` and `fence` with the claim that holds at the clock of the database | fences 1, 2, 3 over an end by time and a release. A renewal keeps its fence | a second claim while one holds, for somebody else and for its holder, and the first one stays; an old fence, for a change, a tombstone, a renewal and a release; the same for a holder with an old fence or an old claim of their own, also for a restore and an erasure; a claim that has ended; a caller without the claim that holds; eleven of twelve claims | each claim gets fence 1; a claim is given while one holds; five operations ignore the fence, and three of them the claim |
| STATE-CLAIM-001 | invariants 35; OS 284 | the contract asks the port that decides before it looks at a claim. The revision stays a condition | with a claim, and without one while nobody holds one | the holder who may not; the holder at another revision; the claim of somebody else | a claim stands for a permission |
| STATE-JOURNAL-001 | invariants 33; OS 65 to 67 | the event is a write of the same commit as the object | one event for each revision, in order | a repeat, a refusal and a claim leave none. A connection that dies before COMMIT leaves no event and no gap in the numbers | the number is not raised, so an event replaces another; a restore writes no event |
| STATE-EVENT-001 | invariants 40; OS 401 | `journal`, a counter for each space, gives `event.seq` | sixty writers in two spaces and two tenants: each space counts 1 to 40 by itself. A consumer that reads meanwhile gets them in order | a number that is not there yet is answered `none_yet` | one counter for the tenant |
| STATE-RETENTION-001 | invariants 38; OS 281 to 282, 355 | a claim ends by comparing `expires_at` with the clock. No generated file deletes a row or asks the server to, and a store has no word for it | the row of a claim that has ended is still there, and its fence goes on | the ended claim, with nothing cleaned up. When its row is taken away behind the store's back, nobody is let in. In PostgreSQL the role of the service cannot delete | a missing claim counts as none |
| STATE-RETENTION-002 | invariants 56; OS 157 to 162 | `erase` needs the answer of a decision port, and the policy it names has to be the one the object was bound to | the decided erasure, once of twelve at once | no decision; a decision for another policy. No other operation takes a payload away | any policy will do |

What is different from l9-state, and no gap: `claim` does not ask for a revision, and `erase` asks whose claim it is, which l9-state leaves out (OS 163). One answer, `claim_refused`, for what it tells apart in five codes, and refusals that are not
kept. Conditions can be told apart one by one, and keeping a refusal is ADR-0048. The clock of a store counts whole seconds, so a claim can end up to one
second early. No clause of the ten asks for more. "No table holds the text" is what a query finds: after an erasure, old row versions of PostgreSQL and the log of either database
can still hold it for a time. On MongoDB l9-state has the same limit.

## The other form of a retained payload (AC-3)

l9-state keeps the payload of every revision, so any of them can be read and restored (OS 133, 270 to 271). Two more forms of the same store do that:

| Form | Any revision is restored | A source that is not retained | An erasure leaves no payload |
| --- | --- | --- | --- |
| `history`: a row for each revision, as l9-state has it | yes, both | refused, both | **no, both** (GAP-1) |
| `folded`: all payloads in one value of the object, which a function of the product folds | yes, both | refused, both. In MongoDB since GAP-2 is closed | yes, both |

So where a history is long, `history` is the form that fits and GAP-1 stands in its way. `folded` grows with each revision, and a document of MongoDB is
limited to 16 MiB. That limit was not run into here.

| What was asked | Earliest refusal | Its message |
| --- | --- | --- |
| an erasure that writes the record `revision` twice | the check of the behavior contract | `'revision' is declared twice` |
| an erasure that writes `revision` with a part of its key | `port-realize` | `nothing says the revision of revision` |
| an erasure that reads `revision` with a part of its key | `port-realize` | `['space', 'object_id'] does not name one row of revision` |
| a needed column whose value is missing in the call | nothing in the compiler refuses it. Both databases do, when it is written | the commit is answered as not committed |
| a claim that answers the fence it gave | `port-realize`; the contract with it is accepted | `committed has a field no declaration gives` |

## The gaps (AC-5)

Advertising-Bot is `Quantum-L9/l9-wip@14b5e3e1`, folder `Advertising-Bot`. Its ledger uses what the ten rules are made of: a revision as a condition
(`spec/service/ports/ledger.yaml:595`), a counter that each commit raises (`:605`), one answer for one identity (`:598`), and the truth after a lost COMMIT
(`:691`). All of that is there already. It has no sequence, no fence and no lease, and says of its schedule that it "needs none, because every job can be repeated"
(`spec/service/obligations.yaml:213`).

**GAP-1. A commit cannot write every row that shares a part of a key.**

- *Witness:* the form `history`, and the first three refusals above. A commit writes one row of each record. This is so in the contract ("each once", `behavior_contract.schema.yaml`,
  `effects.atomic`) and in the declaration, where a row is named by its whole key.
- *A repair* adds a word to the operation of a declared store: these columns of every row with this part of the key. The contract needs no new form, because a
  store already writes records that the contract does not name (`set`). It changes `_write` and `commit` in `passes/port_realization.py`, the same in `passes/document_store.py`, and
  the MongoDB runtime, which has no such statement. The check that one row was written cannot hold for it.
- *Touches:* no store that does not use the word. Each MongoDB store gets a new runtime module.
- *Advertising-Bot:* no obligation uses it. It keeps every day of every campaign in one value (`spec/service/stores/ledger.yaml:52`; LEDGER-CHARGES, `spec/service/ports/ledger.yaml:621`), which is the
  form `folded`, and it takes nothing away.

**GAP-2. In MongoDB a needed column without a value is stored as null. Closed on 2027-01-02:** the repair is the one below, and `needed` and `folded` are refused on both databases now.
What follows is how it was found.

- *Witness:* `needed` in `witness.py`, one column: `label: {sort: string}`, with `{written: [object, payload, label]}` and a payload without `label`. PostgreSQL answers `aborted` and writes nothing.
  MongoDB answers `committed`, with `label: null`.
- *Why:* whether a member of an `opaque` value is there is known only in the call. The lowering leaves it to the database (`passes/port_realization.py:901`: "the database refuses it, which is answered as not
  committed"). That is true of `NOT NULL`. A collection has no such rule, and `passes/document_store.py` does not make one.
- *It matters most* where a function of the product refuses by answering nothing. The commit it means to stop goes through.
- *A repair* gives the statement of MongoDB the names of its needed columns, and its runtime refuses the write when one has no value. In the shared module `record_store_core.py` it would hold for every
  provider, but then every store has to be generated again.
- *Touches:* stores in MongoDB. No product is known to have a generated one: l9-state has its own adapter.
- *Advertising-Bot:* it refuses in this way (`spec/service/stores/ledger.yaml:307`, "one that is none is not kept"; `reported` in `authoring/service_src/ledger_queries.py:243` then answers `{}`; LEDGER-CHARGES asks for "answered moved, and nothing
  is written"). Its store is in PostgreSQL (`spec/service/stores/ledger.yaml:7`), where this holds. So a repair moves nothing there, and it is not counted as a transfer. It is the one of the three that has to come before a
  store like that moves to MongoDB.

**GAP-3. A commit cannot answer with a value that it made itself.**

- *Witness:* `a commit says a value it made` in `witness.py`. The form is admitted: an outcome of class `committed` can have fields, and a repeat of the same operation is already answered with values of the
  store (`answer`). Only the first answer has none.
- *What it costs:* the contract of `claim` reads the highest fence first, and its commit holds only if it is still the highest. Somebody who claims and releases in between makes it fail, although the object is free. That
  is forced in the check `a claim is given after another came and went`: refused on both databases, and given in the form `unread`, whose contract neither reads the fence nor says it.
- *The same limit as R43*, the request "a value that only the commit can know", which the lane of the other nine actions drafts and whose witness is `fence_moved.py` (#312). **A declared store meets half of it:**

  | | In a record | In the answer |
  | --- | --- | --- |
  | the next fence of a claim (STATE-FENCE-001) | no limit: the store writes it in the commit, as `unread` shows | the limit: read first, and fail when it moved |
  | the number of an event (STATE-JOURNAL-001) | no limit: the store writes it, and sixty writers at once lose nothing | the limit, and no clause of the ten asks for it |

  So a product with a declared store needs R43 only for a value it has to answer with, and that form is admitted already. A contract that writes such a value into a record itself still needs R43.
- *A repair* lets the declaration say the fields of `committed`, as it does for `answer`. It changes `commit` in `passes/port_realization.py` and the last line of `_apply` in `record_store_core.py`, so every store has to be
  generated again.
- *Advertising-Bot:* no operation of its ports has a field in `committed`. It reads a revision and commits if it still holds.

**No need of the Foundation beyond R43.** GAP-1 can be stated in the compiler's own form (R41), and the other two have an admitted form.

## Repeated after the repair

The audits of #305 and #307 confirmed three defects of the generated stores. They are repaired, and GAP-2 with them. The command above was run again with the repair.

| Defect | Results it touched | Again |
| --- | --- | --- |
| F307-2: the MongoDB clock was off by the time zone of the process | on MongoDB: STATE-FENCE-001, STATE-CLAIM-001, STATE-RETENTION-001, and every end of a claim by time | as recorded, in UTC, and once more with `TZ=America/New_York` for the processes of the store, both databases |
| F307-1: without a majority a repeat could be answered from a receipt that was lost later | on MongoDB: the repeats in STATE-REV-001, STATE-ERASE-001 and STATE-JOURNAL-001, and STATE-FENCE-001 | as recorded, with one healthy member. Without a majority this witness was not run. `tests/test_slot_store_mongodb.py` loses it with another product, on three members |
| F305-1: the startup check did not cover how an identity counts | none. No store here is started on data of another declaration | `tests/test_slot_store_postgres.py` and `tests/slot_store_probe.py` |

## Dispositions (AC-4)

In the words of REVERSE-REALIZATION.md, whose table now says the same:

| Rules | Disposition |
| --- | --- |
| STATE-REV-001, STATE-LIFECYCLE-001, STATE-RESTORE-001, STATE-FENCE-001, STATE-CLAIM-001, STATE-JOURNAL-001, STATE-EVENT-001, STATE-RETENTION-001, STATE-RETENTION-002 | Declaration missing |
| STATE-ERASE-001 | Unsupported lowering, for the row of each revision that l9-state keeps (GAP-1). Its own store keeps the rule today |

"Declaration missing" says what the compiler can do. To use it, l9-state would have to move its data, as the table says of the store itself.

## Checks (AC-6, AC-7)

- `witness.py`: ends with `all as recorded`. Ten rules on two databases, forty-eight runs of a broken rule (24 changes), four other forms, five questions to the compiler.
- `make check` and `make validate` pass. The full suite was not run here: no file it reads changed.
- `CONSUMER-CHANGES.md` has one more sentence on #308. Checked against `_source_surfaces` and `compile_port_realizations`: every group is read, whatever its name, when it is a list of mappings. Another shape is refused.
