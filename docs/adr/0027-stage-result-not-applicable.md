# ADR-0027: The stage result `not_applicable`

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, 2026-12-29. Closes SCE-FPR-B11.

## Context

- A stage with nothing to judge read `pass` (architecture, ports) or `unknown` (providers), because the result domain
  had no word for it.
- Foundation v3.66.0 adds `not_applicable` (`compilation_profiles.yaml#validation_result_semantics`, `.github` ADR-061)
  and says what `pass` needs: at least one obligation that applied.

## Decision

1. **`not_applicable` needs a complete search.** Every section that can state an obligation of the stage must be in the
   topology, as lists. This is the Foundation's own rule for providers, applied to `architecture`, `ports` and
   `provider_bindings`. A section that is left out is not a statement that there is none, so the stage is `unknown`.
2. **A finding comes first.** A refusal is `invalid` and a failed check is `fail`, also when nothing applied.
3. **It advances like a pass and is never counted as one.** It does not block and does not stop qualification.
   `stage_qualification` lists such stages on their own.
4. **The result domain is read from the catalog the lock pins.** A lock of an earlier revision keeps the results it had.
5. **The ports stage with no port and no adapter, but with a product relationship, is `unknown`.** The profile gives the
   stage the relationship to judge, and no check here evaluates it.
6. **A compiler-stage receipt refuses the result.** Its schema does not have it, and it must never say `pass` instead.
   No stage that writes one can give it today.

## Consequences

- Stage results are evidence beside the build. No manifest, IR, package or closure byte changes.
- A website that declares no `ports` or `adapters` section now reads `unknown` for that stage, not `pass`. It says so by
  declaring them empty. `resolved` does not depend on it.
