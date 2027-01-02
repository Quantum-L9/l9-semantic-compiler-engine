# Reverse realization: what a mature node shows about this compiler

Record of the audit of 2027-01-01. The compiler is the product that is improved. l9-state and Advertising-Bot are witnesses: nothing in
either repository was changed, and every experiment ran in a scratch copy.

## Coordinates

| What | Revision |
| --- | --- |
| l9-state | `d8b5c31d260876be270ced6d538fa31055c16d47`, which pins compiler 0.24.0 (`289500ee`) and Foundation `218057b0` |
| Advertising-Bot | `Quantum-L9/l9-wip@14b5e3e1958474a610c04f672971bb42361e5cb1`, branch `nodes` |
| Compiler at the start | `73c552fd2c96aed9871d5fb12c52847a28752d1c` (after 0.27.0) |
| Foundation | `d00784301547a2e3fd97ff2fbb36b22093d7deff` (v3.67.1) |
| l9-conformance | `d3d06f32e986619b676430e5dc1924a47dffb8d1` (0.5.0) |

## Baseline

| Experiment | Result |
| --- | --- |
| l9-state with its own pins | The closure reproduces the committed `node-image/` byte for byte (artifact manifest `sha256:69b7378e…`) |
| l9-state with 0.27.0 and its own lock | Refused, as meant: the lock is of another Foundation |
| l9-state with 0.27.0, its lock moved to v3.67.1 | Builds. Besides revisions and digests the node has one new file, `py.typed`. So nothing of its behavior was waiting for a newer compiler: its 13 actions are bound because it declares no behavior contract |
| Advertising-Bot with 0.27.0 | Builds. 124 of 124 cases, 56 of 56 witnesses, 46 of 46 broken requirements noticed, 135,708 calls answered alike on PostgreSQL 16 |

## The eight findings of the audit

Each was reproduced in the source and by a build before anything was changed.

| | Confirmed as | Disposition |
| --- | --- | --- |
| G1 adapter verification | Fact. And worse: a document for an adapter of a node was never accepted, because only `adapters.outbound` was read | Repaired, #304 ([ADR-0036](../../adr/0036-declared-port-realizations.md)) |
| G2 stage handoff | Fact | Repaired, #304 ([ADR-0043](../../adr/0043-a-stage-given-to-the-next-command.md)). l9-state found one more: recording refused its dates without quotes |
| G4 identity and collision | A lowering gap, not a gap of the grammar: the specimen `slot.revise` states it with admitted forms | Repaired, #305 ([ADR-0048](../../adr/0048-what-a-store-can-promise-about-one-identity.md)) |
| G5 durable refusals | The same | Repaired, #305 (ADR-0048) |
| G6 budget and ambiguity | A lowering gap for one call. What is left of a budget between two calls cannot be said | Repaired for one call, #305 (ADR-0048); the rest is a question for the Foundation |
| G7 delegated context | A gap of the admitted context: its fields are a closed list | Open, the Foundation's |
| G8 typed refusal at the entrance | Fact. The behavior contract names the answer, and the handler did not give it | Repaired, #306 ([ADR-0039](../../adr/0039-generated-request-contracts.md), amendment). That an operation id equals its transport key needs nothing new: a guard compares the two |
| G3 provider | Fact. `l9.binding/provider/mongodb@1` is admitted, and no lowering used it | Repaired for a declared store ([ADR-0049](../../adr/0049-a-declared-store-in-mongodb.md)). The adapter of l9-state does more than such a store, and stays bound source |

## Transfer to Advertising-Bot

Its source is unchanged in every run: `compile.sh` of the product, with the compiler before and after.

| Run | Store of 0.27.0 | Store of ADR-0048 |
| --- | --- | --- |
| Its 124 cases and 56 witnesses on ports in memory | all pass | all pass |
| The witnesses with the ledger and the sign-in on PostgreSQL 16 beside the ports in memory | 135,708 calls answered alike | the same number, alike |
| The same, and the connection dies after every third COMMIT took effect | **53 of 56 witnesses fail**: the ledger has no answer where the port in memory has one | **none fails**, 135,708 calls answered alike |
| Digest of the database schema of the ledger | `DIGEST` of `ledger_store.py` | the same, so a ledger that holds data still starts |

What moved from a person to the compiler: after a lost answer the service said `unknown`, and somebody had to call its reconciling
operation. Now the answer is the true one. The primitive came from l9-state (G6), and nothing in it names a product. Three other primitives
of ADR-0048 are there for the product to declare. They are not used in its source, so they are not counted as a transfer.
