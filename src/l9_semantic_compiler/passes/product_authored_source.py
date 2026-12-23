"""Product-authored source provenance (CNV-17, surgical): ``artifact_model#product_authored_source``.

Foundation's CNV-17, first published as ``Quantum-L9/.github#359`` (head ``621fe7c``,
``docs/candidates/cnv17-product-authored-provenance``), released as subject 2 of the combined Semantic
Foundation v3.57.0 candidate ``Quantum-L9/.github#369`` (head ``d8ad145``) and admitted by the merge of
``Quantum-L9/.github#391`` at ``f2e8d0a54562749d16c6aec70a062b09616b8951`` (2026-12-12, ADR-048; the
same ledger bytes), declares one evidence class for a file the product repository authored itself:
hand-authored is not unprovenanced, and provenanced is not compiler-generated. This module is the
engine-owned half of that class:

* the typed nested grammar of ``repository_structure.{semantic,implementation,validation}_roots``
  (:data:`ROOT_GRAMMAR_REF`): each a list of repository-relative POSIX directory paths. Foundation
  leaves that grammar to the engine (``repository_spec.schema.yaml#nested_grammar``);
* the role map from the owner-declared root that contains a path: ``semantic_roots`` ->
  ``semantic_contract``, ``implementation_roots`` -> ``implementation``, ``validation_roots`` ->
  ``verification``;
* records computed from the committed bytes: a file is ``product_authored_source`` only when it is
  committed at the commit whose ``product_binding.topology`` digest is bound, and its working bytes
  equal those committed bytes. Its evidence is the repository-relative path and the raw-byte sha256
  of the committed file (``fixture_ir.schema.yaml#digest_bases.product_authored_file``).

The commit is read from the git checkout that holds the source root, which need not be the root
itself: a payload that is one subfolder of a larger repository is judged on that repository's
committed subtree. Provenance is a fact about committed bytes, so it does not depend on which
directory the engine was pointed at.

Nothing here reads a repository-authored list, header or manifest claim; a path the compiler's own
node manifest attests stays a compiled artifact; the class grants no authority and admits nothing.
Unattested, untracked, modified or digest-mismatched files stay unprovenanced, so
``repository_structure_realized`` is not weakened.

The class is admitted (Semantic Foundation v3.57.0, admission commit ``f2e8d0a5``), so its admission
record (:data:`ADMISSION`) says ``admitted`` and the class applies without a gate. The explicit
pending-admission gate (:data:`PRODUCT_AUTHORED_SOURCE_PENDING_ADMISSION_GATE`) is still accepted, and an
unknown gate is still refused; were the record ever ``pending_admission`` again, every caller without the
gate would see v1 behaviour. The record is data held in
this module, like the other gates' constants, so the pending path reads no input it did not read
before: a product build's read closure is unchanged until admission.
"""

from __future__ import annotations

import copy
import hashlib
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

from ..engine.errors import InvalidRequest, SemanticCompilerError
from ..engine.registry import _GitObjectStore

PRODUCT_AUTHORED_SOURCE_PENDING_ADMISSION_GATE = (
    "l9.semantic-compiler.gate/product-authored-source-pending-foundation-admission@1"
)
ROOT_GRAMMAR_REF = "l9.semantic-compiler.grammar/repository-structure-roots@1"
ARTIFACT_CLASS = "product_authored_source"
ADMITTED = "admitted"
PENDING = "pending_admission"

# Admission record of artifact_model.yaml#artifacts.product_authored_source (CNV-17). The class is
# Foundation's; this record only says whether the compiler may apply it. Admitted at Quantum-L9/.github
# f2e8d0a54562749d16c6aec70a062b09616b8951 (merge of #391, 2026-12-12; ADR-048; AdmissionDecisionPacket
# docs/semantic-foundation/v3.57.0/admission-decision.json, verified ADMITTED by the packet runtime):
# ``status`` is ``admitted`` and ``admitted_subject`` records its exact coordinates. Admission is data.
ADMISSION: dict[str, Any] = {
    "schema": "l9.semantic-compiler.admission-record/v1",
    "artifact_class": ARTIFACT_CLASS,
    "status": ADMITTED,
    # Semantic Foundation v3.57.0 (combined candidate), subject 2. Its ledger bytes are the
    # #359 registration.diff applied verbatim: the two files below have exactly that diff's
    # post-image blobs.
    "candidate": {
        "repository": "Quantum-L9/.github",
        "pull_request": "369",
        "revision": "d8ad1454894df20046941ca3c7f4dc93a0ca067a",
        "release": "v3.57.0",
        "release_status": "ADDITIVE SUCCESSOR CANDIDATE",
        "ledgers": {
            "semantics/artifact_model.yaml": {
                "git_blob_sha1": "8fc7018f228ca127d5b32f774e337d21466131f6",
                "sha256": "sha256:01a0bfaf27aac04bb13ad72e8b55e97a2aaac6e1d005884bbb383cf84f460b50",
            },
            "semantics/vocabulary.yaml": {
                "git_blob_sha1": "768cb353cca322d6e9ca916a5854c1909c1cea8e",
                "sha256": "sha256:4c9ffb3e8bf6abeef16ee72e37ea9cfe997c28b66ede118c95d9e8c6693f28c9",
            },
        },
        "subject": {
            "vocabulary_terms": ["product_authored_source"],
            "canonical_sources": ["l9.source/artifact-model@1"],
            "subject_digest": "sha256:28c9e9dfcf64a35c7d529489aef11fc0db7b8b2818f649325c0661b8d917584a",
        },
        "release_subject_digest": "sha256:6ffc2344b5af2bf1bf4a49f346949b6b646f24e59a026ac15e9f38bbb95b9c90",
        "origin": {
            "pull_request": "359",
            "revision": "621fe7c29e803ae247962dc0fca5aa3c6a2e6ea3",
            "registration_diff": {
                "path": "docs/candidates/cnv17-product-authored-provenance/records/registration.diff",
                "git_blob_sha1": "9f421e0313bf52ce7751350debf19b32959bbfa0",
                "sha256": "sha256:05ccd924f3f892348d5f1de3b8fe46c498a7644c2fbb919e6f9b63e6cfdd31d2",
            },
        },
    },
    # The admitted CNV-17 subject (key set: the founder packet's ``cnv17`` object, STN-D25). The
    # release's union subject digest stays under ``candidate.release_subject_digest``.
    "admitted_subject": {
        "vocabulary_terms": ["product_authored_source"],
        "canonical_sources": ["l9.source/artifact-model@1"],
        "subject_digest": "sha256:28c9e9dfcf64a35c7d529489aef11fc0db7b8b2818f649325c0661b8d917584a",
    },
    "engine_grammar": {
        "ref": ROOT_GRAMMAR_REF,
        "fields": {
            "repository_structure.semantic_roots": "semantic_contract",
            "repository_structure.implementation_roots": "implementation",
            "repository_structure.validation_roots": "verification",
        },
        "value": "list of repository-relative POSIX directory paths",
    },
}
# Group -> role, in the order the engine judges the roots (compiler._STRUCTURE_ROOT_GROUPS).
ROLES: dict[str, str] = {
    "semantic_roots": "semantic_contract",
    "implementation_roots": "implementation",
    "validation_roots": "verification",
}


def admission_record() -> dict[str, Any]:
    """A copy of the candidate's admission record (:data:`ADMISSION`)."""
    if ADMISSION.get("status") not in (ADMITTED, PENDING):
        raise InvalidRequest(
            "product_authored_source admission record is malformed",
            diagnostics={"status": ADMISSION.get("status")},
        )
    return copy.deepcopy(ADMISSION)


def product_authored_active(gate: Any = None) -> bool:
    """Whether the class applies: admitted, or the exact pending-admission gate was supplied.

    An unknown gate is a typed refusal, never a silent compile; no gate before admission is v1.
    """
    if gate is not None and gate != PRODUCT_AUTHORED_SOURCE_PENDING_ADMISSION_GATE:
        raise InvalidRequest(
            "unknown pending-admission gate for product_authored_source",
            diagnostics={
                "gate": gate,
                "expected": PRODUCT_AUTHORED_SOURCE_PENDING_ADMISSION_GATE,
            },
        )
    return admission_record()["status"] == ADMITTED or gate is not None


def root_grammar_violations(structure: Any) -> list[str]:
    """Violations of :data:`ROOT_GRAMMAR_REF`; empty when every declared root group conforms.

    Each of the three groups is optional; when declared it is a list of non-empty
    repository-relative POSIX directory paths: no absolute path, no backslash, no empty, ``.`` or
    ``..`` segment. Each violation is ``<group>[<index>]: <reason>`` or ``<group>: <reason>``.
    """
    if not isinstance(structure, Mapping):
        return ["repository_structure: not a mapping"]
    problems: list[str] = []
    for group in ROLES:
        if group not in structure:
            continue
        value = structure[group]
        if not isinstance(value, list):
            problems.append(f"{group}: not a list")
            continue
        for index, entry in enumerate(value):
            where = f"{group}[{index}]"
            if not isinstance(entry, str) or not entry.strip():
                problems.append(f"{where}: not a non-empty string")
            elif "\\" in entry or entry.startswith("/"):
                problems.append(f"{where}: not a repository-relative POSIX path")
            elif any(part in ("", ".", "..") for part in entry.rstrip("/").split("/")):
                problems.append(f"{where}: has an empty, '.' or '..' segment")
    return problems


def _gitdir(root: Path) -> Path | None:
    dot_git = root / ".git"
    if dot_git.is_file():
        line = dot_git.read_text(encoding="utf-8").strip()
        if not line.startswith("gitdir:"):
            return None
        return (root / line.split(":", 1)[1].strip()).resolve()
    return dot_git if dot_git.is_dir() else None


def _checkout(root: Path) -> tuple[Path, str] | None:
    """The nearest directory at or above *root* that holds a ``.git``, and *root*'s path under it."""
    resolved = root.resolve()
    for candidate in (resolved, *resolved.parents):
        if (candidate / ".git").exists():
            prefix = resolved.relative_to(candidate).as_posix()
            return candidate, "" if prefix == "." else prefix
    return None


def _head_commit(root: Path) -> str | None:
    """The commit HEAD names in *root*'s repository, from its refs; None when unresolvable."""
    gitdir = _gitdir(root)
    if gitdir is None or not (gitdir / "HEAD").is_file():
        return None
    head = (gitdir / "HEAD").read_text(encoding="utf-8").strip()
    if not head.startswith("ref:"):
        return head if len(head) == 40 else None
    ref = head[4:].strip()
    common_file = gitdir / "commondir"
    common = (
        (gitdir / common_file.read_text(encoding="utf-8").strip()).resolve()
        if common_file.is_file()
        else gitdir
    )
    for base in (gitdir, common):
        loose = base / ref
        if loose.is_file():
            value = loose.read_text(encoding="utf-8").strip()
            return value if len(value) == 40 else None
    packed = common / "packed-refs"
    if packed.is_file():
        for line in packed.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2 and parts[1] == ref and len(parts[0]) == 40:
                return parts[0]
    return None


def _sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def bound_commit(
    repository: Mapping[str, Any], repo_root: Path
) -> tuple[_GitObjectStore, str, str, str] | None:
    """``(store, commit, tree, subtree)`` when HEAD's committed topology matches the bound digest.

    *tree* is the committed directory of *repo_root* and *subtree* its path in the commit, empty when
    *repo_root* is the top of its checkout. None when nothing is bound.

    The bound commit is the one whose committed ``product_binding.topology.source_path`` bytes have
    the raw-byte digest ``product_binding.topology.digest``. A repository that is not a git work
    tree, an unresolvable HEAD, an absent topology or a different digest decides nothing. Neither does
    a checkout that cannot be read, wherever above *repo_root* it lies.
    """
    binding = (repository.get("product_binding") or {}).get("topology") or {}
    source_path, digest = binding.get("source_path"), binding.get("digest")
    if not isinstance(source_path, str) or not isinstance(digest, str):
        return None
    try:
        checkout = _checkout(Path(repo_root))
        if checkout is None:
            return None
        top, subtree = checkout
        commit = _head_commit(top)
        if commit is None:
            return None
        store = _GitObjectStore(top)
        tree = store.tree_at(store.commit_tree(commit), subtree)
        if tree is None:
            return None
        topology = store.blob_at(tree, PurePosixPath(source_path).as_posix())
    except (SemanticCompilerError, OSError, ValueError, KeyError):
        return None
    if topology is None or _sha256(topology) != digest:
        return None
    return store, commit, tree, subtree


def product_authored_records(
    repository: Mapping[str, Any],
    repo_root: Path,
    files_by_root: Sequence[tuple[str, str, Sequence[Path]]],
    compiler_attested: set[str],
) -> dict[str, dict[str, str]]:
    """``path -> product_authored_source record`` for every file that qualifies.

    *files_by_root* is ``(group, declared root, regular files under it)`` as the caller already
    enumerated them. A file qualifies only when its group conforms to the root grammar, the compiler
    does not attest it, it is committed at the bound commit, its working bytes equal the committed
    bytes, and exactly one role contains it. Every other file gets no record.
    """
    structure = repository.get("repository_structure") or {}
    if root_grammar_violations(structure):
        return {}
    bound = bound_commit(repository, repo_root)
    if bound is None:
        return {}
    store, commit, tree, subtree = bound
    repo = repository.get("repository") or {}
    topology_digest = repository["product_binding"]["topology"]["digest"]
    roles: dict[str, set[str]] = {}
    found: dict[str, dict[str, str]] = {}
    for group, root, files in files_by_root:
        role = ROLES.get(group)
        if role is None:
            continue
        for path in files:
            rel = path.relative_to(repo_root).as_posix()
            roles.setdefault(rel, set()).add(role)
            if rel in compiler_attested or rel in found:
                continue
            try:
                committed = store.blob_at(tree, rel)
            except (SemanticCompilerError, OSError, ValueError, KeyError):
                committed = None
            if committed is None or path.read_bytes() != committed:
                continue
            found[rel] = {
                "class": ARTIFACT_CLASS,
                # A commit that holds the product in a subfolder is the enclosing repository's. Git
                # objects do not name it, so the record never puts the product's own id beside it.
                **(
                    {"repository_subtree": subtree}
                    if subtree
                    else {"repository": str(repo.get("id") or "")}
                ),
                "commit": commit,
                "product_topology_digest": topology_digest,
                "path": rel,
                "digest": _sha256(committed),
                "role": role,
                "declared_by": f"repository_structure.{group}:{root}",
            }
    return {rel: record for rel, record in found.items() if len(roles[rel]) == 1}


__all__ = [
    "ADMISSION",
    "ADMITTED",
    "ARTIFACT_CLASS",
    "PENDING",
    "PRODUCT_AUTHORED_SOURCE_PENDING_ADMISSION_GATE",
    "ROLES",
    "ROOT_GRAMMAR_REF",
    "admission_record",
    "bound_commit",
    "product_authored_active",
    "product_authored_records",
    "root_grammar_violations",
]
