# ADR-0045: The compiler names its own source

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane TRIAL-IDENTITY, 2027-01-01. No semantics change and no file of a build
changes. It extends [ADR-0043](0043-a-stage-given-to-the-next-command.md).

## Context

- Every commit between two releases states the version of the last one. Two working copies of `0.26.0` that compile differently looked
  the same to a reader of their output.
- The stage store compared the version, so a package that one of them recorded was taken by the closure of the other.

## Decision

1. **The compiler's identity is its version and a digest of its own source.** The digest is over the relative name and the bytes of every
   file in the package `l9_semantic_compiler`, code and packaged data. Left out are `__pycache__`, compiled modules and names that begin
   with a dot. Every other file counts, so a new sort of packaged data is never left out unseen. The path of the package is not in it:
   a checkout, a copy and an installed wheel of one source have one digest (`engine/source_identity.py`).
2. **It is printed and not written.** `product-build`, `implementation-build`, `node-build`, `package-build` and `birth-closure` print
   `compiler_source` in their report. A refusal has it where it has `unrealized_declarations`. `--version` prints version and digest.
   No manifest, receipt or other file of a build names it, so a build is reproduced by every compiler that gives the same bytes.
3. **It is in the key of the stage store**, and each record states it. `birth-closure --stage-store` refuses a record of another source
   as `predecessor_stale`, and `differs_in.compiler_source` holds both digests. The projection pipeline, which falls back when no
   checkpoint fits, makes such a stage again.
4. **These printed shapes stay as they are:** a refusal from before the product model, a refusal because of a missing input file, every
   refusal of `birth-closure` and of `product-build`, and what `node-build --birth-ready` prints. Each is asserted whole by a test, read
   by the birth factory or judged by its own reader. Who needs the digest there asks `--version`.

## Consequences

- A changed comment makes another compiler. A record is used for equal source, not for source judged harmless, as with the product's own.
- A record from before this decision states no source and is refused the same way. It stays readable. The package is built again.
- The digest does not cover the Python version or the installed dependencies, as the version did not.
- The files are read when the digest is first needed, not when Python imported them. Source that is edited while a command runs can
  give the digest of the new text.
- A file of the package that cannot be read is a damaged installation. The five commands refuse it by name before they write or
  clear anything, so the output of an earlier run stays.
- A file that an editor leaves in the package under a name without a dot gives another digest. That errs to the safe side: a stage is
  made again.
