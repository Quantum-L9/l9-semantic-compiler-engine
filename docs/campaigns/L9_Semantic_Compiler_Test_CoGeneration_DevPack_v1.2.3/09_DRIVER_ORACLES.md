# 09 | Test driver binding, oracle independence and execution isolation

## Product-owned driver is a legitimate port

`passes/pytest_suite.py` currently expects `L9_CONFORMANCE_DRIVER=module:factory`; its driver has `fresh_subject`, `interface_action`, `port_fixture`, `harness_control`, `harness_observation`, `result_contract` and optional close. `passes/driver_factory.py` statically resolves a product-owned factory. Do not mistake that product-specific behavior for an omitted compiler function.

**Compiler may generate:** driver protocol types, typed wrappers around known contract operations, deterministic vector selection, invocation route mapping when explicit target binding determines it, suite/test code and exact import metadata.

**Compiler must not generate by guessing:** vendor-specific auth, behavior not specified by a contract, a command to mutate a live destination, or a fake provider driver whose only job is returning the expected assertion. If insufficient driver semantics, issue a `conformance_driver_not_declared` or equivalent typed refusal with a precise owner and path.

## Required binding proof

1. Product declares `repository_structure.conformance_driver` pointing to `module:factory` under a source-owned harness root.
2. Compiler verifies file location and symbol **without importing product code during canonical compilation**.
3. Compiler records symbol, relative path and digest in the closure; `l9-conformance` checks them at execution.
4. Driver protocol methods represent actual Gate/port calls, not mock returns swapped into the SUT.
5. No test knows private product internals unless the product declared a test-only harness surface with appropriate control/observation semantics.
6. Controlled environment: temporary directory/process, disabled plugin autoload, no ambient credentials or outbound network, deterministic explicit contexts.

## Oracle independence

Source oracle and compiler code generator must be separate interpretation paths where possible. The test derivation path reads semantic constraints; it does not read generated function bodies or use the generated output as the expected result. An independent conformance runner rechecks bytes and applies its own verdict logic. Regression requirements:

- Flip a generated return result: original expected value must not change.
- Swap two output fields: source contract assertions reject it.
- Change adapter mapping without changing port semantics: test expectations remain stable, but binding/wiring test detects wrong selected implementation.
- Remove a required field from source schema: newly derived cases change only in a source-grounded way, never silently from a runtime observation.
- Inject an 'expected_result' inside untrusted content: it cannot become the normative oracle.

## AI/provider caveats

For AI extraction, generated tests should cover deterministic behavior guarantees (unsupported media, output schema, evidence requirements, tenant context, authorized model/config selection and failure propagation). Quality metrics require a separate dataset/grader and may have probabilistic confidence intervals. A hermetic compiler test must not demand deterministic exact prose from an LLM.

## Offline fixture injection

Use product-declared harness controls; mock network transports and provider responses at the authorized adapter boundary. A success result from the fake provider only proves wiring/contract handling, not real provider correctness. The suite must be able to test the generated node at the Gate/API surface, not just the fake adapter in isolation.

## Method-complete path

Generated test → declared driver factory → independently constructed node → exact Gate action or port fixture → observed actual result/effect record → source-derived assertion → receipt. A bypass that evaluates a literal JSON object and calls it a test of the generated node does not satisfy acceptance.

## v1.2.0 sequencing

The conformance driver is bound in the compiled closure before execution, but the independent runner receipt exists only after a test run. The driver is product-owned and cannot define expected values from SUT outputs. The compiler must not import or run product code inside its production package.
