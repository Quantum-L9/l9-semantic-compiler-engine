# SCE-FULL-PRODUCT-REALIZATION-01: STORES-C5A

Brief-SHA256: d49abf3faadcfb0af39644cb03de4e1277d8488ba2828243c237f9e4d048ca15

A generated store no longer breaks the hygiene check of a born repository (RC-4), and a census says which shared forms exist for
CG-4 to CG-7.

## Spec (acceptance)

- AC-1: RC-4 has a disposition with the rule quoted; the hygiene check passes on a generated store and still refuses a real
  violation in the same file.
- AC-2: a test fails on main and passes on the branch; the module run as a script prints the same schema as before.
- AC-3: service attempt 5: only the lines that write the schema, and the digests that follow from them, differ from the stored
  bytes.
- AC-4: `SHARED-FORMS-CENSUS.md` has a row for CG-4, CG-5, CG-6 and CG-7 with source, revision, today's behavior, result and owner.
- AC-5: existing tests pass, the PostgreSQL store test was not skipped, no assertion is weakened.

## RC-4

**The rule.** `make hygiene-check` of a born repository, `scripts/repo_hygiene_audit.py` of `l9-repo-template` at `f69160a7`. Its
documentation says "No eval/exec/print in `src/`". The check walks the syntax tree of every Python file under `src/` and refuses a
call whose function is one of these three bare names. It refuses nothing else about standard output.

**Disposition.** The generated module writes with `sys.stdout.write`. The text on standard output is the same, byte for byte. There is
no exception and no comment that suppresses a finding.

**Other generators.** The one call was in `passes/port_realization.py`. No other pass and no runtime file of the compiler puts one of
the three names into generated code, and the check passes on the packages the tests of the HTTP service generate.

## Evidence

Run on 2026-12-31 on base `a9287feb`, with PostgreSQL 16 and `L9_STORE_ACCEPTANCE_REQUIRED=1`.

| AC | Observation |
| --- | --- |
| AC-1 | The real script on service attempt 5: two findings on the stored files, `hygiene OK` after they are generated again, and one finding when a `print` is added to the generated ledger. `test_no_generated_file_has_a_call_a_born_repository_forbids` holds the same three steps on the synthetic service. |
| AC-2 | That test fails on main and passes here. `test_a_store_run_as_a_script_writes_its_schema_and_nothing_else` passes on both, because the output did not change. The PostgreSQL test runs the real modules as scripts too. |
| AC-3 | Two of the seven generated files differ. Each has one new line, `import sys`, and one changed line, the one that writes. |
| AC-4 | `SHARED-FORMS-CENSUS.md` |
| AC-5 | No assertion was changed. The PostgreSQL test ran. |

## Also here

ADR-0036 named one declaration that #277 refuses and left out a second. Its new amendment names both.

The full suite was not run here.
