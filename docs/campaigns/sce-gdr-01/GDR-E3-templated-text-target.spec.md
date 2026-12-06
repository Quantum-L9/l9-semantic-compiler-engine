# GDR-E3: generic templated-text target and pinned opaque-asset passthrough

Lane GDR-E3 of SCE-GDR-01 (W3, W5, W7, compiler side). Operator decision GDR-2 option (A): the compiler gets one generic target class, and Website-Bot owns the templates. This lane adds no ProductKind, Node, compiler, stage or pipeline. It makes no `.github` change and does not touch the node-build or stage-14 paths.

## What is added

Two bindings in `src/l9_semantic_compiler/resources/bindings.yaml`, both `source_ir: l9.semantic-ir/v1`, with no binding-level shape:

| Binding | Target | Output declares | Bytes produced |
|---|---|---|---|
| `l9.binding/templated-text@1` | `templated-text` (`l9.target-ir/templated-text@1`) | `template: {path, digest}`, plus `values`: a projection shape over the semantic spec and its resolved inputs | the template with each placeholder filled |
| `l9.binding/opaque-asset@1` | `opaque-asset` (`l9.target-ir/opaque-asset@1`) | `asset: {path, digest}` | the asset's exact bytes |

**`values` reuses the region bindings' evaluator.** It is evaluated by `passes/projection._eval_shape`, the `$select` / `$literal` evaluator that `l9.binding/repository-readme-regions@1` already uses. This extends that mechanism rather than forking it. Sources are the same: `$root` is the parsed semantic spec, and every resolved semantic input is available by its ref.

### Template contract (`passes/templated_text.py`)

- A template is UTF-8 text. `<<l9:NAME>>` inserts the value of `NAME`, which must be a string, verbatim. `<<l9:json:NAME>>` inserts any JSON value as canonical JSON: sorted keys, no whitespace, non-ASCII kept.
- `NAME` matches `[A-Za-z_][A-Za-z0-9_]*`.
- **Unrepresentable values (audit finding F123-1, L9-UNKNOWN-001).** A value with no exact JSON or UTF-8 form is refused, never rendered as approximate text. The refusal is `INVALID_REQUEST`, with `name`, `placeholder`, `path` (for example `$.a[0].b`) and `reason` in its diagnostics. It covers:
  - a non-finite number (YAML `.nan`, `.inf`, `-.inf`);
  - a non-string mapping key;
  - a value with no JSON type (for example a YAML date);
  - a string that is not encodable as UTF-8 (a lone surrogate), in either placeholder kind.

  `json.dumps` also runs with `allow_nan=False`. Finite values render byte-identically.
- Every other byte is copied exactly. The delimiter `<<l9:` was chosen not to collide with common template syntaxes, so text such as `{{ b }}` passes through unchanged.
- **Refusals** (all `INVALID_REQUEST`, raised at P9 before any byte is planned):
  - a malformed `<<l9:` sequence;
  - a placeholder naming no value;
  - a value no placeholder uses;
  - a verbatim placeholder whose value is not a string;
  - a template that is not UTF-8.

### Pins (W5, fail-closed)

- **Digest convention.** `digest` is `sha256:<hex>` of the file's exact bytes, the same convention as `semantic_spec.digest`.
- **Refusals:**
  - a missing or unreadable file is `UNRESOLVED_REFERENCE`;
  - different bytes are `REVISION_MISMATCH`.
- **When they are checked.** Pins are checked at P9 lowering, and the digest is checked again when the TargetIR is rendered, so a reused stage payload cannot render stale bytes.
- **In the payload.** The TargetIR payload carries `inputs: [{role, path, digest}]`, so its digest binds the pin.

## Engine wiring (`engine/compiler.py`, generic compile path only; CTO grant, GDR-E3)

1. **P9.** Each output declaration is passed to `lower_to_target_ir(..., output=out)`. When at least one output uses a pinned target, the P9 stage input gains `pinned_outputs`. A compilation with no pinned outputs keeps its exact stage input.
2. **P10.** The artifact-set digest entry for content that is not UTF-8 is `{"$bytes_hex": …}`, the form `decode_artifact_plan` already uses for cached artifact bytes. UTF-8 content keeps its decoded-text entry, so every existing output digest is unchanged. A test asserts this.
3. **P16.** Each consumed template or asset is appended to the receipt inputs as `{ref: l9.pinned-input/<output-id>/<role>, digest, path, role}`, and to the provenance as `pinned_inputs`. A compilation with no pinned outputs has neither, so its receipt bytes are unchanged.

P13–P15 need no change: for these targets `_semantic_projection` already reports `target_semantic_projection_unavailable`, so equivalence lists them as skipped, never as passed. Byte identity is still enforced by the artifact plan and, under a filesystem observation profile, by `observe_filesystem`. P12 skips UTF-8 decoding for `opaque-asset` only (`passes/structural.py`).

## W7: unrelated-domain witness

`tests/fixtures/sce_gdr_01/e3/` holds an on-call runbook for a settlement service: an `l9.semantic-spec/v1` spec, a plain-text template and a 300-byte binary diagram that is not UTF-8. It renders through the same two bindings the website realization (GDR-E4) will use. No compiler code branches on the domain.

| Fixture | sha256 |
|---|---|
| `runbook.spec.yaml` | `6385989d017ffecd891a1f3c47340cf6c362d8c70892e1589d148ff6b4631a9b` |
| `runbook.txt.template` | `13042f67dd7f8da4f7a4853b932346c068ed418c3469fa8fa77a5cc6e3ec3e0e` |
| `runbook-diagram.bin` | `fe7ff0347e46592b5a61b79060d4304d3b34b7698f6186dbd5466f7ffbe7a4e2` |

## Tests (`tests/test_sce_gdr_e3_templated_text.py`, 25; plus the auditor's `tests/audit/test_audit_123_json_placeholder_non_json.py`, 6)

| Requirement | Test |
|---|---|
| Renders a pinned template with `$select` into a file; two runs are byte-identical | `test_template_renders_with_select_and_is_byte_stable` |
| A binary asset passes through byte-for-byte | `test_asset_passes_through_byte_for_byte` (the asset is proven not UTF-8) |
| A digest mismatch is a typed refusal, for template and for asset; nothing is written | `test_digest_mismatch_is_a_typed_refusal_and_writes_nothing[template\|asset]` |
| A missing input is a typed refusal | `test_missing_pinned_input_is_a_typed_refusal[template\|asset]` |
| Changed bytes under an unchanged pin are refused | `test_changed_bytes_under_an_unchanged_pin_are_refused` |
| Receipt and provenance list every template and asset digest | `test_receipt_and_provenance_list_every_pinned_digest` |
| The placeholder contract fails closed | `test_placeholder_contract_refuses_closed[5 cases]`, `test_text_outside_placeholders_is_copied_exactly` |
| Existing text output digests are unchanged | `test_text_artifact_set_digest_is_unchanged_for_text_outputs` |
| Text-only compiles are byte-identical to the pre-E3 engine | `test_text_only_compiles_are_byte_identical_to_the_pre_e3_engine[example\|all_text_targets]`. These are the repository's example request and the same request for every text target (yaml, json, markdown, agent-instructions). The output bytes, receipt digest and artifact-set digest were recorded with the origin/main engine at `9cd1739`. That base engine was loaded explicitly from `git archive origin/main src`, and its import path was verified. No `pinned_inputs` appear in their provenance. |
| No website identifiers in this lane's compiler source | `test_compiler_source_of_this_lane_carries_no_website_identifiers` (AST names and string constants of `passes/templated_text.py`, plus the two binding entries) |
| Fixture integrity | `test_fixture_bytes_are_the_pinned_bytes` |
| No placeholder kind emits non-JSON, lossy or non-UTF-8 text (F123-1 and its sibling kinds) | `tests/audit/test_audit_123_json_placeholder_non_json.py` (auditor, unedited), `test_every_unrepresentable_placeholder_value_is_refused_with_its_path[5 cases]`, `test_a_non_finite_spec_value_refuses_the_compile_and_writes_nothing` |

Non-regression (W8): the compile-path modules (`test_compile`, `test_core`, `test_incremental`, `test_guards`, `test_failures`, `test_observation`, `test_recovery`, `test_hardening`, `test_selfhost`, `test_projection`), plus `test_sce_gdr_01_baseline` and this module: 191 passed. The node, product and stage-14 paths (`product/compiler.py`, `cli.py`, `passes/python_node.py`) are untouched. Full suite: NOT RUN (CI owns it).

## Decisions recorded in this lane

- **Per-output parameters.** These live on the output declaration rather than inside `binding_chain`, so the request contract keeps chains as lists of binding ids.
- **`opaque-asset` payload.** It carries the bytes as base64, because TargetIR payloads are cached as JSON stage objects.
- **No HTML or other escaping.** Escaping is a property of a target syntax, so it belongs to the domain's template. `<<l9:json:…>>` gives a syntax-neutral, unambiguous encoding.
