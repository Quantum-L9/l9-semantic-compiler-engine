# 00 · Intent and acceptance

## 0.1 The operator's sentence, decomposed

> Enable the compiler to compile tests from the spec alongside the code so the code can be tested correctly, eliminating the need for agents to write tests by hand.

Four claims hide in that sentence. Each is separately falsifiable, and the campaign fails if any one of them fails.

| Claim | What must be true | Where it is decided |
|---|---|---|
| **Compiled** | Tests are emitted by the compiler as part of the node build, not written afterwards by an agent | TASK-004, TASK-005 |
| **From the spec** | Every generated test traces to a declared law through a recorded derivation, and no expectation is read back from the implementation under test | TASK-006, TASK-009 |
| **Executable** | The emitted suite actually runs against the subject's real code and produces `pass`/`fail`/`error`/`unresolved` | TASK-003, TASK-004 |
| **Displacing** | For the subject, the count of pytest functions for the existing fixture cases that must still be hand-written is zero, and the generated suite still kills mutants | TASK-007, TASK-010 |

A green suite that satisfies the first three but not the fourth is the failure mode this pack exists to prevent: generated tests that assert what the code already does.

## 0.2 Why the compiler cannot be its own subject

The compiler's own `product-topology.yaml` declares no `law_index`, no `fixture_case_refs` and no `harness_surface_ref`; its own build reports conformance status `none_declared`. It is not a fixture-backed node, so it cannot demonstrate fixture-backed test generation on itself. Any plan that measures the capability on the compiler is measuring nothing.

The executable measurement subject is `tests/specimens/l9-state-711da68`: this vendored revision contains a digest-bound source archive, a driver factory and 31 laws / 74 authored fixture cases. The earlier `202a630` revision is a comparable law/fixture baseline, not the live execution tree. It is read-only. The campaign writes only the compiler, and only measurement and derivation code around that subject.

This decision has a cost, and the cost is recorded as an unknown rather than hidden: a single subject proves one product shape only. `UNK-005` owns future generalization and is deferred, not an activation blocker.

## 0.3 The three metrics

`contracts/DISPLACEMENT_METRIC.yaml` is the machine-readable form. This section is the argument.

**D1 — assertion coverage of executable law.** For each law with `verification_class: fixture_replay` in the subject's `law_index`, the compiled suite must contain at least one generated assertion whose `law_ref` is that law, or a typed disposition naming why no assertion is derivable. Two numbers are reported: `D1_accounted` (assertions plus dispositions over executable laws) and `D1_asserted` (assertions only). The first must reach 1.0; the second must reach at least 24/27 from a measured baseline of 22/27.

Dispositions are not an escape hatch. Each one carries `reason_code`, the law's statement, the interface surface that was searched, and the owner who must resolve it. `no_derivable_assertion` with an empty search record is a failure, not a disposition.

**D2 — displacement.** The fraction of *pytest functions for existing product-authored fixture cases* that no human or agent had to write. Formally, for the subject: `D2 = 1 − (handwritten_tests_required / executable_tests_required)`, where `executable_tests_required` is the number of executable fixture cases the suite must cover (73 today) and `handwritten_tests_required` is the number of those cases for which the compiler emitted no runnable test. Target and hard gate `D2 = 1.0`; there is no floor: any handwritten test required for a compiled product, node, component or compiler output fails the campaign. The receipt must also record `suite_test_functions` and `suite_test_functions_traced`, so that a suite padded with untraceable tests cannot inflate the ratio.

**D3 — falsification.** Mutation score of the generated suite alone, with hand-written tests excluded, over a declared deterministic mutant set applied to the subject's extracted source. `D3 = killed / (killed + survived)`, with `error` counted separately and never as a kill. Floor `0.50`, and `D3 > 0` is a hard gate: a suite that is fully generated and kills nothing scores D2 = 1.0 and fails the campaign.

The three metrics are deliberately adversarial to each other. D1 can be gamed by dispositions; D2 by untraceable padding; D3 by a suite that only exercises trivial paths. No single number is allowed to certify the campaign.

## 0.4 What would prove the campaign failed

These are the intent-level falsifiers. They outrank any passing test.

1. The suite is generated but never executed, so "executable" is a file extension rather than an observation.
2. Every law is "accounted for" by a disposition with no search record.
3. The generated assertions are derived from the subject's implementation rather than from law statements and the declared interface surface.
4. D3 is zero, or the mutant set is chosen after seeing which mutants die.
5. The measurement runs on a subject the campaign itself authored, so the compiler is grading its own homework.
6. The receipt reports a metric the closeout cannot recompute from the committed artifacts.

## 0.5 Intent acceptance review

At closeout the operator reads one receipt and answers three questions. The pack requires the answers in `delivery/CLOSEOUT_TEMPLATE.md`.

| Question | Evidence that must exist |
|---|---|
| Did the compiler emit the tests, or did someone write them? | `suite_test_functions_traced` equals `suite_test_functions`; every test carries a `case_id` present in the fixture IR |
| Do the tests run against real code? | Conformance receipt with per-case verdicts and a non-zero executed count, produced by `l9_conformance.runner.run_closure` from `Quantum-L9/l9-conformance@b9d8153`, invoked by `tools/execute_subject.py` in the rehearsal venv, on the extracted subject |
| Would an agent still need to write tests here? | D2 receipt with `handwritten_tests_required = 0`, plus the named list of laws that still need human judgement (the dispositions) |

If any answer is "we believe so" rather than a path to a committed artifact, the campaign is `NOT_CONVERGED` regardless of test status.

## v1.2.0 measurement precision

D2=1.0 measures that the compiler emitted executable PYTEST FUNCTIONS for all 73 already product-authored executable fixture cases; it does not prove that nobody authored fixture scenarios. Novel law-derived assertion coverage must be source-traceable and D3 must discriminate broken code. The compiled node and suite are produced before any independent runner receipt; post-run birth_gate is verified separately.
