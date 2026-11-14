"""Repository-contract index and the AGENTS.md contracts block (ADR-0004, "Emitted repository contracts").

Stable public module. ``node-build`` emits ``.l9/repo-contracts.json`` (``l9.repo-contracts/v1``):
the sorted ``{path, schema}`` list of every contract file the birth package emits. A born
repository's ``AGENTS.md`` is product-authored prose, so the compiler never emits it; instead these
two pure functions let a birth step (or the product) carry the contract list into it:

* :func:`render_agents_contracts_block` renders the marker-delimited markdown block;
* :func:`apply_agents_contracts_block` inserts it into existing ``AGENTS.md`` text, replacing a
  prior block in place. Both are deterministic and idempotent.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

REPO_CONTRACTS_SCHEMA = "l9.repo-contracts/v1"
REPO_CONTRACTS_FILE = ".l9/repo-contracts.json"
BLOCK_BEGIN = "<!-- l9:repo-contracts:begin -->"
BLOCK_END = "<!-- l9:repo-contracts:end -->"
MINIMAL_AGENTS_HEADER = "# Agent contract\n\n"

# A contract path is repository-relative POSIX; a schema is a versioned coordinate.
_PATH = re.compile(r"^(?!/)(?!.*(?:^|/)\.\.?(?:/|$))[A-Za-z0-9_.\-/]+$")
_SCHEMA = re.compile(r"^[a-z0-9][a-z0-9.\-]*/v[0-9]+$")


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
