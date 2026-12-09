# ENGINE-F04-1R report

Work item `pec/w0/task-002`, delivered on top of base `98df3d4` ("pec: declared_selection
output"). This report records what changed and why, the tool commands run, and the hosted-receipt
status of the PR head.

## What changed and why

The campaign's change on top of `main` (`9294e4e`) is a single commit, `98df3d4`
("pec: declared_selection output"), touching two files:

- `src/l9_semantic_compiler/passes/declared_selection.py`
- `tests/test_scu_w2_rg02_dependency_selection.py`

### The change

The `python_ecosystem` predicate's unknown branch previously returned `unresolved` with the owner
read from the manifest at the declared `unknown_owner` path, whatever that path resolved to —
`None`, a blank string, or a non-string. No refusal was raised for those inputs.

After the change, when the `unknown_owner` declaration is not a string, or the manifest value it
points to is absent, blank, or not a string, `_ecosystem` raises `SelectionRefused` with:

- `result: "refused"`
- `clause: "python_ecosystem"`
- `code: "python_ecosystem_unknown_owner_unresolved"`
- no `owner` key

An owner is never invented. A non-blank string owner is carried verbatim, including surrounding
spaces, unchanged from the valid case (`owner` plus `owner_path` are returned as before).

### Why

An unresolvable owner must never be a selection. The chosen refusal reason is
`python_ecosystem_unknown_owner_unresolved`, aligned with RC-040 (whose exact wording lives in
`Quantum-L9/.github` and was checked by the CTO). The binding refuses rather than emitting an
`unresolved` predicate that carries a missing, blank, or non-string owner.

### Tests

Five failing-first tests were added, plus a `_without` manifest-mutation helper. The three
manifest-mutation cases failed pre-fix because `_ecosystem` returned `unresolved` carrying `None`,
a blank string, or `7` as `owner` and did not raise, so the `pytest.raises(ds.SelectionRefused)`
assertions failed:

| Test | Mutated manifest | Pre-fix failure |
|---|---|---|
| `test_an_absent_semantic_owner_is_refused` | `identity.semantic_owner` removed | `_dotted` returned `None`; `_ecosystem` returned `unresolved` with `owner: None` and did not raise |
| `test_a_blank_semantic_owner_is_refused` (`""`, `"  "`) | `identity.semantic_owner` blank | `_ecosystem` returned `unresolved` with a blank owner and did not raise |
| `test_a_non_string_semantic_owner_is_refused` (`7`) | `identity.semantic_owner` non-string | `_ecosystem` returned `unresolved` with `owner: 7` and did not raise |
| `test_a_non_string_unknown_owner_declaration_is_refused` | catalog `unknown_owner` set to `7` | `_ecosystem` returned `unresolved` with a non-string owner and did not raise |
| `test_a_non_blank_owner_with_surrounding_spaces_is_carried_verbatim` | `identity.semantic_owner` = `"  Acme  "` | (post-fix guard) owner carried verbatim |

After the fix, each of the four refusal inputs raises `SelectionRefused` with `result: "refused"`,
`code: "python_ecosystem_unknown_owner_unresolved"`, and no `owner` key, and the non-blank owner
with surrounding spaces is carried verbatim.

## Tool commands run

- `git status --porcelain` — clean working tree at base `98df3d4`
- `git log --oneline main..HEAD` — the single campaign commit `98df3d4`
- `git show 98df3d4` — the change described above
- `git show 61224b6:docs/campaigns/ci-core-pec-2026-12/ENGINE-F04-1/REPORT.md` — the prior F04-1
  report, read for context
- `grep -q "Hosted receipt" docs/campaigns/ci-core-pec-2026-12/ENGINE-F04-1R/REPORT.md` — the
  validation command for this deliverable

## Hosted receipt

CI on the PR head is UNKNOWN until it runs.
