# SCE-G8-NODE-LINT: compiler-generated node code passes the Core Ruff preset

Campaign CONV-STATE-12-10. CTO session_01X2K62KxJNhfSBtqFnq3fxs. The ruling is CTO ANSWER B16-Q2 =
option 2, under settled decision CNV-16: one coherent qualified compiler, and corrections needed to
make the release qualifiable are in scope. Base: `main` @ `00310d56b1c53825fa1f7ecc06286d592c43d1aa`.

## Defect

O1 option B commits a node's generated package into the consumer repository (l9-state
`node-image/`). There, `make check` runs `ruff check .` and `ruff format --check .` (l9-state
`Repo.mk:18-19`) under the Core python-tooling preset:

- source: l9-ci-core `presets/python-tooling/ruff.toml`;
- line-length 100, target py312;
- lint rules `E`, `F`, `B`, `I`, `UP`, with E501 ignored;
- Ruff pinned at `ruff==0.16.1` (`requirements-ci.txt`).

Measured on the compiler's own State output at `00310d5`, the same bytes as `c45df60` and v0.20.0:

- `ruff check`: I001 (unsorted imports) in `src/l9_state_node/__init__.py:3`, `asgi.py:7` and
  `composition.py:8`;
- `ruff format --check`: all three files would be reformatted.

Cause: `render_python` printed the generated ast with `ast.unparse`
(`src/l9_semantic_compiler/passes/python_node.py:1043` at base). That output has single quotes, no
wrapping, no isort sections and no formatter blank lines, so it can never be formatter-stable.

The existing pipeline runs no formatter. `grep -rn "ruff\|black" src/` finds only the Repo.mk text
that `node_birth.py:511-514` emits for the node repository. So the fix is in emission, not a
post-hoc formatter run, as the lane brief requires.

## Fix (write paths: `python_node.py`, `tests/**`, `Repo.mk` fast list, this document)

### Emitter

`ast.unparse` is replaced by a deterministic emitter in `python_node.py` (section "Emission"). It
prints exactly the ast the existing builders return, in the Core preset's layout:

- **Imports:** isort sections in Ruff's default order: future, standard library, third party,
  first party, local folder.
  - Straight imports come before from-imports. Modules are sorted case-insensitively and naturally.
    Members follow `order-by-type` (CONSTANTS, Classes, others).
  - A from-import longer than 100 columns is wrapped one member per line with a trailing comma.
  - First party means the node distribution's own packages: the generated package plus the
    top-level packages of the bound inbound and `kind: product` runtime modules. In every consumer
    those live under `src/` (INCLUDE_VERIFIED_BOUND_SOURCE packaging), which is how Ruff resolves
    first party (default `src = [".", "src"]`, matched by module path). The standard library is
    `sys.stdlib_module_names`, and everything else is third party.
- **Layout:**
  - double quotes, unless that adds escapes;
  - Black's right-hand split at a line's last bracket;
  - delimiter split with a magic trailing comma;
  - a split literal (tuple, dict) with a comma is always exploded, while call arguments and
    parameters stay joined when they fit;
  - a group with one non-tuple item splits that item;
  - optional parentheses only where they make a value fit.
- **Blank lines:** one after the module docstring and between import sections, one after the
  imports, two around top-level functions, and a one-line docstring closed on its own line.

Template change: `_init_module`'s docstring no longer ends in `\n`. Ruff keeps a one-line
docstring's closing quotes on the same line. Changing the template keeps the emitted constant equal
to the built one, instead of letting the emitter alter a docstring.

Unsupported ast nodes are refused with `RenderFailed`, never approximated. `render_python` still
compiles every module before returning it.

### Semantics unchanged

- `tests/test_python_node_lint.py::test_emitted_source_is_the_builders_ast_exactly` parses each
  emitted module and compares it with the builder's ast for the State payload and a stressed payload.
  The comparison is every non-import statement `ast.dump`-equal, and imports equal as a set, because
  isort fixes their order.
- State node-build on l9-state `70aa788` with `--authority-root` and `--birth-ready` (scratch run)
  gives `implementation_ir_digest` `sha256:fc25a979f1e987d69c435f24095ae7eedbe728025e2df420fa5404445fe258e8`
  and `manifest_digest` `sha256:75059e74fd30aeef9a8d9411b33d8184d0907dceadca4ba38dab244aa81e1435`.
  Both are unchanged, and the run is `birth_ready`.
- `Dockerfile` (`e31568b8…`) and node `pyproject.toml` (`c6bdd40a…`) are unchanged.
- Only the three generated modules' bytes move:

| File | before (`00310d5`) | after |
|---|---|---|
| `src/l9_state_node/__init__.py` | `af7780bd…` | `5b19c06332aed1d73f0d2dfcdac9e1ddab59ae5f9ffa9dbd3a3eafdd93ccdfb2` |
| `src/l9_state_node/composition.py` | `2580b846…` | `bee71c2c567e99ffd75b335015894fd0be14b8225e3840381660418da90dbdd4` |
| `src/l9_state_node/asgi.py` | `15df5b8c…` | `8e12ecec14682f520ea38b131d7faf47c38e8037efc089c1f0606f8ef71a84c9` |

Consumers that pinned the old bytes must re-pin at R1, as l9-state's O1 plan already requires
(`docs/campaigns/state-first/DEPLOY/O1-PACKAGING-DRAFTS.md` in l9-state). Committed historical
evidence under `docs/evidence/**` and `docs/release/**` records past runs at their own compiler
revisions and is not rewritten.

### Acceptance in the consumer layout (scratch)

Setup: l9-state `origin/main` archived, with the State node output copied to `node-image/src` and
`node-image/pyproject.toml`. l9-state's own lint, `ruff check .` and `ruff format --check .` with
ruff 0.16.1, then reports "All checks passed!" and "121 files already formatted".

## Tests

New module `tests/test_python_node_lint.py`, registered in `Repo.mk` `repo-test-fast`, about 7 s.
The Core preset is vendored byte for byte at `tests/fixtures/core_python_tooling/ruff.toml`, from
l9-ci-core `c0e7cd53bad52bd074d79207f213eee8bea83a55`. Its sha256
`af57d8354e87724ef053ce890c4b220d2e7669e76fa2799df4e799a7c79784c7` is asserted, so the fixture cannot
be silently weakened. Ruff's version is asserted equal to the `requirements-ci.txt` pin.

The tests:

- `test_state_node_modules_pass_the_core_ruff_preset`: the State birth package, generated modules
  plus bound sources laid out under `src/`, passes `ruff check` and `ruff format --check`.
- `test_second_node_modules_pass_the_core_ruff_preset`: the materially different ledger node passes
  the same checks. It caught the literal-explode rule.
- `test_stressed_payload_still_passes_the_core_ruff_preset`: a second inbound with long names, extra
  long actions and a long product ref.
- `test_generated_modules_are_byte_identical_across_two_runs`.
- `test_emitted_source_is_the_builders_ast_exactly` (three modules).

Existing expectations updated, each only where the bytes or seam demonstrably changed:

- `tests/test_python_node.py::test_altered_output_fails_verification`: the mutation removed
  `'state.get', ` from the `ast.unparse` text, which no longer occurs. It now removes the emitted
  line `    "state.get",\n` and asserts that the text really changed, so the RevisionMismatch it
  expects still follows a real alteration.
- `tests/test_python_node.py::test_n18_generated_source_syntax_error_fails`: it patched
  `python_node.ast.unparse`, which the renderer no longer calls. It now patches the emitter seam
  `python_node._emit_module` to return invalid source, keeping the assertion that `RenderFailed` is
  raised.

## Validation run

| Run | Result |
|---|---|
| `test_python_node.py`, `test_python_node_lint.py`, `test_node_birth.py`, `test_node_packaging.py`, `test_node_output_attestation.py`, `test_node_deploy.py`, `test_node_docs.py` | pass (2 skips: the runtime smokes that need `L9_GATE_RUNTIME_PYTHON`) |
| `test_acceptance_l9_state.py`, `test_birth_closure.py`, `test_birth_ready.py`, `test_harness_roots.py`, `test_node_distribution.py`, `test_node_lifecycle.py`, `test_node_repo_contracts.py`, `test_ci_selection_guard.py` | pass |
| `ruff check`, `ruff format --check` (changed files), `mypy` | pass |
| full suite | NOT RUN (gate). CI runs it |

Environment notes from this session, not product defects:

- `test_node_deploy.py::test_deploy_schema_pins_equal_the_owner_bytes_at_the_pinned_revision` needs
  the sibling l9-deploy checkout to contain `6a95731`. A depth-1 clone does not, so the commit was
  fetched before the run.
- `test_node_distribution.py::test_built_wheel_contains_exactly_the_planned_packages_and_modules`
  needs `pip` in the venv. A `uv venv` has none, so `pip`, `setuptools` and `wheel` were installed,
  as `repo-setup` would provide.
