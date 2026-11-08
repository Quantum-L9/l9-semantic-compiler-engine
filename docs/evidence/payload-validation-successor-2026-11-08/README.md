# Source-class dispatch — evidence (2026-11-08)

Protocol: `l9.payload-validation/source-class-dispatch@1` (`src/l9_semantic_compiler/passes/payload_validation.py`).

`OutputSchema = F(verified profile, verified source class, pinned authority)` — never `F(payload["schema"])`.

## Inputs

| Input | Value |
|---|---|
| Authority | `Quantum-L9/.github@9488d8f31a5ddbde8f1d3c3aaf57d17f21f62b88` (scratch copy, extended; the clone is not modified) |
| Baseline compiler | `l9-semantic-compiler-engine@18215ae2cd948ff8c9cc8992785d2f72f8b53310` (`git archive` of `src/`) |
| Restored sources | the 7 classes PATCH-03 (`2349a90`) narrowed from `$`, discovered from that commit's parent, not hand-listed |

Reproduce: see the module docstring of `run_evidence.py`. Output: `evidence.json`
(normalized by Biome after generation; content unchanged).

## Results (`evidence.json`)

| Definition-of-done item | identity-assurance@2 | strategic-planning-context@2 | strategic-metacognition@2 |
|---|---|---|---|
| Restored `$` sources: payload == whole source, top-level `schema` kept | 2/2 | 4/4 | 1/1 |
| `selection_equivalence` + `payload_schema` pass, receipt coverage complete (every source) | yes | yes | yes |
| Composition under exact source-class namespaces | pass | pass | pass |
| Two isolated runs byte-identical (artifacts + receipts) | 14 files | 20 files | 14 files |
| Baseline producer on the @2 profile | `UNKNOWN_SEMANTIC_OPERATOR` | `UNKNOWN_SEMANTIC_OPERATOR` | `UNKNOWN_SEMANTIC_OPERATOR` |
| Baseline consumer on an @2 artifact | `UNKNOWN_SEMANTIC_OPERATOR` | `UNKNOWN_SEMANTIC_OPERATOR` | `UNKNOWN_SEMANTIC_OPERATOR` |
| Admitted @1 pair: baseline vs current artifacts + receipts byte-identical | 14 files | 20 files | 14 files |

The baseline rejection is the version boundary: the successor profile declares the
top-level `payload_validation` field, which the baseline compiler refuses
("profile declares fields this compiler cannot realize") instead of reading the
artifact as legacy v1. The v1 envelope, digest and subject conventions are unchanged.

Dispatch-from-payload, source isolation (`authority_model.authority_classes` vs
`artifact_model.authority_classes`), and tamper rejection (profile digest, source
digest, schema identity, payload, receipts) are covered by
`tests/test_payload_validation_protocol.py`.

## Limits

- The @2 profiles and registered schemas here are **evidence fixtures**. Their
  descriptors are observed from the selected bytes at this revision; they are not
  proposals for admission and assert no universal semantic law.
- The registration document type `l9.source-class-payload-schema/v1`, the
  `payload_validation` profile field, and the strict descriptor dialect
  (`l9.schema-dialect/candidate-v2@1`) are not yet declared by
  `Quantum-L9/.github`. Admitting the three @2 pairs requires that governing
  change first.
- No admitted schema was regenerated, v3.28.0 is untouched, and no @1 profile
  was migrated.
