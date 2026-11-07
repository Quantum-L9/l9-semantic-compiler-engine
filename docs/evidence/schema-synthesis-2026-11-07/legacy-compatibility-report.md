# Legacy producer and consumer compatibility experiment

**Result: unsafe to enable or register the proposed v2 candidate format.** These are isolated local test fixtures, not admitted authority, a release, or a production acceptance result.

## Executables and inputs

- Real legacy compiler checkout `943db9a462d35ba66771a700ece77c746295f591` and installed `l9-semantic-compiler` from the pinned QA environment.
- Real legacy consumer checkout `8e4b352a0849ad6b04cda61ea9aa41f6fb1523a2`; its actual bundle driver and independent Architecture Intelligence verifier were invoked.
- Untouched baseline authority `020a94bea86e7c5c5e4107da7014ec259508f397`. Modified authority revisions were local hypothetical descendants only. Scripts, exact commands, stdout, stderr and process exit codes are in this directory.

## Direct legacy-format probes

1. Registering a `canonical: false` candidate projection or composition schema in the local legacy manifest was rejected during the actual old coordinate command; each exited **2**. This tests those specific candidate documents, not every possible mutation.
2. A local candidate-like descriptor with no v1 `properties.schema.const` marker was not located by the legacy schema resolver. The actual legacy producer/driver returned **3**, with its payload-schema criterion unresolved; the independent consumer rejected its non-passing projection receipt. These checks do not establish universal compatibility.
3. The legacy consumer rejected the tested candidate schema as a projection envelope, a v2-style envelope, and a v2-style receipt because the expected legacy envelope/receipt constants did not match. These are specific negative controls, not proof that all v2 content is rejected.

## Legacy-marker collision

In hypothetical local commit `c8c155145073d4699847ca5f2ca0e8ad8e5471cf`, a **different, mutated canonical-looking** v2-like descriptor carried the legacy v1 schema-const marker. The old resolver found it. The real old producer returned **0** and marked its payload-schema criterion **pass**, although the payload lacked the required field declared by the v2-like shape. This shows the old interpreter did not enforce that proposed v2 constraint.

The real old bundle driver produced that fixture bundle and its actual `--check` replay returned **0**. The independently invoked old consumer reported `BUNDLE_VERIFIED` in **candidate mode**, returned **5**, and explicitly reported `consumer_authoritative: false`. This is not admitted-mode acceptance, authoritative qualification, validation of v2 constraints, or evidence that a genuine untouched v2 candidate is accepted. It demonstrates a concrete masquerade/under-validation hazard under the supplied hypothetical authority revision.

An independently pinned legacy consumer rejecting the changed authority in admitted mode has **not** been demonstrated in this experiment. A reviewed external protocol/capability boundary and real old/new producer and consumer negative replay, including legacy-marker masquerades, are required before any v2 integration or registration. A version label alone is insufficient. The old producer, consumer, and original authority working trees were verified unchanged by the experiment.
