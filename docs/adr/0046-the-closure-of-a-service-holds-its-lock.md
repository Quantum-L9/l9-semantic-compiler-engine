# ADR-0046: The closure of a service holds its dependency lock

## Status

Proposed. Source: campaign SCE-FULL-PRODUCT-REALIZATION-01, lane CORE-SERVICE-TREE, 2027-01-01. Decided by the coordinator in SCEF-M297.
It extends [ADR-0032](0032-the-conformance-closure-of-a-service.md) and [ADR-0037](0037-deploy-files-of-a-service.md). No semantics change.

## Context

- A service runs from four things: its compiled package, its own source, the packages it consumes and its locked dependencies. The
  closure bound the first three. So nobody could install from it what the service runs from.
- `l9-conformance` closes the fields of `l9.conformance-closure/v3`, and refuses a new one. It also refuses a subject file outside the
  product's packages. It takes any file that the package manifest lists with its digest. Each was tried against its `main`, `6b7bd968`.

## The joined tree (normative)

**The joined tree of a service is its package with its subject laid over the import root.** Take every file listed in
`emission.artifacts` of the package manifest, at its `path`. Then put every file of the subject manifest at
`<import root>/<path>`, where the import root is `emission.package_layout.package_dir[""]` of the package manifest. A file that is in
both must have the same bytes, and one that has not is refused. Nothing else belongs to the tree: not the package manifest and not the
compilation receipt. Every file must have its listed digest before the tree is used.

**Every path stays inside.** A file path is relative to the joined tree and a directory is relative to the closure. One that is absolute,
has a `..` segment or goes through a symbolic link is refused, and nothing is read or written there.

These are the fields a program reads, all from the closure directory:

| What | Field |
| --- | --- |
| the package and its digest | `closure.json`: `package.dir`, `package.manifest_digest` |
| the package manifest | `<package.dir>/evidence/artifact-manifest.yaml`. Its digest is taken over the document as canonical JSON, not over the bytes of the file |
| the files of the package | there: `emission.artifacts[].path` and `.digest` |
| the import root | there: `emission.package_layout.package_dir[""]` |
| the lock | there: the entry of `emission.artifacts` with `classification: product_supplied` and `path: uv.lock`. Without one, the service has no lock |
| the distribution and the entrypoint | there: `emission.installable_artifact.fields.package_identity.value`, and the module `asgi` of `emission.import_package` with the factory `build_app` |
| the product's source and its digest | `closure.json`: `subject.dir`, `subject.manifest`, `subject.manifest_digest` (over the bytes of the file); in that file `files[].path` and `.sha256` |
| every consumed package | `closure.json`: `consumed_packages[].dir` and `.manifest_digest`, as for the package |

**`subject.manifest_digest` and `package.manifest_digest` together identify the joined tree.** There is no third digest. One changed byte
in the package, the source or the lock changes one of the two.

**A probe installs the consumed packages from the closure, and everything else from the lock by its hashes.** The lock names a consumed
package too, at the same version. That the distribution in a registry has the content bound here is not shown by anything in the
closure.

## Decision

1. **The package of a service also holds the product's `uv.lock`**, as the product wrote it. The package manifest lists it with its digest
   as `product_supplied`. The closure stays version 3 and gets no new field.
2. **Nothing takes it for the compiler's output.** `package-build` names it under `product_supplied` and not under `generated`. The
   evidence about the subject does not list it, and a changed lock is refused as "the product's own file".
3. **`package-build` copies the lock and does not judge it.** A product has to build against a new package before it can lock again. Only
   a lock that is not text is refused there.
4. **`birth-closure` judges it** and refuses, under the stage `lock`:
   - `source_differs_from_revision`: it is not the lock of the named commit, or only one of the two holds one;
   - `dependency_lock_not_readable`;
   - `dependency_lock_holds_another_version`: it does not hold a consumed package at exactly the version the service was compiled
     against.
5. **Without a lock the closure is written.** The open item `packaging.dependency_lock` says that the product supplies the file. The
   compiler writes none. Nobody can decide then whether the service runs by itself.
6. **A stage store counts the lock of a service as an input.** A package recorded with another lock, or with none, is refused as
   `predecessor_stale`.

## Consequences

- The package of a service with a lock has a new manifest digest, and every new lock gives another. That is meant: the service that runs
  is another one. A consumer of such a package builds again, as after any change of it.
- The package of a consumed service would hold that service's lock. It is not the lock of the consumer. Only the one in `package.dir`
  counts.
- A dependency and a node keep their bytes. The lock of a dependency is not what its consumers install. That of a node is bound by its
  Dockerfile.
- Step 1 of the service run in `SERVICE-CONFORMANCE-SPEC.md` asks for a digest of the joined tree. Its evidence states the two above.
- Two versions are compared as PEP 440 defines equality, with epoch and local version, and not as text. A lock holds `2027.1.1` for a
  package that declares `2027.01.01`. The exact pin of a consumed package in the RepositorySpec is compared the same way.
- The test that installs and starts the joined tree uses a stand-in for the server, so that it needs no network. It shows that the
  closure is complete. It is no proof of conformance.
