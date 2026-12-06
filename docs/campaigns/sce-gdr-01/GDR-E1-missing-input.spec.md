# GDR-E1 — A missing declaration input is a typed refusal (finding F2): specification

Campaign SCE-GDR-01, lane GDR-E1, builder. This repairs compiler-owned finding F2 of
[`SCE-GDR-01-W1.spec.md`](SCE-GDR-01-W1.spec.md) (§"Finding F2, specified").

## Defect

The finding was recorded at `product/compiler.py:1213`, revision `bdebb04`. On `main` at `9cd1739` the
same code is `_normalized`, `src/l9_semantic_compiler/product/compiler.py:1212-1215`. It reads a
declaration input through `load_document` (`engine/loader.py:21-23`), whose `Path.read_bytes()` raises
`FileNotFoundError` unwrapped. A missing topology, RepositorySpec or WorkflowSpec, or a missing
authority lock (read through `_load_yaml_mapping`) therefore reached the user as an untyped traceback.

## Acceptance criteria

1. Removing any one of the declaration inputs produces a typed refusal that names the missing path,
   with a stable error code, and no Python traceback reaches the user.
2. The error code reuses the compiler's existing failure vocabulary, cited by file:line.
3. Outputs and receipts for complete inputs are byte-identical.

## Decisions

- **Error code: `UNSATISFIED_PRECONDITION`, reused.** The compiler already has a typed convention for
  exactly this condition. `cli._require_node_inputs` (`src/l9_semantic_compiler/cli.py:112-134`) refuses
  missing declaration inputs with `UnsatisfiedPrecondition` (`engine/errors.py:88`). Its resolution text
  is "satisfy the reported compile precondition before retrying" (`engine/failures.py:20`), and its
  diagnostics carry `missing` (paths) and `inputs` (name → path). `tests/test_missing_node_inputs.py`
  pins that behaviour. The repair raises the same failure with the same diagnostics shape, so one
  missing-input condition has one code across the compiler. **This supersedes F2's proposed
  `UNRESOLVED_REFERENCE`, by CTO decision (CTO ANSWER, GDR-E1).** That code would have given one
  missing-input condition two codes, depending on whether `node-build`/`birth-closure` or
  `product-build`/`product-lock` reached it first.
- **Where:**
  - `_require_declaration_input` and `_missing_declaration_input` are new helpers in
    `product/compiler.py`. `_normalized` calls them before reading, and turns an `OSError` raised during
    the read into the same refusal, so a file removed between the check and the read is covered.
  - A file that is missing, a directory in the file's place, or a file without read permission all
    refuse the same way.
  - `compile_product` and `generate_product_lock` name each input:
    - `topology`
    - `repository_spec`
    - `workflow_spec`
    - `authority_lock`
  - Without `authority_root`, the lock is consumed directly, so its absence is a refusal. With
    `authority_root`, `verify_product_lock` still judges the lock, unchanged.
- **The contract catalog keeps its established contract.** A missing declared
  `contracts/compiler-core.yaml` was already handled without a crash: the manifest is left unresolved
  with `local_contract_catalog_valid: false`, pinned by
  `tests/test_product.py::test_missing_declared_contract_catalog_is_unresolved_not_a_crash`. The CLI
  treats it as optional (`OPTIONAL_NODE_INPUTS`, `cli.py:73`). It is therefore not turned into a
  refusal, and the new test asserts the existing behaviour.
- **Generic.** No product, path or input-specific branch was added. The same helper serves every
  input.

## CLI (`product-build`)

The `product-build` branch (`src/l9_semantic_compiler/cli.py:602`) called `compile_product` with no
`except SemanticCompilerError`, so the typed refusal still reached the user as a traceback. By CTO
decision, the write paths were widened to that one branch. It now prints the refusal through the
existing `_refusal` shape (`cli.py:146`) and exits 2, the same handling the `node-build`,
`birth-closure`, `implementation-build` and `product-lock` branches already use. Nothing else in
`cli.py` changed. A refusal writes no output directory, because `compile_product` refuses before
`write_product_build` runs.

## Verification

- `tests/test_sce_gdr_e1_missing_input.py`: 21 passed.
  - `compile_product` refuses each of the four inputs, whether missing or a directory, with
    `UNSATISFIED_PRECONDITION` and the exact path, deterministically.
  - `generate_product_lock` refuses each of its three inputs and writes nothing.
  - The `product-lock` and `product-build` commands exit 2 with the refusal document and no traceback,
    for each missing input. That includes F2's exact reproduction: `product-build` run from a directory
    with no `product-topology.yaml`.
  - A missing declared catalog stays unresolved.
  - Complete inputs build byte-identically across two runs, receipts included.
- The repo-test-fast selection passes. `tests/test_product.py`, `tests/test_acceptance_l9_state.py` and
  `tests/test_implementation.py` pass. The committed self-host artifacts stay byte-identical
  (`tests/test_selfhost.py`).
- Full suite: NOT RUN (CI).
