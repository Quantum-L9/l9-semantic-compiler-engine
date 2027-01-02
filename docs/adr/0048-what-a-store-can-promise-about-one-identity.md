# ADR-0048: What a generated store can promise about one identity, one refusal and one deadline

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, reverse realization audit of 2027-01-01, findings G4, G5 and G6.
No semantics change: every form below is already admitted in `l9.schema/behavior-contract@1`. What is new belongs to the
store declaration of [ADR-0036](0036-declared-port-realizations.md), which is this compiler's own (`compiler_owned`).

## Context

l9-state is a store that was engineered by hand. Its contract asks of a commit three things a generated store could not give:

| | l9-state (`contracts/STATE_OPERATION_SEMANTICS.yaml`) | The generated store until now |
| --- | --- | --- |
| G4 | An identity belongs to one action and one request. With another it is `IDEMPOTENCY_COLLISION` | An identity counted for one operation, and a repeat with other content got the kept answer |
| G5 | A conflict or refusal commits its receipt and nothing else, and a repeat gets it again | A refusal left nothing, so a repeat was judged anew |
| G6 | A call ends within its budget. After a possible commit the receipt is looked up, by the original identity only | Fixed limits, and a lost COMMIT was always `unknown` |

The Foundation's own specimen `slot.revise` asks for the first and for several reasons to refuse. The store refused it at
compile time: it took a commit with exactly one outcome of class `not_committed`. So the grammar could say all of it, and the
lowering could not realize it. Every product with such a contract wrote its store by hand.

## Decision

**All of it is declared, and a store that declares none of it behaves as before**, but for points 4 and 9. Its database schema keeps its
digest, so a store that holds data still starts.

1. **`identity_says: {values, otherwise}`** names what a repeat has to say again, such as a digest of the request, and the outcome
   when it says something else. The values come from what the caller said: never from a row, the clock or a setting.
2. **`identity_space: <name>`** makes one identity count for several operations. In the specimen one operation writes the revision and
   another records the refusal. Without the space both could take effect under one identity. All operations of a space compare the
   same values and answer a repeat with the same fields, or the declaration is refused.
3. **`refused: [{condition | row, outcome, kept, fields}]`** gives each reason its own outcome. `not_committed` names the outcome where no
   other one is, and `interrupted` the one for a commit that was rolled back for no reason of the request: a lock, a limit, a lost
   connection. Every outcome of class `not_committed` has to be answered by something, or the declaration is refused.
   - With `kept: true` the receipt of the refusal is committed and nothing else. A repeat gets the same outcome and the same fields,
     whatever changed since. `no write took effect` stays true: the receipt is the store's own, as that of a success is.
   - In MongoDB also a refusal that is not kept waits for its COMMIT, and is `undecided` when that gets no answer (ADR-0049, point 8).
   - A refusal that is kept in a space needs its outcome in every operation of that space, because each can be asked to repeat it.
4. **After a lost COMMIT the server is asked what became of that one transaction** (`pg_xact_status`, by the number the transaction had).
   Nothing is sent twice. Committed: the answer that was lost. Aborted: `interrupted`, if the operation declares it. Otherwise, and when
   the server cannot say it in time, the call stays unanswered, and the behavior answers `unknown` as before. This holds for every
   generated store, without a declaration.
5. **`deadline: {parameter, reserve_ms}`** takes the limit of a call from a parameter, such as the `budget_ms` of the context. The work ends
   when `reserve_ms` is left. COMMIT may use half of the rest, and the question after it goes on until a sixth is left. A commit that ran
   out of time before COMMIT is `interrupted`. A read can name the outcome that says so (`late`).
6. **A read can look up a receipt** (`{receipt_of: <space>, identity: [...], optional: true}`), which is what a reconciliation does.
7. **Two behaviors may name different fields of one read.** The contract says that a field an outcome does not declare is not read, so one
   answer with the fields of both serves each. Any other difference is still refused.
8. **`null_is_absent: true`** on a column says that a null is read back as absent. Without it a field that can be both is refused, as before.
9. **What an identity means does not change under stored data** (added 2027-01-02, after the audit of #305, F305-1). A receipt is found again only under
   the same space, by the same parts, and it is compared with the same values. So these belong to what a database is asked for at startup:
   - In a store whose receipts hold more than the answer, they are in the digest: the spaces, the parts of each identity, the values a repeat says
     again, the fields of the receipt and the refusals it can hold. Before, a store that held data started under a renamed space, and a repeat
     was committed a second time.
   - A store that declares none of it keeps the digest it has. Its schema writes one more line for each commit into `l9_store`, which the digest does
     not cover: what the identity of that operation counts within. At startup the line has to be the same. A database that has no such
     line opens, and the store logs a warning that names the operations and the statements that are missing.
   - In a store of the first kind the digest covers every operation that commits. So one new operation also keeps the store from opening its data, although
     nothing old means something else. Its owner then decides, as with every other change of the schema.

## What this does not do

- **Protect a database that was created before point 9** from a later change of `identity_within`. It has no line that says what it was. Refusing it
  would lock out everybody who holds data, so it is only said, at each start, until its owner adds the line: the statements are in the warning and at the end of the
  schema. The same holds for an operation that was added after the database was created.
- **Notice an operation that got another name** in a store that declares no space. Its name is the space of its identities, and it is the name in the
  behavior contract.

- **A budget for a whole behavior.** Each call gets what the contract passes it. A behavior reads no clock, so it cannot pass what is left.
  A node is held to its limit by the Gate runtime, which cancels; a cancelled commit is unknown to its caller, as before.
- **A server that hangs without closing the connection.** The deadline cancels the statement, and the driver waits for the server to say so.
- **A failover.** The provider binding states facts about one primary server only. The number of a transaction means nothing on another.

## Evidence

- `tests/test_slot_store_postgres.py`, on PostgreSQL 16: the two specimens unchanged, compiled to a node, with no handwritten line in the
  store. 400 random calls answer as the adapter in memory that the fixture wrote by hand. Twelve racing calls with one identity, from three
  processes, leave one effect. A connection lost before and after COMMIT, one lost earlier, a server that cannot say, a kept refusal after
  the world changed, and a budget that ends while another holds the lock.
- Point 9: the missing line, its warning and the statements in it, on both databases, in `tests/slot_store_probe.py`. `test_a_store_that_holds_data_does_not_open_with_another_identity_space` on PostgreSQL, and the same for each part of it as a digest. The register
  service keeps the digest it had before.
- `tests/test_slot_store.py`: 25 declarations that are refused, each with its reason.
- `tests/register_probe.py`: of the two lost answers, the one that took effect is answered now. Before, both were undecided.
- Advertising-Bot (`l9-wip@14b5e3e1`), compiled with this and otherwise unchanged: see
  [the campaign record](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/REVERSE-REALIZATION.md).

## Consequences

- The runtime module of every store has other bytes. `port-realize --check` names it, and the builds refuse the old one until
  `port-realize` wrote it again.
- A node that uses a store declares `psycopg-pool` beside `psycopg`, because every imported distribution is declared.
- The Foundation is asked nothing new by this. What it was asked before still stands: within what an identity counts (R10) and whether the
  record of a refusal is a receipt in the sense of a selected pattern (R19).
