# ADR-0052: A store that holds data gets what its declaration adds

## Status

Accepted, as a command of this compiler (`compiler_owned`), like the store declaration of
[ADR-0036](0036-declared-port-realizations.md). Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane STORE-UPGRADE. No semantics change.

## Context

- **A generated store opens only a database that has its digest.** So a product that declared a page (ADR-0051), one more column or one more record had a program that did not
  start on its own data. It refused, as it should, and nothing wrote the change.
- **Written by hand, the change can do harm that nobody sees.** What an identity counts within is part of what every stored receipt means (ADR-0048, point 9). A script that opens the
  database for another meaning makes used identities usable again.

## Decision

```bash
python -m l9_semantic_compiler store-upgrade --deployed-root <source of what runs> --source-root <new source> --output-dir <dir> \
  [--retired <commit> ...]
```

Both declarations are lowered by the same compiler and compared. For each store whose schema changes the command writes two scripts, and it prints what they add. **It runs nothing.** Where nothing
changes it says so and writes none.

1. **It only adds.** A new record. An optional column of a record that is there. The indexes of `pages` and `every`. A new operation that commits. An index that nobody needs any more
   stays and is named.
2. **Everything else is refused by name**, and nothing is written:

   | What | Why |
   | --- | --- |
   | a record or a column that is gone | its data is not |
   | a new column or counter that is needed | the rows that are there have no value for it |
   | another sort, key, `counter`, `once`, `exclusive`, `absent` or `unique`, or optional that was needed, or the reverse | the rows were written under the old one |
   | another provider, database, scope or shared scope, and rows that every scope could read now | the data is elsewhere, or was written for one scope |
   | anything that changes what an identity means: what it counts within, the name its receipts lie under, what a repeat has to say, what a receipt holds | a used identity would count as new, or a true repeat as another request |
   | an operation that commits and is gone | with another name, its used identities would count as new |

3. **An operation that is gone for good is named:** `--retired <commit>`, the exact name, once for each. Its receipts stay, and the script says how many there are. Its name cannot come back for
   something else: a script that adds an operation stops when receipts lie under its name.
4. **The script asks the database, and not the old declaration.** It stops, and changes nothing, unless the database has the digest it starts from and says itself what each
   identity counts within. A database from before 2027-01-02 does not say that. Then the script gives the statements its owner runs first, if `identity_within` was never changed under the data.
5. **The old program goes on meanwhile, and can be started afterwards.** Both digests stand in the database. It keeps what it does not know: it writes only its own columns. What it commits
   lacks what is new, and the command names that (`not_written_by_the_old_program`).
6. **The second script ends this.** It takes the old digest away, so the old program does not start any more. The first one never runs it. A database does not show which program holds
   a connection, so the owner has to be sure that none runs.
7. **`position: follow` on a record that holds rows** needs more, because the old program numbered them and goes on. The old declaration has to pass the same proof, with the same counter, and
   the script stops when a row has a number above its counter. **On MongoDB it is refused:** its script cannot hold the writers still while it looks.

### The order

| Step | Who |
| --- | --- |
| 1. Run `1-add`, while the old program goes on | the owner of the database |
| 2. PostgreSQL: give the role of the service its rights on the new tables, which the script names | the owner |
| 3. Start the new program. Stop the old one when it is not needed | who runs the service |
| 4. Run `2-retire-old-program` when nobody will go back | the owner |

### How each script keeps its word

**PostgreSQL:** one statement, and not inside a transaction of somebody else. What it adds takes effect together or not at all.

- It waits at most five seconds for a lock. It takes the table that every commit writes first. So it never waits for a commit that waits for it. Without this the two did
  block each other, and a test showed it.
- Row security hides all rows from the owner too. So the tables whose rows are looked at are closed for a moment and read without it. That part ends before an index is built.
- **While an index is built every commit waits, and reads go on.** Measured on two million rows of about 700 bytes: 0.8 seconds for a million rows when half of them are in
  the index, 1.8 when all are. A program gives up on a lock after three seconds and answers that nothing was committed. So above one or two million rows choose a quiet moment. A new column takes no time.

**MongoDB:** it looks first. Then come steps that can each be done twice, and the digest is the last. One that was stopped is run again from the beginning. MongoDB builds an index while others write.

### Programs of 0.27.0

A store generated by 0.27.0 reads only the first line of `l9_store`. The first script writes behind it, so such a program starts after it, and it was tried. 0.27.0 wrote no line about its identities, so point 4 asks for
them.

## What this does not do

- **Take away, rename or fill in.** A value for rows that are there is a decision about data. A column that is needed is added as optional, and the product says what absent means.
- **Build an index beside the writers on PostgreSQL** (`CONCURRENTLY`). It cannot be part of one statement, and a failed one leaves an index that is not valid.
- **Move data** from another database or a store written by hand.
- **Connect to anything.** The owner of a database runs the scripts.

## Evidence

- `tests/test_store_upgrade.py`: what is added and each refusal, for both databases, and the command.
- `tests/test_store_upgrade_postgres.py` and `tests/test_store_upgrade_mongodb.py`: the scripts on a real server of each kind, with the old and the new program as processes of their own.
- Two products that hold data: [STORE-UPGRADE](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/lanes/STORE-UPGRADE.md).
