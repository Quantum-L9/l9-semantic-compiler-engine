# STORE-UPGRADE: a store that holds data gets what its declaration adds

What was decided, and why, is [ADR-0052](../../../adr/0052-a-store-that-holds-data-gets-what-its-declaration-adds.md). This is what was asked of it and what was tried. It stands on ADR-0051.

| | Asked | Met by |
| --- | --- | --- |
| 1 | The old program goes on beside the new one, and a used identity stays used | `the_old_program_goes_on_and_a_used_identity_stays_used`: it writes all the time while the script runs; its 20 identities get the kept answer from both programs, and nothing is written |
| 2 | It keeps what it does not know | `the_old_program_keeps_what_it_does_not_know` |
| 3 | Tried with programs that the older compilers generated themselves | below; the checks of both databases were also run with an old program from `main` at `afc96b19` |
| 4 | The script never guesses | `another_database_is_left_alone`, `a_database_that_does_not_say_what_an_identity_means_is_asked_for_it`, `an_identity_that_counts_within_something_else_stops_it`, `receipts_under_the_name_of_a_new_commit_stop_it` |
| 5 | Run twice, by several at once, cut off, or without its turn | `a_second_run_and_one_beside_it_change_nothing` also compares the result with a database made from nothing. PostgreSQL: a connection that is cut, and a commit that hangs. MongoDB: stopped before each of its six steps and run again |
| 6 | Nothing that does not only add | 17 changes in `tests/test_store_upgrade.py`, each for both databases, and the ones about receipts, scopes, rights to read and followed numbers |
| 7 | Each check matters | 60 checks and parts of a check were taken out or turned, one at a time, in a copy of the tree. Ten survived at first, among them three about receipts and three about followed numbers, and each has its test now. One is left: `row_security = off` beside `NO FORCE`. It is there so that a table which still hides its rows ends the script, and does not look empty |

The checks with long names stand in `tests/store_upgrade_checks.py`.

## Advertising-Bot: its ledger, on PostgreSQL 16

`l9-wip@14b5e3e1`. Its source is not changed. The service was compiled three times: by 0.27.0, by `main` at `afc96b19`, and in the scratch copy of
[STORE-PAGES](STORE-PAGES.md) whose ledger has one read with a page. Each was started as its own entry point starts it.

| Step | 0.27.0 | `main` |
| --- | --- | --- |
| The old program makes the database and fills it: settings, six switches of the stop, 20 campaigns stopped because their time was over. 300 operations were put into the ledger for the run | yes | yes |
| The new program before the script | refuses to start | refuses to start |
| The script at once | asks for the 12 lines about identities, and changes nothing. With them it runs | runs |
| The old program works all the time while it runs | every call is answered as before | the same |
| The old program started again afterwards | starts | starts |
| The six switches again, same identities, from the old, the new and the restarted program | the kept answers, and the stop is as it was | the same |
| The new read | lists exactly the watched operations of the old data | the same |
| The old program after the second script | does not start; the new one does | the same |

Why the switches: a switch that took effect again would turn the stop on or off a second time, and nobody asked for it.

## The store of objects, on MongoDB 9.0.9

The store in [`state-witness/store`](../state-witness/store/), which keeps the ten store rules of l9-state. Its own witness filled it with the store of `main`: 75 objects, 166 events, 192 receipts. Then it got a list of its objects.

- All 192 requests that had taken effect were sent again, with the same identities, through the old and then the new program. **No row of the store changed.** 186 were answered as repeats. Six were refused by the
  behavior before it asked the store, because their claim is over or its row was deleted by the witness. Both programs refuse the same six.
- The list names exactly the objects of the tenant. After the second script the old program does not start.

What this does not show: l9-state itself. Its store is its own, and taking it over means moving data.

## Cut

What takes away, renames or fills in, an index built beside the writers on PostgreSQL, and `follow` on a MongoDB record that holds rows. The reasons are in the ADR.
