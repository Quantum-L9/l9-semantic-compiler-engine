# Request to the Foundation: a witness that is code

For `Quantum-L9/.github`, after v3.68.0. A request, not a proposal of text. Nothing here waits for it. The Foundation session
read it on 2026-12-30, confirmed the gap and corrected it: what follows holds its answer.

## What is missing

A product with ports is proven by its own witness code. A witness composes the product with reference ports, runs it, and
raises when what it sees is wrong. l9-conformance runs such witnesses from a `local-witness/v1` suite. Two schemas cannot
state one.

| Where | What it says | What a witness is |
|---|---|---|
| `l9.schema/fixture-ir` `fixture_cases` | at least one case; a case is calls with declared requests and declared expectations | code. It has no request and no expectation to declare. |
| `l9.schema/conformance-ir` rule `every_obligation_witness_names_a_fixture_case_of_the_consumed_fixture_ir` | every witness is a fixture case | a name in the product's registry |
| `l9.schema/fixture-ir` `interface_surface.actions` | at least one action; a case calls no other operation | a call of a public Python function. A compiled dependency has no action (docs/adr/0014) |

## What this compiler does until then

It is recorded in `docs/adr/0034-declared-witness-suite.md`.

- It reads `repository_structure.conformance_witnesses: <module>:<registry>`. The grammar inside `repository_structure` is
  this compiler's (`validate_seed`), so this needs no Foundation release.
- It writes a fixture IR without a case when the product has witnesses only. That document does not satisfy the
  admitted schema (`min_items: 1`), and nothing may report it as valid against it.
- It writes a conformance IR whose `witnessed_by` names registry witnesses. It checks every other rule of both schemas.
- It reports this as `fixture_ir_states_no_composed_witness` in the birth requirements, owner `Quantum-L9/.github`.

## What would close it

1. A fixture IR, as a successor of `l9.fixture-ir`, that can state a case as code: its id, the laws it cites, and the digest of
   the module that holds it. The conformance IR then stays as it is, because its witness is a fixture case again. The other
   form, a conformance IR whose witness is a case or a registry witness, would need two successors.
2. A rule that `fixture_replay` covers running such a case. `verification_class` is a closed set and only `fixture_replay`
   makes an obligation executable; the execution plan names cases only. No new class is needed.
3. In the same successor, a case may call a public programmatic operation of a dependency. It is the same schema, and every
   compiled dependency departs from it today.
4. A rule that a code case is evidence with reference ports only, and never about a provider. l9-conformance already holds
   it (`port_evidence: reference_ports`).

The order would be `.github`, l9-conformance, this compiler, and Advertising-Bot as the first proof. The owner decides.

## Until then: the departures are to be stated in the closure too

Today only the birth requirements record them. l9-conformance proposes an optional closure field, `recorded_departures`, a list
of `{code, schema_ref, rule, owner}`, which its runner checks against the bound files and repeats in the receipt. This
compiler writes it once a release of l9-conformance accepts it, and not before: 0.5.0 refuses unknown closure fields.

## The example

`tests/test_witness_suite.py`: a synthetic service with two laws, each proven by one witness. `_write` declares the suite
and the citations. `test_the_runner_executes_the_witnesses` runs the closure with l9-conformance, and
`test_a_suite_that_is_not_what_it_says_is_refused` holds the eighteen refusals.

## Beside it, and no request

One closure has one suite. A product that declares cases and witnesses gets its witnesses run and its cases listed as
unresolved. No product needs both today, so l9-conformance does not change for it (coordinating session, 2026-12-30).
