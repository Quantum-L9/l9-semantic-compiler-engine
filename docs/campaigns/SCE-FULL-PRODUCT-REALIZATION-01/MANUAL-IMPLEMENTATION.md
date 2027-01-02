# Which obligations of a service the compiler takes over

As of 2026-12-30, with [ADR-0036](../../adr/0036-declared-port-realizations.md) and [ADR-0037](../../adr/0037-deploy-files-of-a-service.md). Measured on the synthetic register
service (`tests/synthetic_register_service.py`) and on one real service that shares nothing with it. What that service still
writes by hand is recorded beside it.

| Obligation | v0.26.0 | Now | Register service | One real service |
|---|---|---|---|---|
| Who the caller is, and their role for a tenant | by hand | generated from a declaration | 1 of 1 operation | 2 of 2 |
| Storage: keys, revisions, conditions, idempotency, one transaction, an answer that got lost | by hand | generated from a declaration and the port contract | 2 of 2. One calls a function of the product. | 22 of 22. Five do. |
| Tenants kept apart by the database | by hand | generated, and an exempt role is refused at startup | every table | every table |
| A port without a provider | a stand-in by hand | declared | 1 of 1 | 9 operations of two ports |
| Objects, settings, startup, shutdown | generated, once every adapter was written | the same, and wrong settings stop the start | starts | starts |
| Image and deployment profile | by hand | generated from the lock and the declaration | built, run, stopped | what is missing is named |

Of the 43 port operations of the real service 33 had no code and needed it. Now 35 need none, five call one function of the
product, and three are its adapter to another product.

## What stays with a product, and why

| What | Why |
|---|---|
| A computation that is its policy | A language that can say it is a programming language. It is a named function, and the manifest lists it. |
| An adapter to a provider or to another product | What the other side answers and refuses is theirs |
| Its witnesses | A test derived from the same source proves less |

## Reusable, and not built

None is needed to start a service.

| What | State |
|---|---|
| A change of a store that holds data and does not only add: taking away, renaming, filling in | `store-upgrade` writes the script for what is added, and refuses the rest by name (ADR-0052). A value for rows that are there is a decision about data |
| Noticing that `identity_within` changed under a database from before 2027-01-02 | Such a database does not say what its identities count within. The store warns at each start, and its owner runs the statements in the warning (ADR-0048, point 9) |
| Another value for each of many rows in one commit | `every` gives all rows of a part one value (ADR-0050). A value of its own for each needs a program, which a declaration is not |
| Running a declared schedule | Needs a port that lists what the jobs are for. A product can declare it now, as a read that answers with a page (ADR-0051), and has to. A list of the tenants is none: a page is of one scope |
| One HTTPS request with one limit and no redirect | Part of one product's adapter. Shared once a second product needs it. |
| A readiness claim for a service | `--birth-ready` lists what the admitted rules ask of it and refuses. No admitted rule says when it is ready (ADR-0044) |
| An admitted form of the declarations | Not needed while only this compiler reads them (ADR-0036) |
