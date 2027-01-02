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
   | One clock | `server_authoritative_time_in_update_expressions`: `$$NOW` of the write that takes the scope |
   | A server the facts are stated for | `server_version_range`: 9.0. Another is refused at startup |

4. **A record is one document**, its `_id` the scope and the key. So the server keeps keys unique without an index somebody has to create. A value
   no operator reads (`opaque`) is kept as its JSON text, because a document cannot hold every JSON value as it was given.
5. **Tenants are kept apart by the statements, not by the server.** MongoDB has nothing like row security that the binding states. Every statement of
   the runtime names the scope, and a function of the product gets documents of its scope only. The manifest says so under `tenants`. A product
   whose law asks the database itself to keep them apart needs PostgreSQL.
6. **`shared_scope` is refused** for this provider. A commit that reads a row every scope shares has to keep it from changing, and a transaction here
   holds only what it writes.
7. The schema is a script for `mongosh`. Its digest also covers the columns, because no collection states its fields.

## What this does not do

- **Take over the database of l9-state.** Its documents have another form, and its adapter has operations a store does not have: journals with a
  sequence, leases, cursors. That adapter stays bound source. What it shares with this store is the protocol, and that is what was learnt from it.
- **A sharded cluster** is accepted at startup and was not tried.

## Evidence

- `tests/test_slot_store_mongodb.py`, on a replica set of MongoDB 9.0.9: the product, the contracts and the nineteen checks of ADR-0048, with one name
  changed. A lost COMMIT is tried three ways: after it took effect, before it arrived, and with the whole transaction gone.
- Six changes of the runtime, one at a time, and a check noticed each: the scope is not written, a rolled back commit is not run again, a lost
  COMMIT is not asked for, a refusal is not kept, a repeat is not compared, and a transaction that is gone is not told from one that is
  undecided.
- PostgreSQL after the split: its store tests, the register service, and the 135,708 calls of Advertising-Bot, answered alike.
