# SCE-BEHAVIORAL-REALIZATION-01: closing record

**No planned node was compiled, born, deployed or modified.** The Communication, AgentOS, Context, Evidence,
Ingest, Memory, Reasoning Plane and Planner packs were at most read. Every product built here is an existing
regression specimen or a synthetic witness.

**Nothing here is admitted.** The three Foundation subjects are candidates. The compiler reads them only under
an exact pending-admission gate and labels what it builds from them.

**Status (2026-12-23):** the implementation is complete, published and independently verified. The campaign is
not finished: the admission decisions, the merges and the release are the operator's, and the pull request that
activates the admitted texts can only follow them. See "Needs the operator".

## Pull requests

Merge order, compiler: #226, #228, #229, #230, #231, #232, #236, then the six below. #226, #228 to #232 and
#236 belong to other campaigns.

| Lane | Pull request | Head | Base | Record |
|---|---|---|---|---|
| C1 authority | compiler #233 | `36e32f35` | #236 | [C1.md](C1.md), ADR-0015 |
| C2 laws stage | #234 | `83abde72` | #233 | [C2.md](C2.md), ADR-0016 |
| C3 obligations and providers | #235 | `edcbaad8` | #234 | [C3.md](C3.md), ADR-0017 |
| C4 enforcing schemas | #237 | `1ea033fb` | #235 | [C4.md](C4.md), ADR-0018 |
| C5 Node behavior | #238 | `2f236998` | #237 | [C5.md](C5.md), ADR-0019 |
| C6 Dependency behavior | #240 | `a2edcc16` | #238 | [C6.md](C6.md), ADR-0020 |
| v3.65.0 candidate | .github #450 | `5347f608` | #444 | .github ADR-055 |
| v3.66.0 candidate | .github #451 | `568a5a8b` | #450 | .github ADR-056 |
| v3.67.0 candidate | .github #452 | `0c56882d` | #451 | .github ADR-057 |

## Authority coordinates

| Item | Coordinate |
|---|---|
| Admitted Foundation the compiler pins | v3.62.0, `218057b0` |
| Compiler base | #236 at `d1c3ce8d`; `main` is at `d2488487`, release v0.23.0 |
| v3.65.0 candidate | `semantics` tree `8daeced6`, digest `sha256:c7831404…` |
| v3.66.0 candidate | `semantics` tree `c8d97b87`, digest `sha256:3334fc4a…` |
| v3.67.0 candidate | `semantics` tree `252cfa28`, digest `sha256:5b1251cc…` |

The candidate digests are measured on today's queue. They change when #443, #445, #437 or #444 lands, and must
be measured again before any admission line is written.

The compiler is bound to older texts of the candidates than the pull requests now carry, because copying
unadmitted files into its fixtures waits for the operator's answer:

| Lane | Text it is bound to |
|---|---|
| C3 | .github `c09ef231` |
| C4 | .github `a1d3a1c1` |
| C5, C6 | .github `9eb30b9d` (fixture) |

Against the current texts these lanes refuse. That is the intended failure, not a defect.

## What the compiler can do now

| Capability | Before | Gate |
|---|---|---|
| Stage verdicts take part in a build | The lock named no stage catalog, so every stage was `unknown` | none |
| A provider that is incompatible keeps a product unresolved | The evaluator was never given inputs | candidate inputs |
| Pattern obligations reach the build | The admitted schema had no producer | roles are candidate |
| The laws stage reads admitted law meanings | Three of six query kinds were inverted | stays `unknown` until four solver capabilities are qualified |
| A JSON Schema that enforces its contract | Constraints were kept in a comment field and any object was accepted | candidate |
| Behavior code for a Node action from its contract | Hand-written code or a refusal | candidate |
| Behavior code for a Dependency surface from its contract | Hand-written code | candidate |

## Activated, not built

The stage profile and solver catalog, the port-obligation schema (admitted since v3.55.0), the provider
evaluator, LawIR and its SAT binding (admitted in v3.62.0), `behavior_contract_ref` and the three dispositions
of ImplementationIR v2, the candidate gate, and the replay pins.

## Added, and why

The seven change-control answers for each addition are in the lane records and in ADR-055 to ADR-057.

| Addition | What was lost without it |
|---|---|
| `l9.structural-requirements-ir/v1` schema | The name was admitted without a schema, so no constraint could be stated |
| `json-schema-2020-12@2` | @1 cannot state which keyword enforces what; it keeps its bytes |
| Provider and role fields in the topology | Three of the evaluator's six inputs had no place in a product |
| `behavior-contract@1` | No admitted form for guards, one atomic unit, unknown outcomes and reconciliation |
| `python-behavior@1`, `python-gate-node@2` | No rule for which code a contract determines |
| `implementation-ir@3`, `python-dependency-package@2` | A Dependency has no actions, so nothing could name a contract |

**Workstream E added no primitive.** Nine concerns are expressed with the behavior contract, each with a
witness, in the table "Stateful and external concerns" of ADR-057. An external effect is never inside an atomic unit.

**Considered and left out:** set filtering and sorting, counting over lists, time comparison, and a provider
orchestration layer.

## Evidence

Two agents that wrote no implementation judged the lanes from the contract texts and their own tests.

| Verifier | Subject | Verdict |
|---|---|---|
| 2 | C1 to C4, at `61087624`, then the late fixes at `b6511ecd`, `6ca1413f` and `da86d2d1` | Holds against the texts the lanes are bound to. 155 own tests, later extended; 1,115 of 1,115 planted lowering defects caught; 1,677 malformed and 1,500 well-formed topologies; no well-formed one newly refused |
| 1 | C5 and C6, at `e7a48f8e` and `b6511ecd`, compared with `32ae2000` | Accepted. 372 own tests; 1,966 contract documents lower to the same bytes; 180 default commands unchanged; no well-formed document newly refused beyond the groups C6.md announces |

**What no verifier reviewed.** Two small commits answer their last findings: `edcbaad8` (the repeated-key check) and
`a2edcc16` (`false`, `0` and an empty action id). The author of the fixes ran the verifiers' own tests and
reproductions on them: 166 tests pass, and both reproductions now give a typed refusal.

Verifier 2 could not run 16 of the lanes' tests because its copy had no Git repository. The seven modules that
hold them pass in the real checkout (93 tests).

**Open points they found**

| Point | State |
|---|---|
| C4: the self-check of a very wide schema stops early (seen at 600 string fields) and can miss a dropped `required` | Stated limit; the receipt says `INCOMPLETE` |
| C3: a port or adapter without its ref is refused, but no code names the cause and Stage 11 reads `pass` | Fix prepared; waits for the candidate texts |
| C3 to C6 against the current candidate texts | Fixes prepared where known; wait for the candidate texts |

| Check | Result |
|---|---|
| C1 to C5 on the final base (`36f13d6`) | 5109 passed, 14 skipped, 1 xfailed |
| C1 to C6 (`30a4d52`, 187 modules) | 6579 passed, 6 skipped, 1 xfailed |
| Computed closure and five loader modules, same commit | 335 passed |
| The 68 modules that build a product, after the last provider fixes (`6ca1413f`) | 3336 passed, 3 skipped |
| The 18 modules that own the last change (`a2edcc16`) | 1105 passed, 3 skipped |
| Stage store index | 13 passed |
| Existing State specimen and a synthetic package, laid out as repositories: `setup`, `validate`, `check`, `test` with l9-ci-core `71d1bf91` | both pass |
| Default builds against `d1c3ce8d` | 180 commands, 1,212 files: no difference except the announced `stage_qualification` block |
| Every schema field in every allowed shape against `d1c3ce8d` | 1,149 Node and 1,262 Dependency documents; the differences are listed in C6.md |
| Historical replay | the prior pins reproduce their builds; evidence in C1.md |
| l9-conformance `main` on a generated Node | 3 of 3 cases pass; a deliberately wrong contract fails |
| l9-conformance #38 (open) on a generated Dependency | 5 of 5 cases pass; overall verdict `unresolved` |
| Real Gate SDK 1.3.4 | both generated Nodes pass |
| Foundation validator on the three candidates | exit 0; 86, 87 and 88 PASS |

**Not run:** the full compiler suite as one run, which the local gate leaves to CI (the modules above were run in
batches, at the commits named), and l9-harness and l9-assurance on generated products. GitHub's checks on these
pull requests do not run the tests.

## Release

Not prepared, and it cannot be yet. A version restamp is measured on `main` (docs/release/v0.23.0/VERSION-RESTAMP.md),
and none of these pull requests is merged. The operator has not decided how the work is split. The proposal is:

| Release | Content |
|---|---|
| v0.24.0 | The seven pull requests of the other campaigns, C1 (#233), and the pin move to v3.64.0 once it is admitted |
| v0.25.0 | C2 to C6, with the candidate gates |

After the merge, each release needs its notes, a changelog section, a version-only restamp, and two identical
builds. The dispatch needs the Founder's separate authorization.

No release was dispatched, nothing was merged, and no admission line was written.

## Needs the operator

1. Decide #443 and #445, name an owner for #437, and decide the amended #444. Then #450, #451 and #452 are
   measured again and their exact admission lines can be supplied.
2. Decide two points of #451 before its admission: whether a registered provider in `providers.prohibited` refuses
   the build, and whether that list may also hold roles.
3. Allow or refuse the copy of the candidate texts into the compiler's fixtures. Until then C3 to C6 stay bound
   to the older texts.
4. Merge the compiler stack in the order above, and decide the release split.
5. After admission: a pull request that moves the pin and removes the gates.
6. Allow or refuse a formatting run over two files of a verifier. The verifiers' tests are on local branches only
   and are not part of these pull requests.

## Owned elsewhere

| Item | Owner |
|---|---|
| Qualification of the four solver capabilities, and the field names that would record it | Quantum-L9/.github |
| A product field for law documents; the grammar of a law's source locator | Quantum-L9/.github |
| A durable refusal and `no_receipt_without_committed_state` | Quantum-L9/.github |
| The grammar of an action name: capitals and non-ASCII letters build but the Gate SDK cannot carry them | Quantum-L9/.github, Gate_SDK |
| The SDK does not say whether a caller named an actor or a tenant; a caller that names no tenant acts as tenant `default`. It also records the hop as `completed` for an unknown or unavailable outcome | Gate_SDK |
| No context field for the packet id or for an authorization, so no contract can use them | Quantum-L9/.github |
| Which source fields an operator "needs"; D2-EVAL-09 and D2-EVAL-10; a "not applicable" stage result | Quantum-L9/.github |
| A provider named in `providers.prohibited` leaves the entry unresolved (`provider_not_permitted`); it does not refuse the build. Whether it should is a change to the v3.66.0 candidate, best made before its admission | operator, Quantum-L9/.github |
| `providers.prohibited` also holds role texts such as `provider_becomes_semantic_owner`: in the Foundation's own positive fixture and in all 12 committed topologies. So a ban on an unregistered name gives no verdict; the record lists it under `unregistered_names`. Whether the list may hold roles needs a sentence in the v3.66.0 candidate | operator, Quantum-L9/.github |
| Without the candidate gate a topology that states a key twice still keeps the last value in silence | compiler, owner of the shared loader |
| Workflow pass bodies are not discharged by a behavior contract | Quantum-L9/.github |
| A candidate build is reported as birth-passable | l9-conformance; l9-repo-template should refuse it |
| `fixture-ir@3` with an idempotency key; #38 | l9-conformance |
| State and Cog rules are still candidates; most Cog rules are set-valued and stay bound | l9-state, COG-SEMANTIC-REBIRTH-01 |
| Whether pattern obligations belong in `implementation-residuals.yaml` (the files that would move are listed in C3.md) | operator |
| The frozen schema interpreter accepts a digest with a line feed after it | compiler, owner of the freeze |
| Null in `ports`, `interfaces`, `providers`, `state` or `build` is refused by name, although the schema admits it for an optional section; the base crashed on it | compiler |
| The architecture documents call an inline `hard_constraints` entry "not declared", as at the base | compiler |
| Eight `pattern:` strings in carried schemas that end in `$` | compiler |
