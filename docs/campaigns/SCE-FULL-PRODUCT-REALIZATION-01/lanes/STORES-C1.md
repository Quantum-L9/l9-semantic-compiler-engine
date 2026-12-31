# SCE-FULL-PRODUCT-REALIZATION-01: STORES-C1

Brief-SHA256: 5261d73466977c00f57adb19a264a4cd18f7c3aedca12e2469b39ce1aaf6df27

One meaning for `when` and `otherwise` in a store declaration. Closes finding CG-1, a silent change of meaning.

## Spec (acceptance)

- AC-1: CG-1 has a disposition with evidence, and the two spellings either mean the same or one is refused with its location.
- AC-2: a regression test fails on main and passes on the branch, for the top-level form and for the nested form.
- AC-3: the rollover test runs on PostgreSQL, was not skipped, and shows a window that begins again.
- AC-4: the ledger of service attempt 5 has the stored bytes, or every difference is explained.
- AC-5: the existing store, idempotency, tenant and concurrency tests pass and no assertion is weakened.

## The defect

At main `4828e6a3`, `_values` in `passes/port_realization.py` took `when` out of a column of `set` before it read the
expression. `otherwise` was left alone with the value, so it stood for a missing value only, and a failed `when` kept the old
value. Inside an expression the same words mean: the value while `when` holds, and otherwise the other one.

A `when:` with nothing after it was dropped on top of a column and refused inside an expression. A column set to nothing at all
ended the compiler with an `AttributeError`.

## Disposition

Both places have one meaning, the nested one. `when` without `otherwise` on top of a column still keeps the old value. The
decision, the rejected alternative (refuse the two words together) and what it means for a declaration that exists are in
[ADR-0036](../../../adr/0036-declared-port-realizations.md), amendment of 2026-12-31.

## Evidence

Run on 2026-12-31 with PostgreSQL 16 and `L9_STORE_ACCEPTANCE_REQUIRED=1`, which makes a missing server a failure.

| AC | Observation |
| --- | --- |
| AC-1 | `test_when_and_otherwise_mean_the_same_on_top_and_inside`: both spellings lower to one expression. The refusals name `commit_entry.set.entry.kept_at.when`. |
| AC-2 | The new tests of `tests/test_port_realization.py` on the compiler of main: 4 fail. On the branch all pass. The nested form was right before, so its assertion passes on both and guards it. |
| AC-3 | `a_window_that_is_over_begins_again`: counts 1 and 2 in one window, the window ends, the next count is 1 with a new beginning, and the one after it is 2. Not skipped. |
| AC-3, main | There a needed column without a first row is refused, so nothing is kept at all. With a row put in by hand, the plain spelling still had its old beginning after the window had ended, and the nested one had a new one. |
| AC-4 | The seven generated files of attempt 5, written again by this compiler, have the stored digests. |
| AC-5 | The other checks of the probe pass. No assertion was changed. One statement that puts a row in by hand names the three new columns of the synthetic service. |

Declarations that exist: no store declaration of the two products that have one, or of this repository, says both words on top
of a column, so none gets another adapter. For one that does, made for this check, the adapter of the old compiler is reported
as `stale` by `port-realize --check`, and writing it again changes that one expression.

The full suite was not run here. It is CI's.
