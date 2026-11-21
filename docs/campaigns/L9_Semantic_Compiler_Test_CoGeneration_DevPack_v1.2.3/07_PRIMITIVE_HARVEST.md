# 07 | Test primitive donor harvest and integration contract

## Read-only donor census

The Dropbox archive at `/Downloads (DBOX)/8-16-26/8-4-26/Perplexity Nuclear Code Harvest/` contains eight old implementation packs (verified directory list), including:

- `l9-primitives.tar.gz` (40,295 bytes): hermeticity, determinism, isolated environment, filesystem and contract mechanics.
- `l9-platform-primitives.zip` (63,698 bytes): adversarial corpus, contract matrix, evaluation/replay, evidence mechanisms.
- `l9-testkit.tar.gz` (26,806 bytes): overlapping alternate prototype, expressly not validated as current.
- `l9-assurance-platform.zip` (56,632 bytes): broader eval, red-team and policy machinery, not a compiler dependency by default.
- Additional `l9-governance-completeness.zip`, `l9-cicd-platform.zip`, `l9-frontier-trust-layer.zip` and `l9-cicd-platform 2.zip` should not be imported merely because present.

Research documents used: `/Downloads (DBOX)/Fixture Compilation.md`, `/Downloads (DBOX)/Primitives Dive.md`, `/Downloads (DBOX)/l9-testing-primitives.md`, `/Downloads (DBOX)/9-16-26/l9-testkit.md`, `/Downloads (DBOX)/UnPack - NEW/Quantum-L9:l9-testkit/DEV PACK - l9-testkit REPO.md`. These are historical donor context, **not admitted semantics**. See `donors/SOURCE_INDEX.yaml`.

## Avoid a TypeScript dependency trap

The donor testkit is TS/Node, but `l9-semantic-compiler-engine` and its `pytest/v2` rendering target are Python. Reuse **behavioral algorithms and data-independent mechanics** if missing in the current Python owner. Do not drag a Node package into the Python compiler or invent `l9-testkit` as an installed external dependency. GitHub returned 404 for `Quantum-L9/l9-testkit` in the connected account; treat availability as Unknown.

## Primitive relevance matrix

| Primitive | Expected value for compiler | Reuse decision | Owner |
|---|---|---|---|
| Frozen clock | replay and time-bound contract cases | First check existing product harness/runner controls | Harness/test support, not compiler law |
| Seeded randomness | stable vector generation, controlled property cases | Useful only for cases with source-defined lawful transforms | Test mechanics; seed pinned in artifact |
| Environment sandbox | no ambient credentials or locale | Existing conformance runner already isolates; compare before importing | Runner/Harness |
| Temp workspace / repository fixture | byte-diff and no-stale-output probes | Reuse existing test fixtures and tmp_path patterns | Compiler tests |
| Contract validation | producer/consumer schema and shape assertions | Existing fixture and conformance validators first | Compiler / Conformance |
| Typed CLI runner | partial/birth-ready exit status, clean build | Prefer current CLI tests, not another runner | Compiler tests |
| Ephemeral loopback server | Gate handler/runtime smoke without network dependency | Only if test target requires it | Product harness |
| Adversarial corpus | invalid binding, wrong digest, forged law, tenant mismatch | Harvest case ideas into fixture vectors, not duplicate authority | Product semantic sources |
| Mutation testing | ensure cases reject deliberately broken code | Bounded target samples, not expensive always-on full mutation suite | Compiler acceptance |
| Eval graders | probabilistic extraction quality | Not required for deterministic compiled contract suite | External evaluation owner |
| CI workflows / release gates | validation transport | Already owned by CI Core; never copy donor workflow | Core |
| Policy/SARIF/evidence frameworks | release interpretation | Existing current system already owns; not compiler | CI/Assurance |

## Donor admission procedure (minimal)

For each proposed primitive: (1) identify observed compiler need; (2) inspect exact donor source and tests; (3) check current owner implementation; (4) write a known-bad/current-missing witness; (5) choose reuse/port/defer; (6) implement only missing mechanics at authorized owner; (7) run positive+negative and portability tests; (8) record origin, license and incompatibilities. A code snippet in the Dropbox archive is not independently proven correct or licensed for redistribution merely because it is readable.

## What not to harvest

Do not birth the old l9-testing-platform, recreate `gha-workflows`, introduce a second conformance runner, duplicate CI Core's policy, reintroduce archived authority, import a TS SDK for a Python-only test, or force a complete hermeticity framework as a blocker to the first end-to-end generated suite.

## High-value first donor pattern

**Fixture Compilation.md** describes exactly the missing law→fixture→executable conformance mapping, including positive/negative/boundary/replay/collision/substitution/mutation/metamorphic operators. The current compiler already owns FixtureIR and pytest binding; harvest the **derivation operator model** only. Do not recreate its suggested extra file tree unless current code cannot host each obligation.
