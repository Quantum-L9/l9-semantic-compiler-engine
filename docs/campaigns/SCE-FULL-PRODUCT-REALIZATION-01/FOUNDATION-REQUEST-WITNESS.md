# Request to the Foundation: a witness that is code

For `Quantum-L9/.github`, after v3.68.0. A request, not a proposal of text. Nothing here waits for it.

## What is missing

A product with ports is proven by its own witness code. A witness composes the product with reference ports, runs it, and
raises when what it sees is wrong. l9-conformance runs such witnesses from a `local-witness/v1` suite. Two schemas cannot
state one, and no field names the suite.

| Where | What it says | What a witness is |
|---|---|---|
| `l9.schema/fixture-ir` `fixture_cases` | at least one case; a case is calls with declared requests and declared expectations | code. It has no request and no expectation to declare. |
| `l9.schema/conformance-ir` rule `every_obligation_witness_names_a_fixture_case_of_the_consumed_fixture_ir` | every witness is a fixture case | a name in the product's registry |
| `l9.repository-semantics/v1` `repository_structure` | nothing about a suite | the product has to name the module and the registry |

## What this compiler does until then

It is recorded in `docs/adr/0034-declared-witness-suite.md`.

- It reads `repository_structure.conformance_witnesses: <module>:<registry>`, a field of its own.
- It writes a fixture IR without a case when the product has witnesses only. That document does not satisfy `min_items: 1`.
- It writes a conformance IR whose `witnessed_by` names registry witnesses. It checks every other rule of both schemas.
- It reports this as `fixture_ir_states_no_composed_witness` in the birth requirements, owner `Quantum-L9/.github`.

## What would close it

1. One of these two:
   - a fixture IR that can state a composed witness: its id, the laws it cites, and the digest of the module that holds it; or
   - a conformance IR whose witness is a fixture case or a registry witness of a suite the closure binds.
2. A RepositorySpec field that names the witness module and its registry.
3. A rule that such a witness is evidence with reference ports only, and never about a provider. l9-conformance already
   holds it (`port_evidence: reference_ports`).

The first form of 1 keeps one place that lists what proves a law, so this compiler would need one rule less.

## The example

`tests/test_witness_suite.py`: a synthetic service with two laws, each proven by one witness. `_write` declares the suite
and the citations. `test_the_runner_executes_the_witnesses` runs the closure with l9-conformance, and
`test_a_suite_that_is_not_what_it_says_is_refused` holds the eighteen refusals.

## Beside it, and no request

One closure has one suite. A product that declares cases and witnesses gets its witnesses run and its cases listed as
unresolved. No product needs both today, so l9-conformance does not change for it (coordinating session, 2026-12-30).
