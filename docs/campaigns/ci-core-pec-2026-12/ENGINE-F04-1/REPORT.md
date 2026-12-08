# ENGINE-F04-1 report

Work item `pec/w0/task-002`, delivered on top of base `ce5f5e4` ("pec: declared_selection
output"). This report records the refusal reason chosen and the failing-first tests that drove it.

## Refusal reason chosen

The chosen refusal reason is `python_ecosystem_unknown_owner_unresolved`. When the
`python_ecosystem` predicate resolves to the declared unknown and the owner read from the manifest
at the declared `unknown_owner` path is absent, blank, or not a string, the binding is refused
(`SelectionRefused`) with `result: "refused"` and `code:
"python_ecosystem_unknown_owner_unresolved"`, and no owner is carried. An owner is never invented.

## Failing-first tests

Three failing-first tests were written before the fix and each failed for the reason below. Pre-fix,
`_ecosystem` returned an `unresolved` predicate carrying whatever the owner path resolved to
(`None`, a blank string, or a non-string), so no `SelectionRefused` was raised and each
`pytest.raises(ds.SelectionRefused)` assertion failed.

| Test | Mutated manifest | Pre-fix failure |
|---|---|---|
| `test_an_absent_semantic_owner_is_refused` | `identity.semantic_owner` removed | `_dotted` returned `None`; `_ecosystem` returned `unresolved` with `owner: None` and did not raise, so the `pytest.raises(SelectionRefused)` assertion failed. |
| `test_a_blank_semantic_owner_is_refused` (`""`, `"  "`) | `identity.semantic_owner` blank | `_ecosystem` returned `unresolved` with a blank owner and did not raise, so the `pytest.raises(SelectionRefused)` assertion failed. |
| `test_a_non_string_semantic_owner_is_refused` (`7`) | `identity.semantic_owner` non-string | `_ecosystem` returned `unresolved` with `owner: 7` and did not raise, so the `pytest.raises(SelectionRefused)` assertion failed. |

After the fix, `_ecosystem` raises `SelectionRefused` with `code:
"python_ecosystem_unknown_owner_unresolved"` and no `owner` key for each of the three inputs, and a
non-blank owner with surrounding spaces is carried verbatim
(`test_a_non_blank_owner_with_surrounding_spaces_is_carried_verbatim`).

## RC-040 alignment

The exact RC-040 wording lives in `Quantum-L9/.github`, and was checked by the CTO.

## Hosted receipt

QUAL-316 witness 4 on the merged engine sha is UNKNOWN until Foundation re-runs it.
