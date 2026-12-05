# l9-semantic-compiler v0.19.0: release notes (draft)

Status: **DRAFT.** This is prepared before lane DEP-C merges. Section 1 states what DEP-C's lane
brief specifies. Each claim in it is checked against the merged DEP-C diff and its tests when
`main` is merged into the release branch, and this status line is removed then. The tag, the
GitHub release and any package publication belong to the CTO after audit PASS and required CI at
the exact merged revision. This document authorizes none of them.

Version: `0.19.0` (`pyproject.toml`, `SemanticCompiler.version`)
Previous formal release: none. This is the first. Consumers have pinned exact commits; the
factory (`l9-repo-template`) pins `6fa635d` in the interim, and that pin is the rollback.

Authority revision: `Quantum-L9/.github@95015fcb19fa5125073d38b1f706088676853598`

That is `_CANONICAL_AUTHORITY_REVISION` in `src/l9_semantic_compiler/product/compiler.py`.
`tests/test_release_identity.py` fails if this line, the CHANGELOG section or the compiler
disagree.

## 1. Dependency machinery implemented in this release

Implemented by lane DEP-C (`passes/binding_selection.py`, `product/birth_closure.py`), per its
brief:

- **Kind-aware binding selection.** Target-binding selection is keyed on the product kind. A
  `node` product selects exactly as in 0.18.0. A `dependency` product is resolved against the
  bindings the pinned catalog declares for that kind.
- **Kind-aware birth closure.** `birth-closure` computes its requirement record per product kind
  instead of assuming a Node.
- **Typed refusal shape.** A `dependency` product with no applicable target binding is refused
  with a typed refusal. It is not resolved, defaulted or born. Its fields are recorded here from
  the merged DEP-C code: _filled at DEP-C merge_.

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

## 4. Node realization is byte-identical to 0.18.0

Node output is unchanged apart from the compiler version stamp. This is proven in
[`NODE-IDENTITY.md`](NODE-IDENTITY.md), with the record in [`node-identity.json`](node-identity.json).

Method: four node cases (State `node-build`, State `node-build --birth-ready`, State ec92985
`repo-contracts`, content-to-record `product-lock` + `product-build`) run over one frozen input set
with the `6fa635d` compiler and the release-head compiler, into the same output path. The outputs,
exit statuses, stdout and stderr are compared byte for byte.

- With the base's `SemanticCompiler.version` literal set to `0.19.0`, all 158 compared files are
  byte-identical.
- Without that change, the only differences are the named `compiler_version` / `version` fields
  and the digests whose preimage contains them. No clock field exists on these paths.

The draft run was at pre-DEP-C head `bc19c3f`. It is re-run after DEP-C merges, and this section
then cites that run.

## 5. Reproducible artifacts

The wheel and sdist are byte-reproducible from a commit. The F02 shadow compile had found the wheel
zip bytes differing across rebuilds.

- Build backend pinned exactly: `setuptools==80.9.0`, `wheel==0.45.1`.
- `tools/release_build.py` builds twice from `git archive` exports. It sets `SOURCE_DATE_EPOCH` to
  the commit time and writes the sdist as a canonical archive (sorted members, every mtime equal to
  `SOURCE_DATE_EPOCH`, uid/gid 0, empty owner names, gzip header mtime `SOURCE_DATE_EPOCH`, no file
  name). The record (`l9.semantic-compiler.release-build/v1`) carries both builds' sha256 and
  `identical`.
- The release digests are recorded from the merged revision by the CTO at tag time: _filled at tag_.

## 6. Other changes since 6fa635d

Everything under `## 0.19.0` in `CHANGELOG.md`: birth-ready acceptance (ADR-0010), node runtime
lifecycle, `--source-root` bounding, the deploy-coordinate vocabulary, the content-to-record
specimen.

## Downstream

- `Quantum-L9/l9-repo-template`: move from the `6fa635d` exact-commit pin to tag `v0.19.0`. Its
  bump PR is opened after the tag exists, never before.
- Rollback: re-pin `6fa635d`.
