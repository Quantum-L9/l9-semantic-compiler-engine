# ADR-0006: Tooling profile from declared ecosystems

## Status

Proposed (candidate). Source: CTO directive, lane K1 follow-up (2026-11-15): the node package must
emit `tooling_profile` (`python` | `typescript` | `python+typescript`) beside `compiled_documents`,
derived only from the node's declared ecosystems, never from file shapes such as an existing
`biome.json`; a Python-only product (State) is `python`; undeclared ecosystems emit nothing.

Builds on [ADR-0005](0005-compiled-node-documentation.md) (the `compiled_documents` index). Nothing
in ADR-0004 or ADR-0005 is superseded.

## Context

The factory installs Core tooling per node (Python and/or TypeScript). It must know which, and the
only trustworthy source is the node's declared semantics. No admitted `.github` vocabulary maps a
product to an ecosystem: `technology_capabilities.yaml` registers `python` (no TypeScript
technology), and the ProductTopology fields `distribution.artifact_forms` and
`deployment.artifact_forms` are free `string_list`s. State declares
`distribution.artifact_forms: [python_package]`.

## Decision

- `.l9/repo-contracts.json` gains top-level `tooling_profile`, beside `compiled_documents`, in both
  `node-build` and `repo-contracts`. Values: `python`, `typescript`, `python+typescript` (the
  declared ecosystems, sorted and joined with `+`).
- Its only input is ProductTopology `distribution.artifact_forms` (publication form of the product
  itself). Each token maps through a compiler-local exact table; today it holds only
  `python_package -> python`, the form State declares. File shapes in the source tree are never
  read.
- Absent, empty or malformed `distribution.artifact_forms`, or any token the table does not map:
  `tooling_profile` is omitted and a typed Unknown (`field: distribution.artifact_forms`, `blocks:
  .l9/repo-contracts.json tooling_profile`) names the reason and the unmapped tokens. The factory
  refuses; nothing is guessed. A product declaring a Python form plus an unknown form gets no
  profile rather than a partial one.
- The TypeScript token is not invented here: no admitted vocabulary names one. `typescript` and
  `python+typescript` are implemented and tested through the composition rule but unreachable
  until the exact token is decided (open CTO question); adding it is one table row.
- Stable reader: `l9_semantic_compiler.repo_contracts.declared_tooling_profile(index)` returns the
  profile or `None` (absent), and refuses values outside `TOOLING_PROFILES`.
- The compiled documents do not render the profile; their bytes are unchanged.

## Consequences

- State (`ec92985b`) compiles to `"tooling_profile": "python"`; the golden index
  `tests/golden/l9-state-ec92985/.l9/repo-contracts.json` changes by that one field, and is the
  same with `biome.json`, `package.json` and `tsconfig.json` added to the source tree.
- The binding `l9.binding/node-birth-package@1` stays `candidate_not_admitted`.

## Evidence

- `src/l9_semantic_compiler/passes/node_birth.py` (`tooling_profile`,
  `ECOSYSTEM_BY_ARTIFACT_FORM`, `repo_contracts(profile=…)`); `repo_contracts.py`
  (`TOOLING_PROFILES`, `declared_tooling_profile`)
- `tests/test_tooling_profile.py`, `tests/golden/l9-state-ec92985`
