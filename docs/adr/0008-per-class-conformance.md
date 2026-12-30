# ADR-0008: Per-class conformance — one profile and one fixture-case set per conformance class

## Status

Proposed (candidate). Source: campaign L9-NODE-PIPELINE-01, lane M2. Operator decision
(2026-11-12): "one fixture profile per node class; CONFORMANCE owns their content". Contract change:
the product lock and the conformance closure gain a per-class shape. The single-profile and
single-fixture-document shapes are unchanged, byte for byte. Nothing here admits a profile.

## Context

A node with several conformance classes (State: `core`, `capability`, `runtime`, `adapter`)
declares one fixture profile and one fixture-case set per class. l9-conformance publishes the four
State class profiles (PR #5, `e273995`, all `status: candidate`). At 0.16.1 the compiler could
not express that:

1. `product/rehearsal.py` refused more than one `fixture_case_refs` document
   (`fixture_case_documents_not_one: "2 documents; combining several is not defined"`), so
   `birth-closure` exited 2.
2. `compile_product` required `set(profile_refs) <= {resolved_product_closure.conformance_profile
   .semantic_ref}`. The lock binds exactly one profile, so four profile refs never satisfied
   `conformance_profile_coordinate_bound`. The derived lock written by `product-lock` carried no
   `resolved_product_closure` at all, and re-running `product-lock` could not change that.

Probe of State at `l9-wip da3f4bc`: 41 of the 74 fixture cases cite laws that the profiles assign to
more than one class. A set therefore cannot be a closed partition of cases and laws. It owns its
laws, and its cases may cite laws of other sets.

## Decision

### Lock: one coordinate per profile ref

`resolved_product_closure.conformance_profiles` is a list with one entry per declared profile ref:

| Key | Meaning |
| --- | --- |
| `semantic_ref` | the profile id (`l9.fixture-profile/...@N`), one of the topology's `conformance.profile_refs` |
| `conformance_class` | the class the profile document itself declares |
| `owner_repository` | `Quantum-L9/l9-conformance` |
| `owner_revision` | the exact owner commit the profile was read at |
| `path` | the materialized bytes, relative to the lock and inside the lock directory (`conformance/<file>`) |
| `digest` | `sha256:` of the raw profile bytes |
| `authority_status` | always `candidate_not_admitted` |

The entry has exactly these keys. The compiler gate keeps its two check names:

- `conformance_profile_coordinate_bound` holds when every entry is well-shaped, the refs are unique
  and equal `profile_refs`, the classes are unique and equal `required_classes` (when declared),
  every path stays inside the lock directory, every `authority_status` is `candidate_not_admitted`,
  and the lock does not also carry the single `conformance_profile`.
- `conformance_profile_artifact_current` holds when every file exists, hashes to its `digest`, and
  the document's `id` and `conformance_class` equal the binding's.

The manifest records `conformance.resolved_profile_bindings` (class order) and
`provenance.conformance_profile_paths`. `conformance.resolved_profile_binding` is `null` in this
form. A lock with the single `conformance_profile` produces exactly the 0.16.1 manifest, and neither
new key appears.

`product-lock --conformance-root R --conformance-revision C` resolves each declared profile from the
owner's git object store at `C`. Every object is verified against its own id, the same way
`.github` catalogs are. The catalog `catalog/INDEX.yaml` must name the profile exactly once. The
bytes must hash to the catalog digest, and their `id`/`conformance_class` must equal the catalog's.
Two profiles may not share a class. The lock writes the bytes under `conformance/` and records the
coordinates. Supplying only one of the two flags is refused. Any failure writes nothing.
`verify_product_lock` accepts `resolved_product_closure` as the only optional derived-lock key, with
`conformance_profiles` as its only content, and re-runs the checks above
(`conformance_profiles_coordinates`, `conformance_profiles_artifacts`).

### Fixture-case sets: one per class, combined deterministically

The topology keys a set by naming `conformance_class` and `profile_ref` on its `fixture_case_refs`
entry (`{conformance_class, profile_ref, ref, digest}`). Unkeyed entries keep the 0.16.1 rule:
exactly one document.

Keyed sets are refused, fail closed, when any of the following holds:

- an entry has no class (`fixture_case_set_class_missing`);
- a class is not in `required_classes` (`fixture_case_set_class_undeclared`);
- a class has two sets, or a profile is carried by two sets (`fixture_case_set_duplicate`);
- a declared class has no set (`fixture_case_set_missing`);
- a profile is not in `profile_refs` (`fixture_case_set_profile_undeclared`);
- a profile is bound by the lock to another class (`fixture_case_set_profile_class_mismatch`).

Each set is resolved through the RepositorySpec on raw bytes and digest-bound.

Combination (`rehearsal.combine_fixture_sets`) works as follows:

- Sets are taken in `required_classes` order.
- `law_index`, `fixture_cases` and `unresolved` are concatenated in that order.
- Every other block must be identical in each set that carries it, and is carried once.
- Refused: a law or case owned by two sets (`fixture_case_set_law_duplicate`,
  `fixture_case_set_case_duplicate`), an `unresolved` entry naming a case of another set
  (`fixture_case_set_unresolved_foreign_case`), a differing block
  (`fixture_case_sets_block_differs`), and a malformed set.

A case may cite any set's laws. A law's obligation is witnessed by every case that cites it, exactly
as in a single document.

The combined document is lowered once (Stage 8, every law verified on its declared source). It
becomes one fixture IR, one conformance IR whose `fixture_profile` is `declared` with every class
profile ref, and one pytest/v2 suite.

### Closure: `fixture_case_sets`

For keyed products, `l9.conformance-closure/v1` gains `fixture_case_sets`, in class order, with one
entry per class:
`{conformance_class, profile_ref, fixture_case_ref, fixture_case_digest, case_ids, law_refs,
profile_digest, profile_owner_repository, profile_owner_revision, authority_status}`.
`authority_status` is `candidate_not_admitted`. A conformance runner maps an obligation to its class
through `governing_refs` ∈ `law_refs`. Every other closure key is unchanged. A single-set closure
carries no new key.

## Consequences

- State can declare its four class profiles and four fixture-case sets. `product-lock` binds them,
  and `birth-closure` builds one closure that records each set and profile digest.
- Admission is not loosened. The lock and the closure record `candidate_not_admitted` for every
  profile, and a lock that claims anything else fails the coordinate check (L9-PROMOTION-001,
  L9-DERIVED-001).
- `owner_revision` is provenance that is verified when the lock is generated. Later verification
  re-checks the materialized bytes, not the owner's object store.
- Residual: there is no per-obligation class field inside the conformance IR. Its candidate schema
  is bound byte-exact (`l9.binding/conformance-closure@1`), so the class mapping lives in the
  closure.

## Amendment, 2026-12-30

`authority_status` is no longer always `candidate_not_admitted`. A lock says `admitted` for a profile that the pinned
release's ledger holds under exactly its digest ([ADR-0035](0035-profile-status-from-the-ledger.md)).
