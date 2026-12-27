# SCE-FULL-PRODUCT-REALIZATION-01: record

**One of Advertising-Bot's five decisions now runs as generated code, and l9-conformance passes it.** The other
four need constructs the Foundation does not have. Nothing here is released, and l9-wip#56 is unchanged.

**Activated:** v3.63.0 was admitted and merged on 2026-12-25. The compiler's pin is `1a98aa83`, and generated
behavior, provider checks and enforcing schemas need no gate ([ADR-0021](../../adr/0021-authority-pin-v3.63.0-and-admitted-generated-behavior.md)).
The witness below was recorded under the gate; without it the generated module is byte-identical and l9-conformance
gives the same verdicts.

## Advertising-Bot

Reproduced by [evidence/advertising_bot_witness.py](evidence/advertising_bot_witness.py) on scratch copies of
l9-wip `7065a57a`; result in [advertising_bot_witness.json](evidence/advertising_bot_witness.json).

| Measured | Result |
|---|---|
| Recorded structural build, compiled again | 12 of 12 files byte-identical |
| `advance_effect`, generated, installed as a wheel | 191 of 191 calls, 955 of 955 assertions |
| The same product judged by l9-conformance (#38, `f8410be7`) | 4 of 24 laws and 15 of 55 cases pass; the 40 that call an ungenerated surface end in error |
| The judge on a contract with one wrong row | 2 cases fail |
| 98 contracts with one table row wrong or missing | all noticed |
| Contract with an unresolved clause | refused, nothing generated |

The contract is derived in the scratch copy from the product's own transition table. It is not product authority.

| Decision | Calls | Generated | Missing |
|---|---|---|---|
| `advance_effect` | 191 | yes | It accepts three malformed requests the product refuses (B03) |
| `authorize_launch` | 75 | no | List checks, membership, time order, days times budget |
| `draft_campaign` | 49 | no | List checks, time order |
| `change_settings` | 30 | no | Membership, lookup by currency |
| `derive_signals` | 17 | no | List checks, one result for each item |

## The compiler

- Its own defects are closed and it implements each changed clause of the signed text:
  [CONSUMER-CHANGES.md](CONSUMER-CHANGES.md), pull request #245.
- Files generated for existing products are unchanged: 199 files of 30 builds are byte-identical to v0.24.0.
- Generated Nodes run on the real Gate SDK, and l9-conformance passes the generated Node and Dependency specimens.
- Service: [SERVICE-PLAN.md](SERVICE-PLAN.md). The seam is proven with a synthetic kind; no code had to change.

## What is left

[blockers.yaml](blockers.yaml) holds every remaining item with its owner and the evidence that would close it. None
is the compiler's to do before another admission.
