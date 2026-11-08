# schema-synthesize run against `.github#217`

Run on 2026-11-08 with the compiler at this repository's `origin/main` (`18215ae`) plus this
directory, first against the #217 PR head (`c21a6cda`, G1 `f70563c8` / G2 `26cc2e16`), then
re-pinned to `.github` `main` after #217 merged. Both runs gave the identical result below;
the pins in this table are the current ones.

| Pin | Value |
|---|---|
| Authority | `Quantum-L9/.github` @ `9488d8f31a5ddbde8f1d3c3aaf57d17f21f62b88` (`main`, #217 merged) |
| Projection | `l9.projection/architecture-intelligence@1`, `sha256:f4dfd0599742efb66de16d545a2c903a32fd3318d307c419ef51e89933fafec4` |
| Composition | `l9.compose/architecture-intelligence@1`, `sha256:7b40fe358e3f1496a19389742874de622040fe124cb5139b8343680108df09c1` |
| Selector model | `l9.selector-model/global@1`, `sha256:2c2e221c3e5455f3359723d0e1b4da2cdbd02542782b7cd4bb22bfb7cd5aad56` |
| Grammar revision (G1) | `c91111669bc313d9ea5c3d205d500878be0adc87` |
| Governance revision (G2) | `7257f53c0fd80bbb2fef112ac2bb2f05d25d65bc` |

## Canonical run

```text
$ l9-semantic-compiler schema-synthesize request-pr217.yaml
exit=3
{"admission":"not_granted","canonical":false,
 "error":{"code":"UNKNOWN_SEMANTIC_OPERATOR",
          "diagnostics":{"path":"$","reason":"work_limit_exceeded"},
          "message":"experimental grammar projection is not provable"},
 "schemas_emitted":[],"status":"unknown"}
```

Every request pin (authority, profiles, selector model, 24 sources, operation, dialect,
binding catalog, 23 grammars) was accepted; the run stopped at the first source,
`vocabulary`, on blocker B2 (see `README.md`). **No schema was emitted.** `schema-candidate-check`
was not run: there is no candidate pair to check.

## Diagnostic runs (in memory only, nothing committed)

To find whether anything hides behind B2, the projection ceilings were raised in the Python
process only. These are diagnostics, not a configuration proposal.

| Ceilings lifted | Result |
|---|---|
| `PROJECTION_MAX_WORK` | `byte_limit_exceeded` at `$` (`vocabulary`): the same per-selector reservation, charged `16 × estimate` bytes against 64,000,000 |
| `PROJECTION_MAX_WORK`, `PROJECTION_MAX_BYTES` | `no applicable grammar binding for pinned source` — `architecture_patterns` (blocker B1) |

So B1 and B2 are the only stops on the source-resolution path. The 12 sources after
`architecture_patterns` were each checked separately with `project_selected_grammar` over the
alias-unshared document and pass. The candidate assembler stage (schema emission, composition,
provenance) has not been reached, so nothing about it is claimed.

## To get schemas out

1. **B1** — owner decision in `.github`: give every `edges[*].to` in
   `l9.pattern/reference-model-conformance@1` one kind (for example split the `compares` edge
   into two string edges, or make every `to` a list), or admit a union operator in the
   candidate dialect. Then draft the `architecture_patterns` grammar and re-run phases
   `grammars` → `catalog` → `request`.
2. **B2** — reviewed compiler change: the per-selector reservation in
   `project_selected_grammar` charges a full-document scan for every selector, so a profile
   with many selectors over one source exceeds the ceiling before any selection runs.
3. Owner review of all 24 grammars, and of the normative layer beyond #217's three entries.
