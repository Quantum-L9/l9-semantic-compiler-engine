# ADR-0044: The strict closure of a service lists its requirements

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane CORE-RC6, 2026-12-31. Supersedes point 6 of ADR-0032, and
the item on `--birth-ready` under "Not here" in ADR-0037.

## Context

- `birth-closure --birth-ready` answered for a service that the mode is not defined, and nothing else.
- The admitted rules do state what a service has to fulfil. They stand in the kind, its archetype, the topology rules, the
  architecture rules, the target binding and the gate of the ProductManifest.
- No admitted rule says when a service is ready, or that those requirements are all of them. Defining that is not this
  compiler's to do.

## Decision

1. **Every applicable requirement is listed in one run**, with the rules that state it. A rule that stands in several
   files is one entry.
2. **There are three verdicts.** `fulfilled` names its evidence. `missing` names the field or the artifact.
   `not_decidable` names the question and who answers it. Only the first counts as fulfilled.
   A declaration nobody can read shows neither that something is there nor that it is absent.
3. **A stage that made nothing drops no requirement.** What it would have shown is `missing`, and the entry names the
   artifact. Requirements that do not apply to the product are named with the reason.
4. **The closure stays refused**, also when nothing is missing. The last refusal is always
   `birth_ready_not_defined_for_product_kind`, and its text is that no admitted rule defines readiness. It names the
   question behind it: request R24 in `docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/FOUNDATION-REQUESTS.md`, what a
   repository of each kind is born with.
5. **What this repository itself asks of a birth package stands apart.** Repo.mk, the validation command, the mission
   summary and the deployment files come from its own decisions (ADR-0010, ADR-0014, ADR-0037), not from an admitted rule.
6. **A rule this compiler does not know is listed as not decidable.** The rules of the kind are read from the locked
   authority.

## Not here

- A definition of readiness. If the Foundation answers R24 and admits one, point 4 is what it changes.
- A dependency or a node. Both modes answer as before, and so does a service without `--birth-ready`.

## Consequences

- A product reads in one run what it still has to declare, and which questions a person or another repository answers.
- A reader that knows only the code `birth_ready_not_defined_for_product_kind` still finds it.
