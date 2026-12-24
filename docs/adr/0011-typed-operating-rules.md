# ADR-0011: Typed operating rules compiled into agent documents

## Status

Proposed (candidate). Source: campaign COMPILED-REPOSITORY-CONVERGENCE-01, stage 2 (operator
decision, 2026-12-22: "Typed rules in compiler").

Extends [ADR-0005](0005-compiled-node-documentation.md). Product prose stays available and
unchanged.

## Context

A repository's agent instructions are rules with owners, not free text. ADR-0005 carries them only
as one opaque prose region: nothing notices a duplicated rule, a superseded rule that is still
stated, or a pointer to a deleted file. `CLAUDE.md` could carry no repository rule at all, and its
digest was not recorded, so a hand edit was visible only to a full recompile.

## Decision

- A repository may declare **one** rules file: a `source_surfaces.authoritative.<group>[]` entry
  `{path, semantic_role: compiled_operating_rules}` under a declared
  `repository_structure.documentation_roots` entry. This is the declaration form ADR-0005 uses for
  prose; no RepositorySpec field is added.
- The file declares `schema: l9.operating-rules/v1`, ordered `sections` (`id`, `title`) and ordered
  `rules`. A rule has:

  | Field | Meaning |
  | --- | --- |
  | `id`, `section`, `documents` | Identity, declared section, and `AGENTS.md` and/or `CLAUDE.md` |
  | `statement` | The instruction, stated here |
  | `topic` + `authority` | Instead of a statement: what to read, and the file that owns it |
  | `authority` | `path` or `path#text`; the path must exist and the text must occur in it |
  | `supersedes` | Ids of retired rules this one replaces |

- The compiler copies text. It does not merge, rank, infer or paraphrase rules.
- Refused, naming the rule: unknown fields, duplicate YAML keys, ids or texts, an undeclared or empty
  section, another document, both or neither of `statement` and `topic`, a `topic` without an
  `authority`, an authority that is absent or escapes the repository, a superseded id still
  declared, a comment marker in text, and two rules files.
- Each document records the source path and the digest of **its own** rules, so editing a rule
  changes only the documents that rule names (and the index that records their digests).
- When a rule names `CLAUDE.md`, that document is compiled like the other four and replaces the
  plain `l9.binding/repository-agent-claude@1` markdown. The binding's validation command and
  prohibitions are still taken from it. Its digest joins `compiled_documents`.
- A Node repository that names `CLAUDE.md` is refused: whether a Node gets one is still undecided.

## Consequences

- A repository that declares no rules compiles byte-identically, `CLAUDE.md` included.
- `compiled_documents` may now hold a fifth entry, `CLAUDE.md`, only for a repository that opts in.
  A consumer that accepts exactly four names refuses that index until it is updated. Repo
  Template's birth installer is one; it fails closed.
- `l9.operating-rules/v1` is compiler-owned and `candidate_not_admitted`. Adoption by
  `Quantum-L9/.github` is a separate admission.

## Evidence

- `src/l9_semantic_compiler/passes/operating_rules.py`; `passes/node_docs.py`
  (`declared_operating_rules`, `render_claude`); `passes/node_birth.py`; `product/compiler.py`
  (`_compiled_document_files`); `repo_contracts.py` (`OPTIONAL_COMPILED_DOCUMENTS`)
- `tests/test_operating_rules.py`; unchanged goldens in `tests/test_node_docs.py`
