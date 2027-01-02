# STORE-LOWERINGS: a commit that answers with a value it made, and one that writes every row of a part of a key
Brief-SHA256: 270e400ff7c92f2139f314c320a9c6e98d51d3d4b640fe2ecdb46877cff2e168

Closes GAP-3 and GAP-1 of [STATE-STORE-INVARIANTS](STATE-STORE-INVARIANTS.md), for PostgreSQL and MongoDB. What was decided, and why, is
[ADR-0050](../../../adr/0050-what-a-commit-answers-with-and-writes-at-once.md). It stands on the repair of the generated stores (#314), which closes GAP-2.

## In short

```yaml
claim: # a commit answers with the value it made
  set: {claim: {fence: &next {op: add, args: [{record: [claim, fence]}, {const: 1}]}}}
  committed: {fence: *next}
erase: # a commit writes every row with a part of the key
  every:
    revision: {by: {space: {parameter: space}, object_id: {parameter: object_id}}, clear: [payload], most: 1000}
  refused:
  - {none: revision, outcome: nothing_kept}
  - {most: revision, outcome: too_many}
```

GAP-1 needed one word, `every`, and its lowering. So both gaps are in one pull request.

## Acceptance

| | Met by |
| --- | --- |
| **AC-1** the first answer and every repeat are equal | `a_repeat_is_answered_with_what_the_first_was`, `of_racing_calls_each_gets_a_number_of_its_own` (ninety calls, thirty identities, three stores), `after_a_lost_commit_the_answer_is_still_the_one`, `an_answer_nobody_could_read_is_no_commit`. The form is admitted: `test_the_answer_of_a_commit_is_an_admitted_form` |
| **AC-2** every row of a part, in one commit | `every_row_of_the_part_is_written_and_no_other` (another tenant, another part), `none_is_an_answer_of_its_own`, `too_many_rows_are_refused_and_none_is_written`, `rows_that_come_meanwhile_are_written_or_come_after`, `a_connection_that_dies_leaves_all_or_nothing`, `what_refuses_later_leaves_no_row_written`, `a_needed_column_without_a_value_refuses`, `a_row_put_in_from_outside_is_not_half_counted`, `two_thousand_rows_are_one_commit` |
| **AC-3** the witnesses of the last lane | [`state-witness/store/`](../state-witness/store/): `history` and "a claim is given after another came and went" pass on both databases, and its list of gaps is empty. STATE-ERASE-001 is `Declaration missing` now |
| **AC-4** who uses neither word | the digest is the one the compiler gave at `6ea0fa53`, pinned in `test_a_store_that_says_neither_word_keeps_its_schema_and_its_plans`. By hand, on both databases: a store written by that compiler was filled for two tenants and opened with the new one. Six repeats got their kept answer, and the next commit went through. Such a store also logs the warning of #314 at startup, because it has no lines that say what an identity counts within |
| **AC-5** Advertising-Bot, unchanged, `l9-wip@14b5e3e1` | 124 cases, 56 witnesses, 46 broken requirements noticed, 135,708 calls answered alike on PostgreSQL 16. Digests `9fa79283…` (ledger) and `0234968c…` (sign-in), as before. **It uses neither word**, so nothing here is a transfer to it |
| **AC-6** wrong uses, by name | 37 declarations in `tests/test_store_lowerings.py`, each for both databases, and a part that a function names |
| **AC-7** each check matters | see below |
| **AC-8** the documents | ADR-0050, `CONSUMER-CHANGES.md`, `MANUAL-IMPLEMENTATION.md`. Nothing in `src/` names l9-state or Advertising-Bot |

The fifteen checks, most of them named in AC-1 and AC-2 stand in `tests/shelf_store_probe.py` and run on a real server of each kind.

**AC-7.** In a copy of the tree, 43 checks and parts of a check were taken out or turned, one at a time, and a test failed each time. Three survived at first: whether an
answer can be read, whether a needed column has a value, and whether as many rows were written as counted. Each has its test now.

## Where it touches the lines of #314

Each is needed, and each keeps what the repair decided:

| Place | Why |
| --- | --- |
| `record_store_core.py.txt`, `_apply`, before `attempt.wrote = True` | Since the repair a refusal before the first write is *committed* in MongoDB. So everything of this lane that can refuse is judged before that line: the rows are counted, their values and the answer are computed. The rows are written after it. Written earlier, rows would stay although the commit was refused; `what_refuses_later_leaves_no_row_written` shows it |
| the same file, the first text | two points more, beside the one of the repair |
| `document_store_runtime.py.txt`, `write()` | one more kind of statement. `fits()` is not asked about it: a declaration can give it no key and no unique column, and a needed value is judged in the core |

## What the audit of #316 changed

- **F316-1.** A commit that wrote a row by its key and also through `every` raised its `counter` twice on PostgreSQL, and answered a value that was not in the row. It is refused
  by name for both databases.
- Also refused now: a part that is `unique`, a `most` that no server counts to, and an optional field of `committed` that only a repeat would have.
- Two broken variants that no test noticed have one each: counting in MongoDB outside the transaction, and a refusal that is committed after rows were written.

**The time of the pull-request tests.** When `Repo.mk` changes, CI runs the 20 test files nearest the change, for 120 seconds, and leaves the rest to the nightly. It was green and had left
tests out: 4 at #314, 39 here. The files of this lane take 1 of about 150 seconds of test time. One file took as long as the whole run, because a file is never split between workers:
`tests/test_generated_behavior_node.py`.

| The 20 files of CI, four workers, on one machine | Seconds | The longest file |
| --- | --- | --- |
| before | 72 | 68 |
| the candidate authority is read once for one content (`tests/synthetic_behavior_node.py`) | 56 | 42 |
| its tests of names and malformed fields are a module of their own | 45 | 24 |

The 184 tests of that file are the same ones with the same assertions, 116 in it and 68 in `tests/test_generated_behavior_node_names.py`.

## Tests

- `tests/test_store_lowerings.py` (82), and on real servers `tests/test_store_lowerings_postgres.py` and `tests/test_store_lowerings_mongodb.py`.
- Run with them: `test_slot_store.py`, `test_slot_store_postgres.py`, `test_slot_store_mongodb.py`, `test_port_realization.py`, `test_port_realization_postgres.py`. None was skipped. `make check` and
  `make validate` pass. The full suite was not run here; CI runs the rest.

## Parked

- A generated MongoDB store asks for `pymongo>=4.13` (`passes/document_store.py`). That admits versions with CVE-2026-106435, which is repaired in 4.18.3. Found while the alerts were
  looked at ([CLOSURE.md](../CLOSURE.md)), and not changed here: it changes what a consumer has to install.
