# What a person still writes

As of 2026-12-30, with #272 and [ADR-0037](../../adr/0037-deploy-files-of-a-service.md). Measured on two products: `l9.advertising-bot-service`, and the
synthetic register service of `tests/synthetic_register_service.py`, which shares nothing with it.

## The increase

| Obligation of a service | Before (v0.26.0) | Now | Advertising-Bot | Register service |
|---|---|---|---|---|
| Who the caller is, and their role for a tenant | by hand | generated from a declaration | 2 of 2 operations | 1 of 1 |
| Storage: keys, revisions, conditions, idempotency, one transaction, an answer that got lost | by hand | generated from a declaration and the port contract | 17 of 22 operations whole, the other 5 but for one function each | 1 of 2 whole |
| Tenants kept apart by the database | by hand | generated, and refused at startup if the role is exempt | every table | every table |
| A port that has no provider yet | a stand-in by hand | declared | 7 of 7, and 2 of 4 | 1 of 1 |
| Objects, settings, startup and shutdown | generated, if every adapter existed | the same, and wrong settings stop the start | the whole process starts | the whole process starts |
| Image and deployment profile | by hand | generated from the lock and the declaration | what is missing is named, no file yet | built, run, stopped |

Operations of ports that need handwritten code in Advertising-Bot, of 43 in six ports:

| | Before | Now |
|---|---|---|
| None: composed, generated, or declared without a provider | 7 | 35 |
| One function of the product inside a generated operation | 0 | 5 |
| A handwritten adapter, all for SEO-Bot | 3 | 3 |
| Nothing at all, so the service could not start | 33 | 0 |

The seven platform operations and two of `evidence` count as declared: the service starts, and answers that they are unavailable. They are
work that remains, below.

## What remains, and why no compiler takes it

| What | Size | Class | Why it stays, or what would change that |
|---|---|---|---|
| How the ledger adds up money: `ledger_queries.py` | 207 lines, 5 functions | product rule | The committed total, the fullest day in the grant's timezone, what campaigns made by hand may still cost. Each is policy of this product. A language that can say them is a programming language. |
| The adapter to SEO-Bot: `seo_bot_adapter.py` | 174 lines, 3 operations | another product's contract | Its answers and refusals are SEO-Bot's. About 50 lines, one HTTPS request without a redirect and with one limit, would be shared machinery once a second product needs it. |
| An adapter for Google Ads | 7 operations, not written | provider | Needs an account and what Google documents. The declaration without a provider holds its place. |
| A source of cleared content and paid observations | 2 operations, not written | undecided | Nobody has said who clears content. |
| The core's public functions: `api.py` | small, passes calls on | product surface | The names are the product's. |
| The witnesses and the ports in memory | tests | independent evidence | A test the compiler derives from the same source proves less. |

## What remains for a person who operates it

| What | Why |
|---|---|
| The issuer of the tokens, the audience, the seven service settings, the server | Facts of a deployment |
| Creating the schema of a store as its owner role, and the first roles | The service's own role cannot, on purpose |
| How long Google may change a bill | Unknown ADS-S-03 |
| Accepting the core (SCE-FPR-B22) | The owner's decision. The image also waits for it: its lock needs the core where a build can fetch it. |

## Reusable, and not built

Each would serve every service. None is needed to start one.

| What | State |
|---|---|
| Changing the schema of a store that holds data | A store refuses a schema it was not generated with. Nothing writes the change. |
| Running a declared schedule | `schedule.yaml` says what runs, and no port of the product lists the clients and campaigns it runs for. The product has to say that first. |
| Telling a person | l9-observability-core has events and no alerts |
| `--birth-ready` for a service | No admitted rule says what a service needs for it |
| An admitted form of the declarations | Offered to the Foundation as a candidate. Until then every record says `candidate_not_admitted`. |
