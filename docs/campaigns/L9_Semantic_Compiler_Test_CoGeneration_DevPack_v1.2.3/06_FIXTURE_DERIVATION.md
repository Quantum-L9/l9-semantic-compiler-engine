# 06 · Fixture derivation, identity and reference resolution

## 6.1 What a derivation is

A derivation takes one declared law and produces zero or more executable cases, each with assertions bound to that law. It reads three things and only three: the law's `statement`, its `verification_class`, and the product's declared interface surface (actions, request and result contracts, harness controls and observations). It does not read the implementation, the generated code, or any previous test outcome.

The output of a derivation is either a case with assertions, or a typed refusal naming why no assertion is derivable. Silence is not an output.

## 6.2 Derivation operators

The operator matrix is `contracts/DERIVATION_MATRIX.yaml`. Each operator declares the law shapes it accepts, the interface facts it requires, and the assertion forms it can emit. An operator that cannot be applied must return a refusal with `reason_code` from the closed set:

| Reason code | Meaning | Owner of resolution |
|---|---|---|
| `no_observable_surface` | the law constrains a property the declared interface cannot observe | product semantic owner |
| `verification_class_mismatch` | the law is declared `fixture_replay` but is architectural or deferral-only | product semantic owner |
| `requires_external_runtime` | the law can only be shown by evidence outside the suite | product semantic owner |
| `ambiguous_statement` | the statement admits more than one assertion without a decision | product semantic owner |
| `operator_not_implemented` | a known shape has no operator yet | compiler owner (this campaign) |

The last code is the only one the campaign may use about itself. The first four are findings about the subject and are reported, never absorbed.

## 6.3 The five uncovered laws, named

At the pin, five executable laws carry no assertion: `STATE-ATOMIC-001`, `STATE-GATE-001`, `STATE-EVENT-OPT-001`, `STATE-OUTCOME-003`, `STATE-AMBIGUITY-001`. The campaign's obligation splits three ways.

`STATE-ATOMIC-001` (atomic commit of projection, revision, event and receipt) is plausibly derivable from co-presence observations after a create: a case that reads revision, event stream and receipt and asserts that all three exist and agree. Candidate operator: `co_presence_after_mutation`.

`STATE-OUTCOME-003` (a terminal OperationKey is never re-evaluated) is plausibly derivable: replay the same `operation_id` and assert the second outcome is identical and carries no new revision. Candidate operator: `idempotent_replay_identity`.

`STATE-GATE-001`, `STATE-EVENT-OPT-001` and `STATE-AMBIGUITY-001` describe architectural mediation, a deferral decision and a stop condition. Their `verification_class: fixture_replay` is questionable. The campaign must record `verification_class_mismatch` with the statement and the searched surface, and report it to the subject's owner. It must not invent an assertion to make D1 look better, and it must not reclassify the subject's law, because the subject is read-only.

This is the honest shape of the result: two laws gain assertions, three gain a finding. D1_asserted moves from 22 to 24, D1_accounted from 22 to 27, and the three findings are a deliverable rather than a blemish.

## 6.4 Derivation identity (C-05)

A derived fixture without a derivation identity cannot be reproduced or invalidated. Every `fixture_ir` produced by the compiler carries:

```yaml
derivation_profile_ref: <urn or path of the profile used>
derivation_profile_digest: sha256:<digest of the profile bytes>
```

The profile declares operator versions, the interface surface digest, and the law-source digests. When any input digest changes, the derived fixture is stale and must be re-derived; the change effect is `fixture_stale`, and a stale fixture may not enter a birth closure. `TASK-006` implements the refusal `derivation_profile_unresolved` and the staleness check `derivation_profile_digest_mismatch`.

The profile is compiler-local. It is not a global schema, and it does not acquire a contract version.

## 6.5 Reference resolution (C-07): existing exact coordinate semantics

The source-backed premise was verified on the exact 711da68 State specimen: `repository-spec.yaml` already declares `coordinate` on the invariant catalog, fixture-case source and conformance harness surface. `src/l9_semantic_compiler/passes/declared_sources.py` resolves the exact coordinate against exactly one authoritative RepositorySpec entry; the current global ProductTopology resolution law requires this comparison and a raw-byte SHA-256 match. **No schema or upstream change is necessary to make existing fixture references resolve.**

TASK-012 therefore adds only tests that prove the current contract continues to hold:

1. Exact declared `coordinate` and matching raw digest resolve one confined regular file.
2. An absent coordinate or zero match refuses `product_file_ref_unresolved`.
3. Two declaring entries refuse `product_file_ref_ambiguous`.
4. An escaping path, symlink or digest mismatch refuses using the established typed diagnostics.
5. A filename that resembles the ref never substitutes for an exact coordinate. No basename/path fallback is permitted.

The earlier proposal to derive a fixture path by stripping the URN's last segment was based on a false absence claim and is explicitly **rejected**. The compiler must neither invent a new source coordinate nor grant a descriptive path semantic authority.

## 6.6 What the derivation must never do

It must not read the subject's source to decide an expected value. It must not accept a case whose assertions all cite a law that is absent from `law_index`. It must not drop a case silently because an operator failed: a failed operator produces a refusal record, and the refusal count appears in the coverage record next to the assertion count.

## v1.2.0 source resolution and authorship

Do not use path-only resolution from fixture names. All references must bind to one exact authoritative RepositorySpec `coordinate` and raw digest. Authored fixture cases do not count as autonomously originated law cases; generated pytest functions and independently derived assertions are separately measured.
