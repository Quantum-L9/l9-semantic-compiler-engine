"""The source tree a named commit holds, read from the git objects of the source checkout.

A conformance closure states that its subject is the source of one commit. This module makes that
checkable: :func:`committed_source` finds the product's directory in the named commit, and
:func:`revision_differences` compares the subject's product files with it, in both directions.

Where the product's directory lies in the commit is read from the commit, never from a path the
caller claims. The product is at the top of the commit when that is the source root's committed tree;
otherwise it is wherever the commit holds that same tree, or the source root's own place in its
checkout. The second is a payload in a subfolder of a larger repository, and it is also the factory's
case: the engine is given the payload commit and a
scratch checkout of the payload directory alone. A wrong place cannot pass, because every file is
then compared.

A commit that holds the product below its top is a commit of the enclosing repository, not of the
product's own. Git objects do not name their repository, so the caller must, and
:attr:`CommittedSource.subtree` lets it be told apart.

Objects are verified against their own ids on every read. Nothing is fetched and git is not run.
"""

from __future__ import annotations

from collections.abc import Collection, Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path

from ..engine.errors import SemanticCompilerError
from ..engine.registry import _GitObjectStore
from .fixture_lowering import Refusal
from .product_authored_source import _checkout, _head_commit

_TREE = b"40000"
_FILES = (b"100644", b"100755")
_UNREADABLE = (SemanticCompilerError, OSError, ValueError, KeyError)


@dataclass(frozen=True)
class CommittedSource:
    """The product's directory in one commit: its tree, and its path there ("" at the top)."""

    store: _GitObjectStore
    tree: str
    subtree: str

    def blob(self, path: str) -> bytes | None:
        return self.store.blob_at(self.tree, path)

    def files(self, directory: str) -> list[str]:
        """The names of the regular files directly in *directory*; empty when there is none."""
        tree = self.store.tree_at(self.tree, directory)
        if tree is None:
            return []
        return [n for mode, n, _ in _entries(self.store, tree) if mode in _FILES]

    def tree_files(self, directory: str) -> dict[str, bytes | None]:
        """Every entry below *directory* by its path there; None for one that is no regular file."""
        found: dict[str, bytes | None] = {}
        below = [("", self.store.tree_at(self.tree, directory))]
        while below:
            prefix, tree = below.pop()
            for mode, name, oid in _entries(self.store, tree) if tree else ():
                path = f"{prefix}{name}"
                if mode == _TREE:
                    below.append((f"{path}/", oid))
                else:
                    found[path] = self.store.read(oid)[1] if mode in _FILES else None
        return dict(sorted(found.items()))


def _entries(store: _GitObjectStore, tree: str) -> Iterator[tuple[bytes, str, str]]:
    """``(mode, name, object id)`` of every entry of one tree object."""
    kind, content = store.read(tree)
    if kind != b"tree":
        raise ValueError("not a tree object")
    position = 0
    while position < len(content):
        space = content.index(b" ", position)
        end = content.index(b"\0", space)
        yield (
            content[position:space],
            content[space + 1 : end].decode(errors="surrogateescape"),
            content[end + 1 : end + 21].hex(),
        )
        position = end + 21


def _place(store: _GitObjectStore, root: str, wanted: str) -> str | None:
    """The shallowest directory of *root* whose tree is *wanted*; "" is *root* itself."""
    level, seen = [("", root)], {root}
    while level:
        below = []
        for path, tree in level:
            if tree == wanted:
                return path
            for mode, name, oid in _entries(store, tree):
                if mode == _TREE and (oid == wanted or oid not in seen):
                    seen.add(oid)
                    below.append((f"{path}/{name}" if path else name, oid))
        level = below
    return None


def committed_source(repo_root: Path, commit: str) -> CommittedSource | None:
    """The product's directory in *commit*, or None when the checkout does not hold that commit."""
    try:
        checkout = _checkout(repo_root)
        if checkout is None:
            return None
        top, prefix = checkout
        store = _GitObjectStore(top)
        named = store.commit_tree(commit)
        there = store.tree_at(named, prefix)
        head = _head_commit(top)
        source = store.tree_at(store.commit_tree(head), prefix) if head else None
        if source is not None and source != named:
            # Its own place in the checkout first: the same tree may lie elsewhere too.
            place = prefix if source == there else _place(store, named, source)
            if place is not None:
                return CommittedSource(store, source, place)
        if prefix and there is not None and source != named:
            return CommittedSource(store, there, prefix)
        return CommittedSource(store, named, "")
    except _UNREADABLE:
        return None


def revision_differences(
    committed: CommittedSource,
    product_files: Mapping[str, bytes],
    *,
    directories: Collection[str],
    generated: Collection[str],
    commit: str,
) -> list[Refusal]:
    """One refusal per product file of the subject that is not exactly the commit's.

    *product_files* are the bound product-authored files by repository-relative path, *directories*
    the declared package directories and *generated* the paths the package build generates. A module
    the commit holds in a declared package and the source does not is a difference too.
    """
    differences: dict[str, str] = {}
    try:
        for path, content in product_files.items():
            recorded = committed.blob(path)
            if recorded is None:
                differences[path] = f"{commit} holds no such file"
            elif recorded != content:
                differences[path] = f"its bytes are not those {commit} holds"
        for directory in directories:
            for name in committed.files(directory):
                path = f"{directory}/{name}"
                if (
                    name.endswith(".py")
                    and path not in product_files
                    and path not in generated
                ):
                    differences[path] = f"{commit} holds it and the source does not"
    except _UNREADABLE as exc:
        return [
            Refusal(
                "source_revision_unreadable",
                "--source-revision",
                f"the objects of {commit} cannot be read: {exc}",
            )
        ]
    return [
        Refusal(
            "source_differs_from_revision",
            path,
            f"{why}; the closure binds the source of exactly that commit",
        )
        for path, why in sorted(differences.items())
    ]


__all__ = ["CommittedSource", "committed_source", "revision_differences"]
