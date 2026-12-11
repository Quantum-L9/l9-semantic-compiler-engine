Brief-Kind: builder

# B12 SCE-REPIN: activate admitted v3.55.0 in the compiler (575ed15 → 88f6f96)

The master has relayed FOUNDATION ADMISSION COMPLETE, a binding operator decision. Quantum-L9/.github main is f45e1d3407ef0a21f407f4eb82ccff349b70a17a; v3.55.0 was admitted via #349 at 88f6f96c2c1d7b61d7be3ede05df603f2174110b, approved semantics tree 4ab86c409d815ff912b5c2d5ceb8bea290281dd2. The governing record is ADR-046 at .github main: `docs/adr/ADR-046-admission-of-v3.55.0-cumulative-successor-and-f-hist-01-identities.md`. Its activation prerequisites are lines 79-83 and its obligations lines 89-94.

## SPEC
Spec file: `docs/campaigns/state-first/SCE-REPIN.spec.md` in l9-semantic-compiler-engine. Commit this brief verbatim as that file.
- `_CANONICAL_AUTHORITY_REVISION` (`src/l9_semantic_compiler/product/compiler.py:155`) becomes 88f6f96c2c1d7b61d7be3ede05df603f2174110b.
- `semantics.lock.yaml` moves from `assumed_admitted_bundle` to admitted v3.55.0, and every consumed catalog is re-vendored byte-exact from 88f6f96. Digests are computed by the compiler's own code, never by hand.
- The compiler copy of `workflow_spec` is reconciled to the admitted bytes (ADR-046:81): compiler #157 / f590ab3 removed `calculus_ref` from `required`, and admitted `semantics/workflow_spec.schema.yaml` (sha256 547e6e3b…) keeps it required. The compiler adapts to the admitted schema, never the reverse (operator ruling SCEREL-D1: "an admitted .github schema outranks a compiler-side relaxation").
- The two workflow bindings (ADR-046:73, 82, .github#323) stop being "assumed through a local patch" and bind the admitted bytes. If #323 is not resolved in admitted v3.55.0, record that with evidence and keep it as a typed, owned Unknown. Do not patch it.
- 575ed15 becomes a historical replay. Follow the precedent of compiler PR #88 (11bc428) and the lane shape in `docs/campaigns/SCE-REL/AUTHORITY-REPIN.spec.md` (catalog census, byte-exact re-vendoring, replays, field-diff proof, wheel proof). Substitute 88f6f96 for its 067fb47b target.
- Pending-admission gates whose subject v3.55.0 now admits are listed in a census table (gate, bound candidate sha, admitted yes/no). They are activated only where ADR-046 states the subject is admitted. Do not activate fixture-ir@2 / #346 (not admitted) or anything that is not admitted.
- The evidence file `docs/evidence/state-first/SCE-REPIN.md` cites, by line, every ADR-046 line this PR closes and every line it leaves open.
- Targeted tests are green: the new `tests/test_authority_pin_move_v3_55.py` (mirroring the v3.47 test), test_product, test_seeds, test_implementation, test_acceptance_l9_state, test_rehearse_product. CI is green at the live head.

Behaviour change beyond literals, re-vendored bytes and the workflow_spec reconcile is OUT of scope. If a re-vendored catalog breaks a behaviour, write CTO-QUESTION naming the catalog, the failing test and the minimal fix.

## WRITE PATHS
- The pin constant and pin tables in compiler.py.
- `authority/admitted/.github/**`, `authority/replay/**`, `semantics.lock.yaml`.
- The compiler's workflow_spec copy.
- `tests/**` (pin literals, regenerated objects, the new test), the `Repo.mk` fast-list line.
- `docs/evidence/state-first/SCE-REPIN.md`, `docs/campaigns/state-first/SCE-REPIN.spec.md`, and one Unreleased `CHANGELOG.md` entry.

Not in scope: harness-surface v2 data_files consumption (lane B13 stacks on you), fixture-ir@2 (B9 owns PRs #168/#169; do not touch them), version bump, release, and any .github edit.

## PUBLISH
Branch from fresh origin/main. Publish with `PR_REMEDIATE=0 make pr` (WS = the compiler checkout). Publish as soon as the repin is coherent, because B13 stacks on your head. Report `CTO-STATUS: published <pr> <head>` first, then `CTO-STATUS: ready-to-merge <repo>#<n> <head>`. Never merge.

## OPERATOR MANDATE
Architecture is frozen and there are no new features. Never weaken a test. Never hand-write a manifest, receipt or digest.
