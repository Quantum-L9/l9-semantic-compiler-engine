from __future__ import annotations

import hashlib
import mmap
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

from .canonical import digest
from .errors import (
    AmbiguousSemantics,
    InvalidProfile,
    InvalidRequest,
    RevisionMismatch,
    UnresolvedReference,
)
from .loader import LoadedDocument, load_document, load_document_bytes

_CORE_SEMANTIC_REFS = {
    "l9.semantic-algebra/compiler-core@1",
    "l9.domain-calculus/compiler-core-projection@1",
}
_CORE_CONTRACT_CATALOG_DIGEST = (
    "sha256:bf22bf976737bd132e94ac7344a60fa3c5156b6fe7914cc5d4805693062c60da"
)


@dataclass(frozen=True)
class RegistryEntry:
    ref: str
    loaded: LoadedDocument
    revision: str | None = None
    semantic_owner: str | None = None


def _declared_semantic_coordinates(
    document: Any, ref: str
) -> tuple[str | None, str | None] | None:
    """Return source-declared revision/owner for compiler algebra/calculus refs.

    These coordinates come from the resolved semantic source itself, so caller-supplied
    metadata cannot self-authorize an algebra/calculus dependency.
    """
    if not isinstance(document, dict):
        return None
    algebra = document.get("semantic_algebra")
    if isinstance(algebra, dict) and algebra.get("id") == ref:
        return algebra.get("revision"), algebra.get("semantic_owner")
    calculi = document.get("domain_calculi") or []
    if isinstance(calculi, list):
        for item in calculi:
            if isinstance(item, dict) and item.get("id") == ref:
                return item.get("revision"), item.get("semantic_owner")
    return None


class SemanticRegistry:
    def __init__(self):
        self._entries: dict[str, RegistryEntry] = {}

    def add(
        self,
        ref: str,
        path: str | Path,
        *,
        revision: str | None = None,
        semantic_owner: str | None = None,
        expected_digest: str | None = None,
    ) -> RegistryEntry:
        loaded = load_document(path)
        if expected_digest and loaded.digest != expected_digest:
            raise RevisionMismatch(
                f"digest mismatch for {ref}: expected {expected_digest}, got {loaded.digest}"
            )
        if (
            ref in _CORE_SEMANTIC_REFS
            and loaded.digest != _CORE_CONTRACT_CATALOG_DIGEST
        ):
            raise RevisionMismatch(
                f"{ref} must resolve to the admitted compiler-core contract catalog",
                diagnostics={
                    "ref": ref,
                    "expected_catalog_digest": _CORE_CONTRACT_CATALOG_DIGEST,
                    "observed_digest": loaded.digest,
                },
            )
        declared = _declared_semantic_coordinates(loaded.document, ref)
        if declared is not None:
            declared_revision, declared_owner = declared
            if not declared_revision or not declared_owner:
                raise RevisionMismatch(f"{ref} source-declared coordinates incomplete")
            if revision is not None and revision != declared_revision:
                raise RevisionMismatch(f"{ref} revision disagrees with resolved source")
            if semantic_owner is not None and semantic_owner != declared_owner:
                raise RevisionMismatch(
                    f"{ref} semantic owner disagrees with resolved source"
                )
            revision, semantic_owner = str(declared_revision), str(declared_owner)
        entry = RegistryEntry(ref, loaded, revision, semantic_owner)
        existing = self._entries.get(ref)
        if existing is not None:
            same = (
                existing.loaded.digest == entry.loaded.digest
                and existing.revision == entry.revision
                and existing.semantic_owner == entry.semantic_owner
            )
            if same:
                return existing
            raise AmbiguousSemantics(
                f"duplicate semantic ref with conflicting coordinates: {ref}",
                diagnostics={
                    "ref": ref,
                    "existing_digest": existing.loaded.digest,
                    "new_digest": entry.loaded.digest,
                    "existing_revision": existing.revision,
                    "new_revision": entry.revision,
                    "existing_semantic_owner": existing.semantic_owner,
                    "new_semantic_owner": entry.semantic_owner,
                },
            )
        self._entries[ref] = entry
        return entry

    def add_document(
        self,
        ref: str,
        document: Any,
        digest: str,
        *,
        revision: str | None = None,
        semantic_owner: str | None = None,
    ) -> None:
        from pathlib import Path

        if ref in _CORE_SEMANTIC_REFS:
            raise RevisionMismatch(
                f"{ref} requires file-backed resolution from the admitted compiler-core contract catalog",
                diagnostics={
                    "ref": ref,
                    "expected_catalog_digest": _CORE_CONTRACT_CATALOG_DIGEST,
                    "observed_digest": digest,
                },
            )
        declared = _declared_semantic_coordinates(document, ref)
        if declared is not None:
            declared_revision, declared_owner = declared
            if not declared_revision or not declared_owner:
                raise RevisionMismatch(f"{ref} source-declared coordinates incomplete")
            if revision is not None and revision != declared_revision:
                raise RevisionMismatch(f"{ref} revision disagrees with resolved source")
            if semantic_owner is not None and semantic_owner != declared_owner:
                raise RevisionMismatch(
                    f"{ref} semantic owner disagrees with resolved source"
                )
            revision, semantic_owner = str(declared_revision), str(declared_owner)
        entry = RegistryEntry(
            ref,
            LoadedDocument(Path(f"<{ref}>"), document, digest),
            revision,
            semantic_owner,
        )
        existing = self._entries.get(ref)
        if existing is not None:
            same = (
                existing.loaded.digest == entry.loaded.digest
                and existing.revision == entry.revision
                and existing.semantic_owner == entry.semantic_owner
            )
            if same:
                return
            raise AmbiguousSemantics(
                f"duplicate semantic ref with conflicting coordinates: {ref}"
            )
        self._entries[ref] = entry

    def resolve(self, ref: str) -> RegistryEntry:
        try:
            return self._entries[ref]
        except KeyError as exc:
            raise UnresolvedReference(ref) from exc

    def contains(self, ref: str) -> bool:
        return ref in self._entries

    def refs(self) -> tuple[str, ...]:
        return tuple(sorted(self._entries))


# ---------------------------------------------------------------------------------------------
# Exact-revision canonical authority (Quantum-L9/.github) for projection and composition.
#
# Every canonical byte is read from the git object store at one frozen commit, never from a
# working tree, so a dirty or advanced checkout cannot leak into a projection. What the compiler
# consumes is named by the authority itself: the generic compiler manifest declares the contracts
# and artifact schemas, the compiler contract declares the source registry and profile catalogs,
# and each profile catalog declares the canonical artifact of every source class.

_FULL_SHA = re.compile(r"^[0-9a-f]{40}\Z")
DEFAULT_COMPILER_MANIFEST_PATH = "semantics/generic_compiler_manifest.yaml"


@dataclass(frozen=True)
class CanonicalDocument:
    path: str
    artifact_id: str | None
    loaded: LoadedDocument

    @property
    def document(self) -> Any:
        return self.loaded.document

    @property
    def digest(self) -> str:
        return self.loaded.digest

    def coordinate(self) -> dict[str, str]:
        return {"ref": str(self.artifact_id), "digest": self.digest, "path": self.path}


# Authority modes. ``current`` loads the live canonical pin; ``historical_replay`` loads a prior
# canonical revision whose bytes are replayed verbatim (e.g. the dcd9d009 replay kept under
# authority/replay/dcd9d009/ when the pin moved to a later revision, and the acbd296b replay, whose
# consumed catalogs are byte-identical to the current pin). A historical replay resolves for its
# own locked artifacts, never as current authority and never mixed with the current revision.
HISTORICAL_REPLAY_MODE = "historical_replay"
_AUTHORITY_MODES = ("current", HISTORICAL_REPLAY_MODE)
_SHA256_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


@dataclass(frozen=True)
class AuthorityIdentity:
    """Typed identity of one canonical authority load.

    ``documents`` binds the sha256 of every document the authority loaded during
    initialization, keyed by repo-relative path in sorted path order, so a
    replayed historical revision yields a byte-identical identity.
    """

    repository: str
    revision: str
    mode: str
    documents: tuple[tuple[str, str], ...]

    @property
    def document_digests(self) -> dict[str, str]:
        return dict(self.documents)

    @classmethod
    def declared(
        cls, value: Any, *, field: str = "expected_identity"
    ) -> "AuthorityIdentity":
        """Coerce a caller-declared identity into the typed identity, naming each bad field.

        Accepts an ``AuthorityIdentity`` (trusted by construction) or a mapping with
        ``repository``, ``revision``, ``mode`` and a ``documents`` mapping of path to
        sha256 digest.
        """
        if isinstance(value, AuthorityIdentity):
            return value
        if not isinstance(value, dict):
            raise InvalidRequest(
                f"{field} must be a mapping of repository, revision, mode and documents",
                diagnostics={field: type(value).__name__},
            )
        repository = value.get("repository")
        revision = value.get("revision")
        mode = value.get("mode")
        documents = value.get("documents", {})
        if not isinstance(repository, str) or not repository:
            raise InvalidRequest(
                f"{field}.repository must be a non-empty string",
                diagnostics={f"{field}.repository": repository},
            )
        if not isinstance(revision, str) or not _FULL_SHA.match(revision):
            raise InvalidRequest(
                f"{field}.revision must be a full 40-hex commit id",
                diagnostics={f"{field}.revision": revision},
            )
        if not isinstance(mode, str) or mode not in _AUTHORITY_MODES:
            raise InvalidRequest(
                f"{field}.mode must be 'current' or 'historical_replay'",
                diagnostics={f"{field}.mode": mode},
            )
        if not isinstance(documents, dict):
            raise InvalidRequest(
                f"{field}.documents must be a mapping of path to sha256 digest",
                diagnostics={f"{field}.documents": type(documents).__name__},
            )
        pairs: list[tuple[str, str]] = []
        for path, declared_digest in documents.items():
            if not isinstance(path, str) or not path:
                raise InvalidRequest(
                    f"{field}.documents keys must be repo-relative paths",
                    diagnostics={f"{field}.documents.path": path},
                )
            if (
                not isinstance(declared_digest, str)
                or _SHA256_DIGEST.fullmatch(declared_digest) is None
            ):
                raise InvalidRequest(
                    f"{field}.documents digests must be sha256 hex digests",
                    diagnostics={
                        f"{field}.documents.digest": declared_digest,
                        "document": path,
                    },
                )
            pairs.append((path, declared_digest))
        return cls(repository, revision, mode, tuple(sorted(pairs)))


@dataclass(frozen=True)
class ResolvedProfile:
    ref: str
    record: dict[str, Any]
    digest: str
    catalog: CanonicalDocument


@dataclass(frozen=True)
class ResolvedSource:
    ref: str
    source_class: str
    entry: dict[str, Any]
    document: CanonicalDocument


def profile_digest(record: dict[str, Any]) -> str:
    """Digest of a profile's authoritative definition: its canonical record in its catalog."""
    return digest(record)


def _sibling(base: str, name: Any) -> str:
    if (
        not isinstance(name, str)
        or not name
        or name.startswith("/")
        or ".." in PurePosixPath(name).parts
    ):
        raise UnresolvedReference(
            "canonical artifact path is not a relative catalog path",
            diagnostics={"path": name},
        )
    return str(PurePosixPath(base).parent / name)


_PACK_TYPES = {1: b"commit", 2: b"tree", 3: b"blob", 4: b"tag"}


# How many alternates git follows from one object store to the next (object-file.c).
_ALTERNATE_DEPTH = 5


class _GitObjectStore:
    """Read-only, stdlib-only reader of a git object database (loose objects and v2 packs).

    Every object is verified against its own SHA-1 identity before use, so the bytes returned for
    a path at a commit are exactly the bytes that commit names.
    """

    def __init__(self, root: Path) -> None:
        dot_git = root / ".git"
        if dot_git.is_file():
            line = dot_git.read_text().strip()
            if not line.startswith("gitdir:"):
                raise UnresolvedReference(
                    "authority root .git file is not a gitdir link",
                    diagnostics={"root": str(root)},
                )
            gitdir = (root / line.split(":", 1)[1].strip()).resolve()
        elif dot_git.is_dir():
            gitdir = dot_git
        elif (root / "objects").is_dir() and (root / "HEAD").is_file():
            gitdir = root
        else:
            raise UnresolvedReference(
                "authority root is not a git repository",
                diagnostics={"root": str(root)},
            )
        common = gitdir / "commondir"
        base = (
            (gitdir / common.read_text().strip()).resolve()
            if common.is_file()
            else gitdir
        )
        self._dirs: list[Path] = []
        self._borrow(base / "objects", 0)
        self._packs: list[tuple[dict[bytes, int], Any]] | None = None

    def _borrow(self, objects: Path, depth: int) -> None:
        """Read *objects* and every store it borrows from, as git follows ``info/alternates``.

        An alternate has alternates of its own; git follows them five levels deep.
        """
        if objects in self._dirs:
            return
        self._dirs.append(objects)
        alternates = objects / "info" / "alternates"
        if depth > _ALTERNATE_DEPTH or not alternates.is_file():
            return
        for line in alternates.read_text().splitlines():
            if line.strip() and not line.startswith("#"):
                self._borrow((objects / line.strip()).resolve(), depth + 1)

    def _load_packs(self) -> list[tuple[dict[bytes, int], Any]]:
        if self._packs is None:
            self._packs = []
            for directory in self._dirs:
                for idx in sorted((directory / "pack").glob("*.idx")):
                    raw = idx.read_bytes()
                    if raw[:4] != b"\377tOc" or struct.unpack(">I", raw[4:8])[0] != 2:
                        raise UnresolvedReference(
                            "unsupported git pack index version",
                            diagnostics={"index": idx.name},
                        )
                    count = struct.unpack(">I", raw[8 + 255 * 4 : 8 + 256 * 4])[0]
                    names_at = 8 + 256 * 4
                    offsets_at = names_at + count * 20 + count * 4
                    large_at = offsets_at + count * 4
                    offsets: dict[bytes, int] = {}
                    for i in range(count):
                        name = raw[names_at + i * 20 : names_at + (i + 1) * 20]
                        offset = struct.unpack(
                            ">I", raw[offsets_at + i * 4 : offsets_at + (i + 1) * 4]
                        )[0]
                        if offset & 0x80000000:
                            j = offset & 0x7FFFFFFF
                            offset = struct.unpack(
                                ">Q", raw[large_at + j * 8 : large_at + (j + 1) * 8]
                            )[0]
                        offsets[name] = offset
                    with open(idx.with_suffix(".pack"), "rb") as handle:
                        data = mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ)
                    self._packs.append((offsets, data))
        return self._packs

    @staticmethod
    def _inflate(data: Any, start: int) -> bytes:
        inflater = zlib.decompressobj()
        out = []
        position = start
        while not inflater.eof:
            chunk = data[position : position + 65536]
            if not chunk:
                break
            out.append(inflater.decompress(chunk))
            position += len(chunk)
        if not inflater.eof:
            raise UnresolvedReference("truncated git pack entry")
        return b"".join(out)

    @staticmethod
    def _apply_delta(base: bytes, delta: bytes) -> bytes:
        def varint(pos: int) -> tuple[int, int]:
            value = shift = 0
            while True:
                byte = delta[pos]
                pos += 1
                value |= (byte & 0x7F) << shift
                shift += 7
                if not byte & 0x80:
                    return value, pos

        source_size, pos = varint(0)
        target_size, pos = varint(pos)
        if source_size != len(base):
            raise UnresolvedReference("git delta base size mismatch")
        out = bytearray()
        while pos < len(delta):
            op = delta[pos]
            pos += 1
            if op & 0x80:
                offset = size = 0
                for bit in range(4):
                    if op & (1 << bit):
                        offset |= delta[pos] << (8 * bit)
                        pos += 1
                for bit in range(3):
                    if op & (0x10 << bit):
                        size |= delta[pos] << (8 * bit)
                        pos += 1
                out += base[offset : offset + (size or 0x10000)]
            elif op:
                out += delta[pos : pos + op]
                pos += op
            else:
                raise UnresolvedReference("invalid git delta opcode")
        if len(out) != target_size:
            raise UnresolvedReference("git delta target size mismatch")
        return bytes(out)

    def _pack_object(self, data: Any, offset: int) -> tuple[bytes, bytes]:
        byte = data[offset]
        kind = (byte >> 4) & 7
        pos = offset + 1
        while byte & 0x80:
            byte = data[pos]
            pos += 1
        if kind in _PACK_TYPES:
            return _PACK_TYPES[kind], self._inflate(data, pos)
        if kind == 6:
            byte = data[pos]
            pos += 1
            distance = byte & 0x7F
            while byte & 0x80:
                byte = data[pos]
                pos += 1
                distance = ((distance + 1) << 7) | (byte & 0x7F)
            base_kind, base = self._pack_object(data, offset - distance)
        elif kind == 7:
            base_kind, base = self.read(bytes(data[pos : pos + 20]).hex())
            pos += 20
        else:
            raise UnresolvedReference(
                "unsupported git pack object type", diagnostics={"type": kind}
            )
        return base_kind, self._apply_delta(base, self._inflate(data, pos))

    def read(self, sha: str) -> tuple[bytes, bytes]:
        kind_content: tuple[bytes, bytes] | None = None
        for directory in self._dirs:
            loose = directory / sha[:2] / sha[2:]
            if loose.is_file():
                raw = zlib.decompress(loose.read_bytes())
                header, _, content = raw.partition(b"\0")
                kind_content = (header.split(b" ", 1)[0], content)
                break
        if kind_content is None:
            name = bytes.fromhex(sha)
            for offsets, data in self._load_packs():
                if name in offsets:
                    kind_content = self._pack_object(data, offsets[name])
                    break
        if kind_content is None:
            raise UnresolvedReference(
                "git object absent from the authority object store",
                diagnostics={"object": sha},
            )
        kind, content = kind_content
        # Git object identity is SHA-1 by the git object format ("<kind> <len>\0"
        # + content); this verifies an object against the name git gave it and
        # is not a cryptographic signature (usedforsecurity=False).
        if (
            hashlib.sha1(  # nosemgrep: python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1
                kind + b" %d\0" % len(content) + content, usedforsecurity=False
            ).hexdigest()
            != sha
        ):
            raise RevisionMismatch(
                "git object content does not match its identity",
                diagnostics={"object": sha},
            )
        return kind, content

    def commit_tree(self, commit: str) -> str:
        kind, content = self.read(commit)
        if kind != b"commit":
            raise UnresolvedReference(
                "authority revision is not a commit",
                diagnostics={"revision": commit, "type": kind.decode()},
            )
        first = content.split(b"\n", 1)[0]
        if not first.startswith(b"tree "):
            raise UnresolvedReference(
                "malformed git commit object", diagnostics={"revision": commit}
            )
        return first[5:].decode()

    def blob_at(self, tree: str, path: str) -> bytes | None:
        entry = self._entry_at(tree, path)
        if entry is None or entry[0] not in (b"100644", b"100755"):
            return None
        kind, content = self.read(entry[1])
        return content if kind == b"blob" else None

    def tree_at(self, tree: str, path: str) -> str | None:
        """The id of the directory *path* of *tree*, or None when it names no directory."""
        entry = self._entry_at(tree, path)
        return entry[1] if entry is not None and entry[0] == b"40000" else None

    def _entry_at(self, tree: str, path: str) -> tuple[bytes, str] | None:
        parts = PurePosixPath(path).parts
        mode, current = b"40000", tree
        for part in parts:
            kind, content = self.read(current)
            if kind != b"tree":
                return None
            found = None
            pos = 0
            while pos < len(content):
                space = content.index(b" ", pos)
                nul = content.index(b"\0", space)
                mode, name = content[pos:space], content[space + 1 : nul]
                entry = content[nul + 1 : nul + 21].hex()
                pos = nul + 21
                if name.decode() == part:
                    found = (mode, entry)
                    break
            if found is None:
                return None
            mode, current = found
        return mode, current


class CanonicalAuthority:
    def __init__(
        self,
        root: str | Path,
        revision: str,
        *,
        repository: str,
        manifest_path: str = DEFAULT_COMPILER_MANIFEST_PATH,
        mode: str = "current",
        expected_identity: AuthorityIdentity | dict[str, Any] | None = None,
    ) -> None:
        if not isinstance(revision, str) or not _FULL_SHA.match(revision):
            raise InvalidRequest(
                "authority revision must be a full 40-hex commit id",
                diagnostics={"revision": revision},
            )
        if not isinstance(repository, str) or not repository:
            raise InvalidRequest("authority repository identity required")
        if not isinstance(mode, str) or mode not in _AUTHORITY_MODES:
            raise InvalidRequest(
                "authority mode must be 'current' or 'historical_replay'",
                diagnostics={"mode": mode},
            )
        self.root = Path(root)
        self.revision = revision
        self.repository = repository
        self.mode = mode
        self._cache: dict[str, CanonicalDocument] = {}
        self._objects = _GitObjectStore(self.root)
        self._tree = self._objects.commit_tree(revision)
        self.manifest = self.load(
            manifest_path, schema="l9.generic-compiler-manifest/v1"
        )
        self._verify_owner(self.manifest)
        manifest = self.manifest.document.get("requires")
        if not isinstance(manifest, dict):
            raise UnresolvedReference(
                "compiler manifest declares no requirements",
                diagnostics={"path": manifest_path},
            )
        self.contracts = self._index(
            self.load(_sibling(manifest_path, n))
            for n in self._names(manifest, "contracts")
        )
        self.artifact_schemas = self._index(
            self.load(_sibling(manifest_path, n))
            for n in self._names(manifest, "artifact_schemas")
        )
        self.compiler_catalogs = self._index(
            self.load(_sibling(manifest_path, n))
            for n in self._names(manifest, "compiler_catalogs")
        )
        self.compiler_contract = self.contract("l9.compiler/generic@1")
        inputs = self.compiler_contract.document.get("inputs") or {}
        registry_name = (inputs.get("canonical_sources") or {}).get("registry")
        self.source_registry = self.load(
            _sibling(self.compiler_contract.path, registry_name),
            schema="l9.canonical-sources/v1",
        )
        self._verify_owner(self.source_registry)
        profile_names = inputs.get("profiles")
        if not isinstance(profile_names, list) or not profile_names:
            raise UnresolvedReference("compiler contract declares no profile catalogs")
        self.profile_catalogs = tuple(
            self.load(_sibling(self.compiler_contract.path, name))
            for name in profile_names
        )
        self.identity = AuthorityIdentity(
            repository=self.repository,
            revision=self.revision,
            mode=self.mode,
            documents=tuple(
                sorted((path, doc.digest) for path, doc in self._cache.items())
            ),
        )
        self._verify_expected_identity(expected_identity)

    def _verify_expected_identity(self, expected_identity: Any) -> None:
        """Refuse a caller-declared identity that the loaded authority does not realize."""
        if expected_identity is None:
            return
        expected = AuthorityIdentity.declared(expected_identity)
        if expected.repository != self.repository:
            raise InvalidRequest(
                "expected identity repository does not match the loaded authority",
                diagnostics={
                    "repository": {
                        "expected": expected.repository,
                        "observed": self.repository,
                    }
                },
            )
        if expected.revision != self.revision:
            raise InvalidRequest(
                "expected identity revision does not match the loaded authority",
                diagnostics={
                    "revision": {
                        "expected": expected.revision,
                        "observed": self.revision,
                    }
                },
            )
        if expected.mode != self.mode:
            raise InvalidRequest(
                "expected identity mode does not match the loaded authority",
                diagnostics={
                    "mode": {"expected": expected.mode, "observed": self.mode}
                },
            )
        observed = self.identity.document_digests
        declared_paths = {path for path, _ in expected.documents}
        extra = sorted(declared_paths - observed.keys())
        missing = sorted(observed.keys() - declared_paths)
        if extra:
            raise UnresolvedReference(
                "expected identity declares a document the authority did not load",
                diagnostics={
                    "document": extra[0],
                    "extra_documents": extra,
                    "missing_documents": missing,
                },
            )
        if missing:
            raise InvalidRequest(
                "expected identity omits documents the authority loaded",
                diagnostics={"missing_documents": missing},
            )
        for path, declared_digest in expected.documents:
            if declared_digest != observed[path]:
                raise InvalidRequest(
                    "expected document digest does not match the loaded document",
                    diagnostics={
                        "document": path,
                        "expected_digest": declared_digest,
                        "observed_digest": observed[path],
                    },
                )

    @staticmethod
    def _names(document: dict[str, Any], key: str) -> list[str]:
        names = document.get(key)
        if not isinstance(names, list) or not names:
            raise UnresolvedReference(
                f"compiler manifest declares no {key}", diagnostics={"key": key}
            )
        return names

    @staticmethod
    def _index(docs: Any) -> dict[str, CanonicalDocument]:
        """Index declared artifacts by identity; one identity naming two definitions is ambiguous."""
        index: dict[str, CanonicalDocument] = {}
        for doc in docs:
            if not doc.artifact_id:
                raise UnresolvedReference(
                    "manifest-declared artifact has no artifact_id",
                    diagnostics={"path": doc.path},
                )
            existing = index.get(doc.artifact_id)
            if existing is not None and existing.digest != doc.digest:
                raise AmbiguousSemantics(
                    "compiler manifest declares one artifact identity with two definitions",
                    diagnostics={
                        "artifact_id": doc.artifact_id,
                        "paths": [existing.path, doc.path],
                    },
                )
            index[doc.artifact_id] = doc
        return index

    def _verify_owner(self, doc: CanonicalDocument) -> None:
        owner = (
            (doc.document.get("authority") or {})
            if isinstance(doc.document, dict)
            else {}
        ).get("owner")
        if owner != self.repository:
            raise RevisionMismatch(
                "canonical artifact owner disagrees with the declared authority repository",
                diagnostics={
                    "path": doc.path,
                    "declared_repository": self.repository,
                    "observed_owner": owner,
                },
            )

    def load(self, path: str, *, schema: str | None = None) -> CanonicalDocument:
        cached = self._cache.get(path)
        if cached is None:
            raw = self._objects.blob_at(self._tree, path)
            if raw is None:
                raise UnresolvedReference(
                    "canonical artifact absent at the authority revision",
                    diagnostics={"path": path, "revision": self.revision},
                )
            loaded = load_document_bytes(path, raw)
            artifact_id = (
                loaded.document.get("artifact_id")
                if isinstance(loaded.document, dict)
                else None
            )
            cached = CanonicalDocument(path, artifact_id, loaded)
            self._cache[path] = cached
        if schema is not None and (
            not isinstance(cached.document, dict)
            or cached.document.get("schema") != schema
        ):
            raise UnresolvedReference(
                "canonical artifact has an unexpected schema",
                diagnostics={"path": path, "expected_schema": schema},
            )
        if (
            not isinstance(cached.document, dict)
            or cached.document.get("canonical") is not True
        ):
            raise UnresolvedReference(
                "artifact is not declared canonical", diagnostics={"path": path}
            )
        return cached

    def contract(self, artifact_id: str) -> CanonicalDocument:
        doc = self.contracts.get(artifact_id)
        if doc is None:
            raise UnresolvedReference(
                "canonical contract not declared by the compiler manifest",
                diagnostics={"ref": artifact_id},
            )
        return doc

    def artifact_schema(self, artifact_id: str) -> CanonicalDocument:
        doc = self.artifact_schemas.get(artifact_id)
        if doc is None:
            raise UnresolvedReference(
                "artifact schema not declared by the compiler manifest",
                diagnostics={"ref": artifact_id},
            )
        return doc

    def compiler_catalog(self, artifact_id: str) -> CanonicalDocument:
        doc = self.compiler_catalogs.get(artifact_id)
        if doc is None:
            raise UnresolvedReference(
                "compiler catalog not declared by the compiler manifest",
                diagnostics={"ref": artifact_id},
            )
        return doc

    def schema_defining(self, schema_id: str) -> CanonicalDocument | None:
        """Return the declared artifact schema whose ``schema`` const is *schema_id*, if any."""
        found = [
            doc
            for doc in self.artifact_schemas.values()
            if ((doc.document.get("properties") or {}).get("schema") or {}).get("const")
            == schema_id
        ]
        if len(found) > 1:
            raise AmbiguousSemantics(
                "more than one artifact schema defines the same schema id",
                diagnostics={"schema": schema_id},
            )
        return found[0] if found else None

    def registered_schema(self, schema_id: str) -> CanonicalDocument | None:
        """Return the declared artifact schema whose own top-level ``schema_id`` is *schema_id*.

        Identity is the schema document's explicit declaration, never a payload-level
        ``properties.schema.const`` marker, so a payload field can never name the schema
        that validates it. Two declarations of one identity are ambiguous.
        """
        found = [
            doc
            for doc in self.artifact_schemas.values()
            if isinstance(doc.document, dict)
            and doc.document.get("schema_id") == schema_id
        ]
        if len(found) > 1:
            raise AmbiguousSemantics(
                "more than one artifact schema declares the same schema identity",
                diagnostics={
                    "schema": schema_id,
                    "artifacts": sorted(str(d.artifact_id) for d in found),
                },
            )
        return found[0] if found else None

    def resolve_profile(self, ref: str) -> ResolvedProfile:
        if not isinstance(ref, str) or "@" not in ref:
            raise UnresolvedReference(
                "profile ref must carry an exact version", diagnostics={"ref": ref}
            )
        matches: list[tuple[CanonicalDocument, dict[str, Any]]] = []
        for catalog in self.profile_catalogs:
            for value in catalog.document.values():
                if isinstance(value, list):
                    matches.extend(
                        (catalog, item)
                        for item in value
                        if isinstance(item, dict) and item.get("id") == ref
                    )
        if not matches:
            raise UnresolvedReference(
                "profile not admitted at the authority revision",
                diagnostics={"ref": ref, "revision": self.revision},
            )
        if len(matches) > 1:
            raise AmbiguousSemantics(
                "profile identity declared more than once", diagnostics={"ref": ref}
            )
        catalog, record = matches[0]
        return ResolvedProfile(ref, record, profile_digest(record), catalog)

    def resolve_source(
        self, catalog: CanonicalDocument, source_class: str
    ) -> ResolvedSource:
        declared = (catalog.document.get("source_classes") or {}).get(source_class)
        if not isinstance(declared, dict):
            raise UnresolvedReference(
                "source class not declared by the profile catalog",
                diagnostics={"source_class": source_class},
            )
        artifact = declared.get("canonical_artifact")
        if not artifact:
            raise UnresolvedReference(
                "source class declares no canonical artifact at the authority revision",
                diagnostics={
                    "source_class": source_class,
                    "declared": sorted(declared),
                },
            )
        path = _sibling(catalog.path, artifact)
        entries = [
            e
            for e in (self.source_registry.document.get("sources") or [])
            if isinstance(e, dict) and e.get("path") == path
        ]
        if not entries:
            raise UnresolvedReference(
                "source artifact is not a registered canonical source",
                diagnostics={"source_class": source_class, "path": path},
            )
        if len(entries) > 1:
            raise AmbiguousSemantics(
                "canonical source path registered more than once",
                diagnostics={"path": path, "refs": [e.get("id") for e in entries]},
            )
        entry = entries[0]
        if entry.get("canonical") is not True or not entry.get("id"):
            raise UnresolvedReference(
                "registered source is not canonical", diagnostics={"path": path}
            )
        if entry.get("projection_allowed") is not True:
            raise InvalidProfile(
                "canonical source does not allow projection",
                diagnostics={"source_ref": entry.get("id")},
            )
        document = self.load(path)
        self._verify_owner(document)
        return ResolvedSource(str(entry["id"]), source_class, entry, document)

    def resolve_operator_source(self, source_class: str) -> bytes:
        """Receipt for an operator-scoped source. Does not use resolve_source."""
        from l9_semantic_compiler.passes.operator_source import emit_operator_receipt

        return emit_operator_receipt(self.root, source_class)

    def coordinates(self) -> dict[str, Any]:
        return {
            "repository": self.repository,
            "revision": self.revision,
            "compiler_manifest": self.manifest.coordinate(),
            "compiler_contract": self.compiler_contract.coordinate(),
            "source_registry": self.source_registry.coordinate(),
        }
