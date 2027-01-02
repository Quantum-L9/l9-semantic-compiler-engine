# ADR-0051: A read that answers with a page of rows

## Status

Accepted, as a form of this compiler (`compiler_owned`), like the rest of the store declaration of
[ADR-0036](0036-declared-port-realizations.md). Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane STORE-PAGES.
No semantics change. A read may return an `opaque` field, and a position, a count and "more" are fields beside it
(`l9.schema/behavior-contract@1`). Three admitted contracts of this kind stand in the campaign's
[`state-witness/`](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/state-witness/): `state.list`, `state.events` and `state.history`.

## Context

- **A declared store named a row by its whole key.** "The next rows of this scope after this place" had no form, so a list, a history or a feed of
  events was written by hand.
- **A contract cannot speak of each entry of a list.** That a page is in order, holds no more than asked for and starts after the position was a
  promise nobody stated. A store can keep it, because it makes the page.
- **Work that starts without a request needs such a list.** A job that runs "for each operation that is not finished" has to be told which those are.

## Decision

One word in an operation of a store that reads: `pages`. A store that does not use it keeps its schema, its startup digest and its plans.

```yaml
list_open:
  pages:
    open:
      of: task                                  # the record; the name of the page, when left out
      by: {project: {parameter: project}}       # the part of the key that every row has
      where: {state: {one_of: [new, held]}}     # other columns
      order: [task]                             # the rest of the key
      position: one_pass                        # or follow: what the last place is good for
      after: {task: {parameter: after}}         # the place behind which the page begins
      limit: {parameter: limit}                 # how many are asked for; `most`, when left out
      most: 100                                 # and never more than this
      each: {make: {task: {record: [open, task]}, state: {record: [open, state]}}}
  found: listed
  fields:
    tasks: {page: [open, rows]}
    more: {page: [open, more]}
    last: {page: [open, last, task]}            # absent when the page is empty
```

1. **The order is of the key, and `by` with `order` is the whole key.** No operation of a store changes a key. So each row has one place, and it keeps it. That
   makes the promise below true, and not only likely.
2. **What is promised to a reader who asks for page after page, each with the last place of the one before:**

   | A row that | is given |
   | --- | --- |
   | is there and has the wanted values all the time | once, also when its other values are written meanwhile |
   | comes, or gets a wanted value, behind the place the reader has reached | in one of the pages to come |
   | comes, or gets a wanted value, before that place | not in this round. In the next one |
   | loses a wanted value before its page is read | not |
   | has it when its page is read and loses it then | with what it had at that moment |

   A place stays a place when its row is not wanted any more. Nothing else is promised: two pages are two moments.
3. **What a place is good for is stated, always: `position: one_pass` or `position: follow`.** The third line of the table is the difference.
   - **`one_pass`:** for the pages of one round. Who keeps the place and comes back later never sees a row that came before it, such as a smaller name, or one whose commit ended later.
     The next round finds it, from the beginning.
   - **`follow`:** a reader can keep the place, come back at any time, and misses nothing. This is a feed. The compiler proves it or refuses the declaration:
     - the order is one number, and every operation that writes the record takes it from one counter: what the counter has and a constant, and the same commit leaves the counter at it;
     - that is one row of the counter for all rows of a page: each operation finds it by its key, with the values of the same columns of the record, and writes the row it read. A unique
       column does not do, because another operation can give it to another row;
     - where there is no row yet, the number and the counter begin at the same value;
     - the counter numbers all rows of a page, and no operation sets it in another way;
     - no wanted value can come later: no `where`, or a record that is kept once. A set that the caller gives (`one_of: {parameter: …}`) is the caller's to keep: one that asks for more
       values later has to begin again.
   - **Why that is enough.** A commit holds its scope before it reads the counter, and until it ends. So the next number is given only when the commit with the one before has ended, and nobody sees a number
     without all smaller ones. l9-state does the same: it takes each number of its journal from a counter in the transaction that writes the event.
   - **Who writes into the database behind the store** has to keep this too. The store does not see it.
4. **One read is of one moment.** The rows, the pages and the clock of one operation are of one transaction.
5. **`most` is stated, and more is never fetched than one row above it.** A caller who asks for more gets `most` rows and hears that more follow. One who asks for none or less gets
   none, and hears the truth about what follows.
6. **`where`** compares a column with one value, with a declared set (`one_of: [...]`), or with a set the caller gives (`one_of: {parameter: kinds}`). Entries of a
   caller's set that no row can have are left out.
7. **Text is ordered by code point**, on both databases and whatever language a PostgreSQL database sorts by. So a place that somebody holds means the same after the language has changed, or the
   server's rules for it, and the two providers do not differ.
8. **Each form of a page has an index of its own**, in the schema. It holds only rows with the declared values. So a page of the few that are open costs the same, however
   many are done. Values that are known only in the call are compared row by row along the index.
9. **Half a position, or a text no place can be, is an error** and not a beginning. The behavior then answers as if nobody had answered. Starting over would
   give every row again, and nobody would notice.

### What is refused, by name

An order that is not the rest of the key, or names a column twice. No `most`, and one that is no positive number or above 16,000,000, which is all that one answer can hold. A position without a column of the order. A part or a compared value that can be absent, because
nobody could say whether that means every row or none. An opaque value that is compared, a column of the key under `where`, a set without different values of its column, and a caller's set
that is no `opaque` value. An entry that can be absent, one that asks a function of the product, and one that no field holds. **An answer that holds rows and says neither whether more follow
nor where it ended.** A page in an operation that commits. A page that does not say what its place is good for, and a `follow` that cannot be proven, with the operation that is in the way.

## What this does not do

- **Order by a column that can change**, such as an age or an amount. A row that moves could be given twice or never, and no position would help.
- **The newest first.** Nothing stands in its way, and nobody asked for it.
- **Order by a unique alternative of the key.** Such a column can be written. A record of its own with that key does it, as `change` in the witness.
- **Rows that every scope shares.** A page is of the scope of its call, and no other. So a list of the tenants has to come from elsewhere.
- **Sign a position.** Who gives it to a stranger signs it, as `CursorCodec` of l9-state does.
- **Bring the index into a database that holds data.** A store that begins to use the word has another digest, on both databases. Changing a schema under data is not built
  ([MANUAL-IMPLEMENTATION](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/MANUAL-IMPLEMENTATION.md)).

## Evidence

- `tests/test_store_pages.py`: what is generated, and each refusal above, for both databases.
- `tests/test_store_pages_postgres.py` and `tests/test_store_pages_mongodb.py`: thirteen checks on a real server each. The PostgreSQL databases sort by English, and by Swedish
  with capitals first. That showed that a condition on a text finds its index only when it compares as the index is ordered.
- What was tried by hand, on two products: [STORE-PAGES](../campaigns/SCE-FULL-PRODUCT-REALIZATION-01/lanes/STORE-PAGES.md).

## Consequences

- The generated modules of every store have other bytes, as with ADR-0050. `port-realize --check` names them, and a build refuses the old ones until `port-realize` wrote
  them again.
- What a schedule still needs is a port of the product that lists what its jobs run for. That port can now be declared.
