"""Repository-contract index, compiled-document drift check and the AGENTS.md contracts block.

Stable public module (ADR-0004 "Emitted repository contracts", ADR-0005 "Compiled node
documentation"). ``node-build`` emits ``.l9/repo-contracts.json`` (``l9.repo-contracts/v1``): the
sorted ``{path, schema}`` list of every contract file the birth package emits and, since 0.14.0,
``compiled_documents``: the sorted ``{path, sha256}`` list of the compiler-owned root documents
(``AGENTS.md``, ``ARCHITECTURE.md``, ``README.md``, ``llm.txt``).

* :func:`compiled_document_entries` validates that list;
* :func:`declared_tooling_profile` reads ``tooling_profile`` (``python``, ``typescript`` or
  ``python+typescript``; absent when the node's ecosystems are undeclared, ADR-0006);
* :func:`check_compiled_documents` compares a repository's root documents with it (drift);
* :func:`render_agents_contracts_block` renders the marker-delimited markdown block the compiled
  ``AGENTS.md`` carries;
* :func:`apply_agents_contracts_block` inserts it into existing ``AGENTS.md`` text, replacing a
  prior block in place. Kept for consumers of 0.13.0; ADR-0005 supersedes the product-authored
  ``AGENTS.md`` it served. Both are deterministic and idempotent.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

REPO_CONTRACTS_SCHEMA = "l9.repo-contracts/v1"
REPO_CONTRACTS_FILE = ".l9/repo-contracts.json"
BLOCK_BEGIN = "<!-- l9:repo-contracts:begin -->"
BLOCK_END = "<!-- l9:repo-contracts:end -->"
MINIMAL_AGENTS_HEADER = "# Agent contract\n\n"

# A contract path is repository-relative POSIX; a schema is a versioned coordinate.
_PATH = re.compile(r"^(?!/)(?!.*(?:^|/)\.\.?(?:/|$))[A-Za-z0-9_.\-/]+$")
_SCHEMA = re.compile(r"^[a-z0-9][a-z0-9.\-]*/v[0-9]+$")
_SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
# The tooling profiles a node may declare through its ecosystems (ADR-0006).
TOOLING_PROFILES = ("python", "python+typescript", "typescript")
# The compiler-owned root documents, always all four (ADR-0005).
COMPILED_DOCUMENTS = ("AGENTS.md", "ARCHITECTURE.md", "README.md", "llm.txt")
# Compiled and recorded only when the repository declares operating rules for it (ADR-0011).
OPTIONAL_COMPILED_DOCUMENTS = ("CLAUDE.md",)


def contract_entries(contracts: Any) -> list[dict[str, str]]:
    """Validated ``{path, schema}`` entries sorted by path.

    Accepts the ``l9.repo-contracts/v1`` document or its ``contracts`` list. Refuses (ValueError)
    a malformed entry, a duplicate path, or a marker inside a value, never repairing it.
    """
    if isinstance(contracts, Mapping):
        if contracts.get("schema") != REPO_CONTRACTS_SCHEMA:
            raise ValueError(
                f"repo contracts document must declare {REPO_CONTRACTS_SCHEMA}"
            )
        contracts = contracts.get("contracts")
    if isinstance(contracts, (str, bytes)) or not isinstance(contracts, Sequence):
        raise ValueError("contracts must be a list of {path, schema} entries")
    entries: dict[str, dict[str, str]] = {}
    for entry in contracts:
        if not isinstance(entry, Mapping) or set(entry) != {"path", "schema"}:
            raise ValueError("each contract entry is exactly {path, schema}")
        path, schema = entry["path"], entry["schema"]
        if not isinstance(path, str) or not _PATH.fullmatch(path):
            raise ValueError(f"contract path is not repository-relative: {path!r}")
        if not isinstance(schema, str) or not _SCHEMA.fullmatch(schema):
            raise ValueError(
                f"contract schema is not a versioned coordinate: {schema!r}"
            )
        if path in entries:
            raise ValueError(f"contract path listed twice: {path}")
        entries[path] = {"path": path, "schema": schema}
    return [entries[path] for path in sorted(entries)]


def render_agents_contracts_block(contracts: Any) -> str:
    """The marker-delimited AGENTS.md block listing the emitted contracts; ends with a newline."""
    lines = [
        BLOCK_BEGIN,
        "## Repository contracts",
        "",
        f"Emitted by l9-semantic-compiler and indexed in `{REPO_CONTRACTS_FILE}`. These files are "
        "derived, not semantic authority: regenerate them, never edit them by hand. Do not edit "
        "between these markers.",
        "",
    ]
    lines += [f"- `{e['path']}` (`{e['schema']}`)" for e in contract_entries(contracts)]
    lines.append(BLOCK_END)
    return "\n".join(lines) + "\n"


def apply_agents_contracts_block(agents_md_text: str | None, block: str) -> str:
    """Insert *block* into AGENTS.md text: replace in place, append, or create a minimal file.

    * ``None`` - a minimal ``# Agent contract`` file holding only the block;
    * markers present - exactly one begin/end pair is replaced in place; prose around it is kept;
    * markers absent - the block is appended after exactly one blank line.

    Refuses (ValueError) a block that is not one marker pair, or text whose markers are unpaired,
    repeated or out of order. Idempotent: applying the same block twice changes nothing.
    """
    if not isinstance(block, str) or not block.startswith(BLOCK_BEGIN):
        raise ValueError("block must start with the begin marker")
    if not block.endswith("\n"):
        block += "\n"
    if (
        block.count(BLOCK_BEGIN) != 1
        or block.count(BLOCK_END) != 1
        or not block.endswith(BLOCK_END + "\n")
    ):
        raise ValueError(
            "block must hold exactly one marker pair and end with the end marker"
        )
    if agents_md_text is None:
        return MINIMAL_AGENTS_HEADER + block
    begins, ends = agents_md_text.count(BLOCK_BEGIN), agents_md_text.count(BLOCK_END)
    if begins == 0 and ends == 0:
        body = agents_md_text.rstrip("\n")
        return (body + "\n\n" + block) if body else block
    start, end = agents_md_text.find(BLOCK_BEGIN), agents_md_text.find(BLOCK_END)
    if begins != 1 or ends != 1 or end < start:
        raise ValueError(
            "AGENTS.md holds unpaired, repeated or out-of-order contract markers"
        )
    stop = end + len(BLOCK_END)
    if agents_md_text.startswith("\n", stop):
        stop += 1
    return agents_md_text[:start] + block + agents_md_text[stop:]


def compiled_document_entries(entries: Any) -> list[dict[str, str]]:
    """Validated ``{path, sha256}`` entries sorted by path (``sha256`` is ``sha256:<64 hex>``).

    Refuses (ValueError) anything but the four compiled root documents, each once, and optionally
    ``CLAUDE.md`` when operating rules compile it (ADR-0011).
    """
    if isinstance(entries, (str, bytes)) or not isinstance(entries, Sequence):
        raise ValueError("compiled_documents must be a list of {path, sha256} entries")
    found: dict[str, dict[str, str]] = {}
    for entry in entries:
        if not isinstance(entry, Mapping) or set(entry) != {"path", "sha256"}:
            raise ValueError("each compiled document entry is exactly {path, sha256}")
        path, sha = entry["path"], entry["sha256"]
        if path not in COMPILED_DOCUMENTS + OPTIONAL_COMPILED_DOCUMENTS:
            raise ValueError(f"not a compiled root document: {path!r}")
        if not isinstance(sha, str) or not _SHA256.fullmatch(sha):
            raise ValueError(f"compiled document digest is not sha256:<hex>: {sha!r}")
        if path in found:
            raise ValueError(f"compiled document listed twice: {path}")
        found[path] = {"path": path, "sha256": sha}
    if not set(COMPILED_DOCUMENTS) <= set(found):
        raise ValueError(
            "compiled_documents must list all of " + ", ".join(COMPILED_DOCUMENTS)
        )
    return [found[path] for path in sorted(found)]


def check_compiled_documents(root: str | Path) -> list[dict[str, str]]:
    """Drift between a repository root's compiled documents and its ``.l9/repo-contracts.json``.

    Observational: reads only, never repairs. Returns one ``{path, status}`` per document whose
    bytes do not match its recorded digest (``status``: ``missing`` or ``modified``); an empty
    list means no drift. Refuses (ValueError) an index that is absent, malformed, or records no
    ``compiled_documents``: drift cannot be judged against nothing.
    """
    base = Path(root)
    index_path = base / REPO_CONTRACTS_FILE
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{REPO_CONTRACTS_FILE} is absent or not JSON") from exc
    if not isinstance(index, Mapping) or index.get("schema") != REPO_CONTRACTS_SCHEMA:
        raise ValueError(
            f"{REPO_CONTRACTS_FILE} does not declare {REPO_CONTRACTS_SCHEMA}"
        )
    if "compiled_documents" not in index:
        raise ValueError(f"{REPO_CONTRACTS_FILE} records no compiled_documents")
    drift: list[dict[str, str]] = []
    for entry in compiled_document_entries(index["compiled_documents"]):
        path = base / entry["path"]
        if not path.is_file() or path.is_symlink():
            drift.append({"path": entry["path"], "status": "missing"})
            continue
        observed = "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
        if observed != entry["sha256"]:
            drift.append({"path": entry["path"], "status": "modified"})
    return drift


def declared_tooling_profile(index: Any) -> str | None:
    """The ``tooling_profile`` of an ``l9.repo-contracts/v1`` document, or ``None`` when absent.

    Absent means the node's ecosystems are undeclared: a consumer must refuse, never guess.
    Refuses (ValueError) a document of another schema or a value outside :data:`TOOLING_PROFILES`.
    """
    if not isinstance(index, Mapping) or index.get("schema") != REPO_CONTRACTS_SCHEMA:
        raise ValueError(
            f"repo contracts document must declare {REPO_CONTRACTS_SCHEMA}"
        )
    if "tooling_profile" not in index:
        return None
    profile = index["tooling_profile"]
    if profile not in TOOLING_PROFILES:
        raise ValueError(
            f"tooling_profile is not one of {TOOLING_PROFILES}: {profile!r}"
        )
    return str(profile)
