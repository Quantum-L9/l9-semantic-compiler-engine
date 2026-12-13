# C1 SCE-PROVENANCE: the compiler reads product-authored provenance (CNV-17, surgical)

Campaign CONV-STATE-12-10, lane C1. **Admitted:** CNV-17 (Semantic Foundation v3.57.0 subject 2) was
admitted at `Quantum-L9/.github` `f2e8d0a54562749d16c6aec70a062b09616b8951` (merge of #391,
2026-12-12, ADR-048; packet `docs/semantic-foundation/v3.57.0/admission-decision.json`, verified
ADMITTED by the packet runtime). `ADMISSION.status` is `admitted` and the class applies without
the gate. The ledger bytes at the admission commit equal the candidate's. Based on
main (`00310d5`). No release, no version bump, nothing under the pin, the lock or
`authority/admitted` (B12 owns them).

First published as #174, stacked on #172 (B12 SCE-REPIN), which carried #172's commits into its
scope. Per CTO DIRECTIVE B9 (overlap removal) it is republished from main with the same C1 content:
C1 does not depend on the re-pin (the provenance code and its anchors in `compiler.py` are identical
on main and on #172's head; only the authority pin differs, and C1 does not read it).

## Source subject (admitted v3.57.0; candidate provenance below)

**Bound release candidate (CTO DIRECTIVE B9):** the combined Semantic Foundation v3.57.0,
Quantum-L9/.github#369, head `d8ad1454894df20046941ca3c7f4dc93a0ca067a` (ADDITIVE SUCCESSOR
CANDIDATE, not admitted; measured against main `e2e0bab`). CNV-17 is its subject 2; subject 1 is
fixture-ir@2 (lane C2). Byte identity with the #359 candidate is proven: the `+`/`-` lines of
`git diff e2e0bab d8ad145 -- semantics/artifact_model.yaml semantics/vocabulary.yaml` equal those of
#359's `records/registration.diff`, and both files have exactly that diff's post-image blobs.

| Field | Value |
|---|---|
| `semantics/artifact_model.yaml` | blob `8fc7018f228ca127d5b32f774e337d21466131f6`, sha256 `01a0bfaf27aac04bb13ad72e8b55e97a2aaac6e1d005884bbb383cf84f460b50` (equal to the release `HASHES.sha256` entry) |
| `semantics/vocabulary.yaml` | blob `768cb353cca322d6e9ca916a5854c1909c1cea8e`, sha256 `4c9ffb3e8bf6abeef16ee72e37ea9cfe997c28b66ede118c95d9e8c6693f28c9` (equal to the release `HASHES.sha256` entry) |
| Subject 2 (per `RELEASE_VALIDATION.md`) | `vocabulary_terms [product_authored_source]`, `canonical_sources [l9.source/artifact-model@1]`, subject digest `sha256:28c9e9dfcf64a35c7d529489aef11fc0db7b8b2818f649325c0661b8d917584a` (equal to #359's prediction) |
| Release subject (both subjects) | `sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90` |
| Release record | `docs/semantic-foundation/v3.57.0/HASHES.sha256` blob `a4ae18d68f9664be85111dfe180ff03e81651bbe` |

The origin candidate, read from a read-only `.github` clone (`git fetch origin pull/359/head`):

| Field | Value |
|---|---|
| Repository | `Quantum-L9/.github`, pull request #359 (FND-L2d) |
| Head | `621fe7c29e803ae247962dc0fca5aa3c6a2e6ea3` |
| Candidate pack | `docs/candidates/cnv17-product-authored-provenance/` |
| `README.md` | blob `3c2a368d59c493efa6909aa15ed60250df931051`, sha256 `0d500436a91208a7c0a733cd74a2441d425e9f69f0816866b7d58c70711ffa61` |
| `records/registration.diff` | blob `9f421e0313bf52ce7751350debf19b32959bbfa0`, sha256 `05ccd924f3f892348d5f1de3b8fe46c498a7644c2fbb919e6f9b63e6cfdd31d2` |
| `evidence/subject.json` | blob `5bf59a834de23768d5801fbb52666f4c76f83f59`, sha256 `bed126df0ae78930e44d4eb3ec30b24c187e98d0ddd10c477c68c01e05fbb15b` |
| `tools/witnesses.py` (reference reading) | blob `9a0497b733deda133bca6ff0140860d12fcb15d0`, sha256 `038888e61d476fe09b38a915ded9cd95a13c2757d083b47cfac833c9752f5ade` |
| Predicted subject (base `88f6f96`) | `vocabulary_terms: [product_authored_source]`, `canonical_sources: [l9.source/artifact-model@1]`, subject_digest `sha256:28c9e9dfcf64a35c7d529489aef11fc0db7b8b2818f649325c0661b8d917584a` |

The candidate adds `artifact_model.yaml#artifacts.product_authored_source` (`authority_class:
evidence`; required `repository, commit, product_topology_digest, path, digest, role,
declared_by`; roles from `repository_structure.{semantic,implementation,validation}_roots`; digest
basis `fixture_ir.schema.yaml#digest_bases.product_authored_file`; eight rules) and one vocabulary
term. Its section 5 assigns the engine two things: declare the typed nested grammar of the three
root fields, and let `_attested_paths` add records computed from the bound commit's bytes.

## Change

| Path | Change |
|---|---|
| `src/l9_semantic_compiler/passes/product_authored_source.py` | new. Engine-owned grammar `l9.semantic-compiler.grammar/repository-structure-roots@1` (each of the three fields, when declared, is a list of repository-relative POSIX directory paths). Role map. `bound_commit`: HEAD, whose committed `product_binding.topology.source_path` bytes must have the raw-byte digest `product_binding.topology.digest`, read with the compiler's existing verified git object reader (no subprocess). `product_authored_records`: a record per file that the compiler does not attest, that is committed at the bound commit, whose working bytes equal those committed bytes, and that exactly one role contains. Pending-admission gate `l9.semantic-compiler.gate/product-authored-source-pending-foundation-admission@1`. Admission record `ADMISSION` (`status: pending_admission`, the candidate coordinates above, `admitted_subject: None`): admission is data, held in the module like the other gates' constants. |
| `src/l9_semantic_compiler/product/compiler.py` | `declared_root_failures(..., *, product_authored_gate=None)`: when the class is admitted or the gate is given, the records join the attested set. Every reason, the judging order and the no-gate path are unchanged. New helper `_declared_root_files`. |
| `tests/test_product_authored_source.py` | new, 22 tests |
| `Repo.mk` | registers the test module in `repo-test-fast` |

### Lane-local decisions

1. **The bound commit is HEAD**, accepted only when HEAD's committed topology bytes match the bound
   digest, as the candidate's reference reading does. Anything else decides nothing (no records), so
   the root stays `unprovenanced_root`.
2. **No subprocess.** Committed bytes are read with `engine.registry._GitObjectStore`, the reader
   the compiler already uses for authority, which verifies every object against its id. HEAD is
   resolved from loose refs or `packed-refs`. Both loose and packed objects are tested.
3. **Activation.** While pending, only an explicit gate value applies the class; an unknown gate is
   a typed refusal (as in the other pending-admission gates). `compile_product` and the CLI pass no
   gate, so their `repository_structure_realized` is unchanged until the record says `admitted`.
   No CLI flag is added (surgical scope); on admission the CTO relays the subject, `status` becomes
   `admitted`, and `admitted_subject` records it. The record lives in the module, not in a packaged
   resource file: a first publication read it from `resources/`, and Core's
   `test_sce_gdr_01_baseline::test_product_build_reads_exactly_the_recorded_closure` caught the extra
   read on the no-gate path. Held in the module, the pending path reads exactly what it read before.
4. **Malformed grammar or ambiguity provenances nothing.** A grammar violation in any of the three
   groups yields no records (the roots keep failing as before); a file two roles contain gets no
   record. No new failure reason is introduced.
5. **Records are computed, never read.** No repository-authored list, header or manifest claim is
   consulted; compiler-attested paths stay compiled artifacts.

## Verification

- `tests/test_product_authored_source.py`: 22 passed.
  - positive: a State-shaped product (contracts/, src/, tests/) is realized under the gate, with the
    exact candidate record shape and roles (loose and packed object stores);
  - negatives: untracked file, bytes changed after the commit (digest mismatch), unbound topology
    digest, not a git repository, undeclared root (a committed `docs/` never gets a record, also when
    declared under an unmapped group), six malformed-grammar forms, a file in two roles, and a
    repository-authored claim file: each still fails or gets no record;
  - v1 unchanged: without the gate every hand-authored root still fails `unprovenanced_root`; with no
    declared roots nothing is judged; other reasons (`missing_root`, `empty_root`) are unchanged;
  - admission data: the record is `pending_admission`, bound to #369 (v3.57.0) at `d8ad145`, with #359 at `621fe7c` as the origin of the bytes, and the
    predicted subject; an unknown gate is refused.
- Every test module that exercises `declared_root_failures` or `repository_structure_realized`, plus
  `test_ci_selection_guard`, on main: 602 passed, 2 skipped. (Stacked on #172 the same set had 6
  failures in `tests/test_dependency_realization_seam.py`; they were #172's, identical on its head
  `a42aacf` without this change, and pass on main.)
- Full suite: NOT RUN locally (chat gate); Core runs it on this PR.

## Authority

Candidate only. This lane grants and claims no admission, release, merge or semantic authority.
Coding-agent projection `l9.projection/coding-agent-execution@1`, bundle `acbd296b0714`
(L9-AUTH-001, L9-DERIVED-001, L9-EVIDENCE-001, L9-PROV-001, L9-UNKNOWN-001).
