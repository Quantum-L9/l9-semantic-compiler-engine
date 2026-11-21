# 13 · Verification plan

## 13.1 Five layers

| Layer | Question | Command | Evidence |
|---|---|---|---|
| L1 unit | did the changed pass do what its docstring says? | `python -m pytest -q tests/test_<module>.py` | pytest summary |
| L2 integration | do stages compose on the subject? | `python tools/execute_subject.py --subject … --out …` | execution receipt |
| L3 measurement | what are D1, D2, D3? | `python tools/law_coverage_report.py …` and `python tools/displacement_probe.py measure …` | `coverage.yaml`, `displacement.json` |
| L4 falsification | do the negative cases actually fail? | `python tools/execute_subject.py --inject … --expect-refusal …` | refusal receipt |
| L5 integrity | is the pack internally consistent? | `python scripts/validate_pack.py` | PASS line with counts |

No layer substitutes for another. A green L1 with no L2 is a unit-tested idea; an L3 number without L4 is an untested instrument.

## 13.2 Acceptance-case execution rule

`acceptance/ACCEPTANCE_CASES.yaml` holds 83 cases, each with `expected_good`, `bad_mutation` and `expected_falsification`. All are `not_run` in this pack. A case becomes `pass` only when a named command has been run and its output is attached to the closeout. There is no partial credit and no inferred pass: a case that cannot be run stays `not_run` and is listed as such at closeout.

## 13.3 The D-series cases

Eight cases were added in v1.1.0 to make the intent falsifiable: `D-001` through `D-008`. They cover, in order: D1 accounting completeness; D1 assertion coverage floor; D2 with untraceable padding present; D3 with an empty mutant set; D3 with an import-error mutant; a disposition with an empty search record; a receipt whose gate says false while every obligation is unresolved; and a metric computed by code under test. Each has a bad mutation that must be refused, not merely noticed.

## 13.4 Reproducing the baseline

Any reviewer can recompute §2.2's numbers without trusting this pack:

```python
import collections, yaml

d = yaml.safe_load(
    open(
        "tests/specimens/l9-state-711da68/fixtures/conformance/STATE_FIXTURE_CASES.yaml"
    )
)
laws = {x["law_ref"]: x for x in d["law_index"]}
asserted = collections.Counter()
for c in d["fixture_cases"]:
    for a in c.get("expect", {}).get("assertions", []):
        asserted[a.get("law_ref")] += 1
ex = [r for r, x in laws.items() if x["verification_class"] == "fixture_replay"]
print(len(laws), collections.Counter(x["verification_class"] for x in laws.values()))
print(
    len(d["fixture_cases"]),
    collections.Counter(c.get("disposition") for c in d["fixture_cases"]),
)
print(
    sum(1 for r in ex if asserted[r]),
    "/",
    len(ex),
    "uncovered:",
    [r for r in ex if not asserted[r]],
)
```

Expected: `31 Counter({'fixture_replay': 27, 'static_inspection': 3, 'external_runtime_evidence': 1})`, `74 Counter({'executable': 73, 'unresolved': 1})`, `22 / 27` with the five named laws. `TASK-001` turns this snippet into `tools/law_coverage_report.py` with the same arithmetic and an `--assert` mode, so the baseline becomes a check rather than a paragraph.

## 13.5 What each gate must show

**G0.** Baseline reproduced; specimen tree digest unchanged across a full measurement run; mutant declaration digest stable across two runs.

**G1.** `suite_test_functions == suite_test_functions_traced`; every `case_id` resolves; assertion table non-empty for every executable case that has assertions today.

**G2.** `d1_accounted = 1.0`, `d1_asserted ≥ 0.889`, `d2 = 1.0`, `d3 ≥ 0.50` and `d3` not null. The five law dispositions are either assertions or reasons, each with an owner.

**G3.** Four refusal paths exercised: absent receipt, absent field, false field, digest mismatch. Readback mismatch exercised by truncating a written file in a test.

**G4.** Ambiguity refusal exercised with two matching paths. Topology contains both clauses once, neither new clause contains an `SC-` token, and `invariant_refs` is unchanged at its 28 existing entries.

**G5.** One PR, required checks green, description states the ceiling and links the receipt; no merge.

## 13.6 Evidence hygiene

Receipts and metric records are committed under `docs/evidence/{execution,closure,displacement}/`; `.l9/` is gitignored and never holds campaign evidence. The PR description and closeout cite each committed file with its SHA-256. A receipt that exists only in a terminal scrollback is not evidence. Every number in the closeout carries the command that produced it and the digest of the artifact it was computed from.

## v1.2.0 mandatory negative tests

Require a negative test that proves a build can emit node+suite before any runner receipt; a negative test that disallows source resolution from path when `coordinate` is missing; a positive/negative birth-gate receipt test AFTER independent execution; a test that generated code cannot define test oracles; and a mutation score computed only over source-preserving declared mutants. A successful pack validator is not a substitute for these runtime checks.

## PE-local publication boundary

Program Execution Task Card authority does not allow `push` or `pull_request`. W5 tests a local committed handoff, including digests and source inventory. A real open PR and required CI results may be verified only after the same authorized CTO invokes the current Cursor-Governance publication procedure separately. A Program Execution gate cannot certify an unperformed PR action.
