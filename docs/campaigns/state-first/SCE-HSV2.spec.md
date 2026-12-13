Brief-Kind: builder

# B13 SCE-HSV2: activate harness-surface v2 `data_files` against admitted v3.55.0 and execute State conformance

Admitted v3.55.0 (.github 88f6f96c2c1d7b61d7be3ede05df603f2174110b, ADR-046) admits `l9.schema/harness-surface@2` (`semantics/harness_surface_v2.schema.yaml`, .github#306). ADR-046:71 records that the compiler does not consume `data_files`, and ADR-046:94 sets the obligation: "Consume harness data files and execute State conformance". Existing evidence is in the compiler repo: `docs/evidence/g1d-state-harness-data-files/` and `docs/evidence/realization-fidelity-w4/STATE/g1c/`.

## SPEC
Spec file: `docs/campaigns/state-first/SCE-HSV2.spec.md` in l9-semantic-compiler-engine. Commit this brief verbatim as that file.
- First, find any existing harness-surface v2 / data_files support (a branch, PR or gated code: search the compiler for `harness_surface_v2` and `data_files`, and check the g1d evidence's compiler revision 6f82406). REUSE it. Write new code only where the existing code is proven absent, and cite file:line.
- The compiler reads `data_files` from a harness-surface v2 document validated against the ADMITTED schema bytes vendored by lane B12, and realizes those files into the product harness. Harness v1 stays supported.
- Run against l9-state main, the compiler's product-build / birth-closure path executes State's conformance harness with its data files present. Record the receipt (compiler head, State head, command, result) in `docs/evidence/state-first/SCE-HSV2.md`. Name every remaining refusal exactly; refusals owned by other lanes are G1 provenance (CNV-17, FND-L2) and fixture-ir@2 (B9).
- Targeted tests cover v1 and v2 harness documents, plus a negative case where a data_file is undeclared or has a mismatched digest. CI is green at the live head.

## SEQUENCING
Your base is lane B12 (SCE-REPIN, which vendors admitted v3.55.0). Start the investigation now. When B12 reports its PR, branch from B12's head and publish with `PR_STACK=auto PR_REMEDIATE=0 make pr`. If B12 has merged by then, branch from fresh origin/main instead. Do not touch fixture-ir PRs #168/#169.

## WRITE PATHS
- The compiler's harness consumption code and its tests.
- `docs/evidence/state-first/SCE-HSV2.md`, `docs/campaigns/state-first/SCE-HSV2.spec.md`, and one Unreleased `CHANGELOG.md` entry.
- No pin or lock changes (B12 owns those), no .github edits, no l9-state edits. Any State-side need is a CTO-QUESTION.

## PUBLISH
Publish with `PR_STACK=auto PR_REMEDIATE=0 make pr` (WS = the compiler checkout), stacked on B12's head as SEQUENCING describes, or with plain `PR_REMEDIATE=0 make pr` if B12 has already merged. Report `CTO-STATUS: ready-to-merge <repo>#<n> <head>` when the PR is ready. Never merge.

## OPERATOR MANDATE
Architecture is frozen. This activates admitted, existing semantics; it adds no new feature. Never weaken a test. Never hand-write a manifest, receipt or digest.
