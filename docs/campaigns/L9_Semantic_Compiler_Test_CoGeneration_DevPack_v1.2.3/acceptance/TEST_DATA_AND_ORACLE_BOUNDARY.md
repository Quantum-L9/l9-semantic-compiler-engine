# Acceptance fixture sourcing, product exemplar and independent oracle

## Content-to-Record is a source specimen, not a working SUT

`source-inputs/l9-content-to-record.semantic-spec.yaml` is an *exact copy* of the composite YAML attached to the chat. It states that the referenced product source was at historical revision `6a67471`, that the remote product repository did not exist at extraction, and that `unknowns[].blocks` are **proposed** mappings. It declares:

- inbound `GateCreate`, request contract `urn:l9:content-to-record:CreateRequest:1.0`;
- outbound `ContentPort`, `ExtractPort`, `RecordPort` with named contract refs;
- three provider adapter identities for email content, DeepSeek extraction, AccuLynx records;
- an 11-object declared runtime graph;
- external record mutation effects with specific no-blind-retry, tenant/source and ambiguity constraints;
- five material Unknowns including final conformance, provider capability, operational idempotency, candidate repo and profile status.

It does **not** embed all referenced domain contract bodies or real provider implementations. Thus it can drive tests of contract identity, source resolution refusal, port/adapter topology and properties stated explicitly in the YAML. It cannot by itself prove a complete operational CreateRequest parser, live destination-effect oracle or executable external conformance. An agent must not invent `create-request.yaml` fields beyond what the actual source establishes.

## Exact source-grounded Content-to-Record candidate tests

| Source section | What can be tested | What cannot be asserted |
|---|---|---|
| `ports` | one declared inbound action, three outbound provider-neutral ports, exact contract refs | vendor API behavior |
| `adapters.substitution` | replacing selected adapter does not change core port and Gate interface; ambiguity refused | external model equivalence |
| `runtime.objects` | 11 declared objects and exact constructor symbol consistency | live configuration correctness without runtime sources |
| `effects.fail_closed_conditions` | controlled tenant mismatch/source digest mismatch/unsupported media/no blind retry when harness provides the observation | real provider guarantee or exactly-once creation |
| `unknowns` | all five material Unknowns preserved with proposed classification separately marked | claiming those post-build questions proven |
| `domain_contracts` | five exact declared identities and source paths; references must resolve | missing contract's exact JSON Schema or required-field message |

## Independent generic synthetic node

Use a minimal counter-like semantic contract as the *second* specimen. Example law: a verified `increment` operation adds exactly one to an integer counter, with signed request/response contract, and an explicit `forbid` condition for unauthorized caller. The compiler must derive tests without referencing `ContentToRecordService`, DeepSeek, AccuLynx, email or State. The fixture must be authored as product-owned **test input** and clearly marked synthetic, never as global L9 authority.

## Oracle discipline

The suite cannot derive expected results by importing the generated code, rerunning a function and comparing with itself, inspecting prior successful SUT output, or copying a provider mock's expected response without independent contract. Expected outcomes come from the exact source semantics/authoritative law binding or admitted reference interpreter. Test doubles simulate the environment; they do not create the expected behavior.

## External effect tests

Any test of record mutation must run entirely offline against a controlled substitute. No live AccuLynx account, Gmail OAuth, DeepSeek key or production tenant can be required for this campaign. Verify no-effect and idempotence using an independently inspected invocation/effect ledger in a test fixture, not an unverified return flag from the generated function.
