# l9-semantic-compiler v0.19.0: release notes

This document is not authority. The tag, the GitHub release and any package publication belong to
the CTO, after audit PASS and required CI at the exact merged revision. Nothing here authorizes
them.

Version: `0.19.0` (`pyproject.toml`, `SemanticCompiler.version`)
Previous formal release: none. This is the first. Consumers have pinned exact commits; the
factory (`l9-repo-template`) pins `6fa635d` in the interim, and that pin is the rollback.

Authority revision: `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598`

That is `_CANONICAL_AUTHORITY_REVISION` in `src/l9_semantic_compiler/product/compiler.py`.
`tests/test_release_identity.py` fails if this line, the CHANGELOG section or the compiler
disagree.

## 1. Dependency machinery implemented in this release

Lane DEP-C (#107, ADR-0007 amendment 2026-12-05), checked against the merged code
(`passes/binding_selection.py`, `product/birth_closure.py`) and `tests/test_dependency_realization_seam.py`:

- **Kind-aware binding selection.** A catalog binding applies to a product when its
  `applies_to.product_kind` equals the product's kind. Technology and transport are read from the
  binding, not from constants (`TARGET_TECHNOLOGY` / `TARGET_TRANSPORT` no longer exist). With
  `--target-binding` omitted, exactly one applicable binding is selected and reported as
  `unique_applicable_catalog_entry` with the catalog revision and candidates. Several applicable
  bindings are refused as `AMBIGUOUS_SEMANTICS` with the candidate list, unless one is named
  explicitly. An explicitly supplied binding for another kind is refused, never used
  (`test_2_a_*_binding_supplied_for_*_is_refused_not_used`).
- **Kind-aware birth closure.** `birth-closure` runs the Node stage, strict birth-ready and the node
  artifact fields only for kind `node`. Any other kind is lowered under its own binding, without
  `node-build`, Gate transport or constellation identity, and is refused if it declares Gate
  actions.
- **Typed refusal shape.** A `dependency` against the admitted catalog (`95015fcb`) has no
  applicable binding and is refused at the binding stage. That is frozen for the l9-repo-template
  peer by `test_cli_dependency_refusal_shape_is_frozen`:
  - exit status `2`, `status: refused`;
  - `typed_failure: l9.semantic-compiler.error/UNRESOLVED_REFERENCE`;
  - `diagnostics` keys exactly `field` (`--target-binding`), `product_kind` (`dependency`),
    `revision` and `catalog_revision` (the catalog revision), and `pending_admission`
    (`Quantum-L9/.github#305`);
  - no `stage` key, and no `required_target`.
  The message names the kind, the revision and `Quantum-L9/.github#305`.
- The only Dependency binding the tests use is a test-only `synthetic_*` fixture. A test asserts it
  is unreachable from `src/`.

## 2. NOT admitted

No Dependency target binding exists in authority `Quantum-L9/.github` v3.47.0. The admission
request is `Quantum-L9/.github#305`, open. Until a binding is admitted there, every Dependency
compile fails closed with the refusal above. This release admits nothing and contains no real or
candidate Dependency binding.

## 3. NOT operationally verified

No Dependency has been realized, qualified or born with this compiler. Nothing in this release is
evidence that the Dependency path works end to end:

- The factory pin and activation for Dependency products are tracked at
  `Quantum-L9/l9-repo-template#82` and `#83`.
- Core conformance for the Dependency kind is tracked at `Quantum-L9/l9-conformance#13`.

## 4. Node realization is byte-identical to 0.18.0; birth-closure evidence gains G1-C fields

Proof: [`NODE-IDENTITY.md`](NODE-IDENTITY.md), record [`node-identity.json`](node-identity.json), run
at the merged release head. Four node cases (State `node-build`, State `node-build --birth-ready`,
State ec92985 `repo-contracts`, content-to-record `product-lock` + `product-build`) run over one
frozen input set with the `6fa635d` compiler, the head compiler, and the `6fa635d` compiler with only
its version literal set to `0.19.0`. All write into the same output path, and the trees are compared
byte for byte, including exit statuses, stdout and stderr.

- **The realized Node is byte-identical apart from the version stamp.** That covers the package
  (`build/node/**` and the generated Python), the ProductManifest, ImplementationIR and receipts,
  the conformance and fixture IR, the suite, and the ec92985 repo contracts. With the version equal,
  156 of 158 files are byte-identical.
- **Fields that change only through `compiler_version`:**
  - the version fields themselves: `compiler_version` (product manifest, ImplementationIR,
    conformance IR, fixture IR) and `version` (compilation and ImplementationIR receipts,
    `birth-requirements.json`, `closure.json`);
  - digests and identities whose preimage includes them, each equal once digests are masked:
    `manifest_digest`, `digest`, `receipt_digest`, `receipt_identity`, `implementation_ir_digest`,
    `target_ir_digest`, `artifact_manifest_digest`, `node_manifest_digest`, `ir_digest`,
    `fixture_ir_digest`, `closure_digest`, `product_manifest_closure_digest`, the closure entry
    `sha256`, and in `composition.py` / `asgi.py` the `IMPLEMENTATION_IR_DIGEST` constant and the
    `Generated by …` line.
  The per-artifact table is in NODE-IDENTITY.md. No clock field exists on these paths.
- **Not byte-identical: the two remaining files are birth-closure evidence, not the Node.** They are
  `closure.json` and `birth-requirements.json` of a `--birth-ready` build. W4-STATE G1-C (#106) adds
  `driver_factory.data_files` to the first and the typed unknown `harness_data_files_undeclared` to
  the second. Nothing else in them differs.
- DEP-C itself leaves Node selection and the node closure byte-identical (its own
  `test_1_node_*` tests, at equal compiler versions).

## 5. Reproducible artifacts

The wheel and sdist are byte-reproducible from a commit. The F02 shadow compile had found the wheel
zip bytes differing across rebuilds.

- Build backend pinned exactly: `setuptools==80.9.0`, `wheel==0.45.1`.
- `tools/release_build.py` builds twice from `git archive` exports. It sets `SOURCE_DATE_EPOCH` to
  the commit time and writes the sdist as a canonical archive (sorted members, every mtime equal to
  `SOURCE_DATE_EPOCH`, uid/gid 0, empty owner names, gzip header mtime `SOURCE_DATE_EPOCH`, no file
  name). The record (`l9.semantic-compiler.release-build/v1`) carries both builds' sha256 and
  `identical`.
- Record at release-branch commit `5d0ca26` ([`release-build.json`](release-build.json)). Two
  independent runs produced byte-identical records, each with `identical: true`:
  - wheel `l9_semantic_compiler-0.19.0-py3-none-any.whl`
    `sha256:77303fdd4163108f48ebc060ec5e934482a9ac842a9e559af85b64ad2a708fa1`
  - sdist `l9_semantic_compiler-0.19.0.tar.gz`
    `sha256:e04546ed624293b191a4c822f0408971b941feb8f69ffa378fa9d13d2c973ad0`
  - toolchain: Python 3.13.18, pip 26.2.2, setuptools 80.9.0, wheel 0.45.1.
  The tag's own digests are recorded by re-running `tools/release_build.py --revision v0.19.0` at
  the exact merged revision. That is the CTO's step at tag time.

## 6. Other changes since 6fa635d

Everything under `## 0.19.0` in `CHANGELOG.md`: birth-ready acceptance (ADR-0010), node runtime
lifecycle, `--source-root` bounding, the deploy-coordinate vocabulary, the content-to-record
specimen.

## Known non-required check results

- `pip-audit` (non-required) fails: Core G9,
  [Quantum-L9/l9-ci-core#432](https://github.com/Quantum-L9/l9-ci-core/issues/432). The audit runs
  when a pull request changes a dependency manifest, and it reports "audit incomplete" for a
  changed `pyproject.toml` in a repository with no root lock. This release changes `pyproject.toml`
  only for the version and the exact build-backend pin; `[project].dependencies` is unchanged. Per
  the campaign ruling (#98), no root lock is added and Core is not changed here.
- The required check, `Analyze (central Core)`, is green.

## Downstream

- `Quantum-L9/l9-repo-template`: move from the `6fa635d` exact-commit pin to tag `v0.19.0`. Its
  bump PR is opened after the tag exists, never before.
- Rollback: re-pin `6fa635d`.
