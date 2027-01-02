# STORE-PAGES: a read that answers with a page of rows

What was decided, and why, is [ADR-0051](../../../adr/0051-a-read-that-answers-with-a-page.md). This is what was asked of it and what was tried. It stands on ADR-0050.

| | Asked | Met by |
| --- | --- | --- |
| 1 | Is such an answer admitted today? | Yes. `state.list`, `state.events` and `state.history` in [`state-witness/`](../state-witness/) are such contracts, and the admitted schema accepts them. Nothing is asked of the Foundation |
| 2 | A page of one scope, on both databases, with its index | `every_row_is_given_once_in_the_order_of_its_code_points`, `the_caller_can_say_the_values_and_the_order_has_two_columns`, `a_page_costs_what_a_page_costs` (thirty open among 30,000: a page of 3 reads at most 4 rows) |
| 3 | The position stays right while others write | `a_row_that_stays_is_given_once_while_others_write`, `a_row_that_comes_is_given_where_the_reader_has_not_been`, `a_journal_is_read_without_a_gap_while_others_write`, `what_one_read_answers_is_of_one_moment`. What is promised and what is not is the table in the ADR |
| 3a | Who keeps a position and comes back misses nothing, or the declaration says that it is for one pass | `position` is always stated. `follow` is proven by the compiler or refused. The audit of #318 found three declarations that got past the proof, and a follower missed rows with each (F318-1). Each is refused now. `who_follows_misses_no_commit_that_ends_late`: a commit stops before its COMMIT, one from another process with the next number has to wait, and a reader sees neither |
| 3c | A reader hands back the last place it got, also from 2^31 on, where the driver of MongoDB gives a number a type of its own (F318-2, repaired by #319) | `a_journal_is_followed_past_what_fits_in_32_bits` |
| 3b | A position means the same after the language of the database changes | the PostgreSQL checks run in two databases, sorted by English and by Swedish with capitals first |
| 4 | No other scope, never without a limit, and wrong uses by name | `a_page_holds_no_row_of_another_tenant`, `a_page_is_never_larger_than_declared_and_says_what_follows`, `what_is_no_position_starts_nothing_over`; 59 declarations in `tests/test_store_pages.py`, each for both databases |
| 5 | A store without the word stays what it is | `test_a_store_without_the_word_keeps_its_schema_and_its_plans`; the pinned digests of the other stores did not change; Advertising-Bot below |
| 6 | Two products | below |
| 7 | Each check matters | 63 checks and parts of a check, and then 11 of the repaired proof, were taken out or turned, one at a time, in a copy of the tree. Thirteen survived at first: two refusals, a negative size, in MongoDB the order, the limit and the session of a page, and seven conditions of `follow`. Each has its test now |

The checks with long names stand in `tests/task_store_probe.py` and run on a real server of each kind.

## Advertising-Bot

`l9-wip@14b5e3e1`. Its source is not changed.

**As it is**, compiled with this: 124 cases, 56 witnesses, 46 broken requirements noticed, 135,708 calls answered alike on PostgreSQL 16, and both digests as before (`9fa79283…`, `0234968c…`). It has no page.

**In a scratch copy** with one more read of its ledger, "the operations that are watched, a page at a time", and one operation of the service that answers with it for the role of a worker. Both were written
in the product's own authoring files. The compiler wrote the store, the behavior and the HTTP surface. Then the service was started as its own entry point starts it, with real tokens and PostgreSQL 16, and the job
`watch` of its schedule ran its first step against it. Nobody named an operation to the job.

| Round | Found | Done |
| --- | --- | --- |
| 1 | 600 of 900 operations, in 6 pages of at most 100, although 1,000 were asked for | the 50 whose time was over are stopped (`campaign_over`), and no other |
| 2 | the 550 that are left | nothing new |
| 3, after the operator's stop | the same | all 250 that could still spend are stopped (`stop_active`) |
| for the other client | its own 60 | |

What this does not show: the two other steps of that job need the landing page and the platform, which have no provider. The rows were put into the ledger for the run. **For real the product has to declare that read
itself**, and the jobs "for each tenant" need a list of the tenants, which a page does not give.

## l9-state

[`pages.yaml`](../state-witness/pages.yaml) declares the three reads that answer with a page, against their own contracts. [`pages.py`](../state-witness/pages.py) generates the store, and asks it beside the adapter of l9-state. Before each
read the records of that scope are copied over, both are asked, the answers are compared field by field, and the generated one goes on into the behavior. On a replica set of MongoDB 9.0.9:

| Run | Result |
| --- | --- |
| Its 78 cases, all 13 actions generated | **78 pass**; 38 pages, all equal |
| The 1,073 further calls of `alike_nine.py`, and three other seeds | the same 13 differences as without it; 342 pages, all equal |

So `state.list`, `state.events` and `state.history` need no handwritten query any more. Its store stays its own: taking it over means moving data, as before.

```bash
python pages.py generate <folder>        # with the compiler on the path
PYTHONPATH=<node>/src:<l9-state>/src:<l9-state>/tests:<l9-state>/fixtures/conformance L9_STATE_MONGO_URI=<replica set> \
  python pages.py <folder> judge.py
PYTHONPATH=<node>/src L9_STATE_MONGO_URI=<replica set> python pages.py <folder> alike_nine.py <l9-state> mongo
```

The node is the one that [`scratch.py`](../state-witness/scratch.py) describes. The database `state_pages` is deleted.

## Cut

An order by a column that can change, the newest first, and rows that every tenant shares. No witness needs one of them. The reasons are in the ADR.
