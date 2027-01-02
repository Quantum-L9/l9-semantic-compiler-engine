# ADR-0050: What a commit answers with, and which rows it writes at once

## Status

Accepted, as a form of this compiler (`compiler_owned`), like the rest of the store declaration of
[ADR-0036](0036-declared-port-realizations.md). Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane STATE-STORE-INVARIANTS, GAP-3 and GAP-1.
No semantics change: both behavior contracts below are admitted today by `l9.schema/behavior-contract@1`.

## Context

- **A commit could not say a value it made itself**, such as the next number of a sequence. The contract form allows it: an outcome of class
  `committed` has fields. The lowering refused every such field that is needed. So a product read the value first and committed only if it still
  held, which fails when somebody else came and went in between.
- **A commit wrote one row of each record.** A rule that changes every row under one parent in one transaction, such as an erasure of every kept
  version, could not be declared. Doing it row by row in several commits shows others a state that is half done.

## Decision

Two words in the operation of a store, each optional. A store that says neither keeps its schema, its startup digest and its answers.

### 1. `committed: {field: expression}`

It says where each field of the `committed` outcome comes from, with the expressions of `answer`.

- **One value, kept once.** It is computed in the commit, kept in its receipt, and returned. A repeat reads the receipt. So the first answer and
  that of every repeat are the same: also after a lost COMMIT, for racing callers, and when the value has moved on since.
- **So a repeat has to be able to say it.** The `already_applied` outcome needs the same field with the same form, or the declaration is refused.
  A field stated here is not stated again under `answer`. An optional one stated only under `answer` is refused: the first answer would be
  without it, and a caller would read that as none.
- **It is judged before COMMIT.** A needed value that is missing, or one of another sort, rolls the commit back. Otherwise the caller could not read the
  answer, and would take a commit that took effect for one nobody knows the end of.

### 2. `every: {record: {by, set, clear, most, optional}}`

It writes named columns of every row that has a part of the key, inside the same commit.

| Member | Meaning |
| --- | --- |
| `by` | the part: some columns of the key, each with an expression. Never none and never the whole key |
| `set`, `clear` | columns with one new value for all of these rows, and columns that lose theirs |
| `most` | how many rows one commit may write. It has to be stated. It is a limit on what the product can do: a part with more rows is refused whole, every time |
| `optional: true` | no row is fine too |

- **They are counted first**, before the commit writes anything, and it holds its scope, so no other commit adds one meanwhile. The count is
  a value: `{wrote: record}`, for `committed`, `answer` and `set`.
- **None, and too many, are refusals** like any other: `refused: [{none: record, outcome}, {most: record, outcome}]`, which can be kept. Without an
  entry they have the outcome `not_committed`. Nothing is written, so nothing is half done.
- **They are the rows that were there.** A row that the same commit writes by its key comes after them.
- **Nothing else is reached.** Every statement names the scope of the call, and in PostgreSQL row security holds as well.
- A record with a `counter` has it raised in each row, once for a commit. So `every` on such a record is refused when the same commit also writes a row
  of it by its key. That row can be one of these, and on PostgreSQL it counted one change twice: the commit answered 2 and the row said 3 (audit of #316,
  F316-1). Without a `counter` a record can be written both ways.
- In MongoDB the schema gets an index for each part, because a document's key is no index for a part of it. So a store there that begins to
  use the word has another digest. In PostgreSQL the digest stays.

### 3. What is refused, by name

A field the outcome does not have, a needed one nobody states, one a repeat does not have, and a value that is none of this commit. A part that is
empty, the whole key, unique, or not of the key, and one that a function of the product names. A written column that is of the key, unique, missing, or needed and
cleared. A record that is kept once, or whose `counter` the same commit raises by a key. No limit, or one above 2^63 - 2, which is as far as both servers count. `{wrote: …}` where nothing is written so, in a condition, or in a refusal. Either word on an operation
that only reads.

## Why not

- **A value for each row of its own.** Then a declaration would hold a program. That stays a function of the product and single rows.
- **A lower limit of the compiler for `most`.** The providers state none in rows. MongoDB ends a transaction after 60 seconds by default, and a call ends at its
  own limit. Both roll it back whole. How many rows that allows depends on the rows, so the product states it.
- **A new form of the contract.** The records a commit changes beyond what its contract names are the store's already (`set`, ADR-0036).

## Evidence

- `tests/test_store_lowerings.py`: what is generated, and every refusal above, for both databases.
- `tests/test_store_lowerings_postgres.py` and `tests/test_store_lowerings_mongodb.py`: fifteen checks on a real server each. Ninety racing calls with thirty
  identities, a COMMIT lost before and after it took effect, another tenant and another part untouched, a limit that is met and one that is passed by
  one row, a connection that dies after every row was written, writers of one part at once, and 2,000 rows in one commit.
- [`state-witness/store/`](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/state-witness/store/): an erasure of a row for each revision, and a claim that answers with its
  fence, through generated behavior.
- What was tried by hand, and each check taken out once: [STORE-LOWERINGS](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/lanes/STORE-LOWERINGS.md).

## Consequences

- The generated modules of every store have other bytes. `port-realize --check` names them, and a build refuses the old ones until
  `port-realize` wrote them again.
- R43, a value only the commit can know in a record that the *contract* writes, stays a question for the Foundation.
