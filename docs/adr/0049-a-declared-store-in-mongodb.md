# ADR-0049: A declared store in MongoDB

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, reverse realization audit of 2027-01-01, finding G3. No semantics change:
`l9.binding/provider/mongodb@1` is admitted with its facts. The declaration is still this compiler's own (ADR-0036), and with a second
provider it goes back to the Foundation, as ADR-0036 said it would: request
[R41](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/FOUNDATION-REQUESTS.md#r41-the-form-of-a-declared-store). Nothing here waits for the answer.

## Context

- l9-state keeps its records in MongoDB, by about 2,000 lines of its own adapter. The compiler could write a store only for PostgreSQL, so a
  product with this provider had nothing to declare.
- Of the generated store, most was never about PostgreSQL: which identity counts, what a repeat gets, when a refusal is kept, how a value is
  computed, when a call has to end.

## Decision

1. **The declaration is the same.** Only `provider_binding_ref` says which database. Every check of a declaration is made once, for both.
2. **The commit protocol is one module**, `record_store_core.py`, with the same bytes for both. Beside it stands the module of the database:
   `record_store_runtime.py` for PostgreSQL, `document_store_runtime.py` for MongoDB. The generated store holds statements its module
   understands, and nothing else of a database.
3. **It uses only what the binding states.**

   | What the store needs | `l9.binding/provider/mongodb@1` |
   | --- | --- |
   | All writes of a commit, or none | `transactions`: `replica_set` or `sharded_cluster`. A server of its own is refused at startup |
   | A read of one moment | `snapshot_isolation`. Also a read is committed by the majority, which is the precondition the fact names |
   | One commit of a scope after another | `unique_key` and the write conflict of `snapshot_isolation`: each commit first writes the document of its scope. The one that loses is rolled back and run again, while its time lasts |
   | What became of a COMMIT without an answer | `commit_outcome_unknown_signal`: the same COMMIT is asked for again, which the server carries out once |
   | One clock | `server_authoritative_time_in_update_expressions`: `$$NOW` of the write that takes the scope. The driver gives it without a zone, and it is UTC |
   | A server the facts are stated for | `server_version_range`: 9.0. Another is refused at startup |

4. **A record is one document**, its `_id` the scope and the key. So the server keeps keys unique without an index somebody has to create. A value
   no operator reads (`opaque`) is kept as its JSON text, because a document cannot hold every JSON value as it was given.
5. **Tenants are kept apart by the statements, not by the server.** MongoDB has nothing like row security that the binding states. Every statement of
   the runtime names the scope, and a function of the product gets documents of its scope only. The manifest says so under `tenants`. A product
   whose law asks the database itself to keep them apart needs PostgreSQL.
6. **`shared_scope` is refused** for this provider. A commit that reads a row every scope shares has to keep it from changing, and a transaction here
   holds only what it writes.
7. The schema is a script for `mongosh`. Its digest also covers the columns, because no collection states its fields.
8. **An answer waits for the COMMIT of the transaction it was read in** (added 2027-01-02, after the audit of #307, F307-1). A primary that has lost its majority
   goes on answering for some seconds, and reads what it wrote alone. After the failover that is gone. So here every answer of a commit waits for a
   COMMIT by the majority: a repeat, another request under the identity, a condition that does not hold, a row that is not there, a key another tenant
   has, and a value that is there already. A call that gets no such COMMIT is unanswered,
   also one that was to be refused and wrote nothing: its behavior answers `undecided`, and a caller sees that more often than with PostgreSQL. For that, whether a write can be carried out is asked before
   the first one, because a transaction that wrote can only be rolled back. PostgreSQL keeps its way: on its one primary a statement sees only what
   was committed.
   The same question covers a value that always has to be there and that the call does not give. PostgreSQL refuses it by `NOT NULL`. Here nothing did, and
   the commit took effect with a null.
9. **Waiting for the majority has a limit** also where a call declares none: the timeout of the connection, for the COMMIT and once more for asking about it.
10. **A number has one kind** (added 2027-01-02, after the audit of #316). The driver gives an int from 2^31 on as its own class, `Int64`. The store asked whether it is in a
   `range`, which Python answers by counting for everything that is not exactly an `int`, so the process never came back. The bounds are compared now, and what
   is read becomes a plain `int` before the store or a function of the product sees it.

## What this does not do

- **Take over the database of l9-state.** Its documents have another form, and its adapter has operations a store does not have: journals with a
  sequence, leases, cursors. That adapter stays bound source. What it shares with this store is the protocol, and that is what was learnt from it.
- **A sharded cluster** is accepted at startup and was not tried.

## Evidence

- `tests/test_slot_store_mongodb.py`, on a replica set of MongoDB 9.0.9: the product, the contracts and the nineteen checks of ADR-0048, with one name
  changed. A lost COMMIT is tried three ways: after it took effect, before it arrived, and with the whole transaction gone. Also in the zone
  `America/New_York`, where the clock was five hours ahead until F307-2 was repaired.
- The same file, on a replica set of three members: two of them are killed, the primary is asked seven things and answers none of them, and another
  member takes over. Nothing is left, and the same call is committed once. Before the repair the repeat was told `identity_known`.
- Six changes of the runtime, one at a time, and a check noticed each: the scope is not written, a rolled back commit is not run again, a lost
  COMMIT is not asked for, a refusal is not kept, a repeat is not compared, and a transaction that is gone is not told from one that is
  undecided.
- PostgreSQL after the split: its store tests, the register service, and the 135,708 calls of Advertising-Bot, answered alike.
