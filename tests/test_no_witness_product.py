"""Nothing in the compiler's source names a product that only serves as a witness of it.

l9-state and Advertising-Bot show what the compiler can do. A rule, a template or a default that
knew one of them would help that product alone. The only texts that may name one are schemas of the
Foundation, copied byte for byte: their records pin the digest, so nothing can be written into them.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import pytest
import yaml

SOURCE = Path(__file__).resolve().parents[1] / "src"
SCHEMAS = SOURCE / "l9_semantic_compiler" / "resources" / "conformance"
# Each name as a word, in a coordinate, a module, a class or a path.
WITNESS = re.compile(
    r"advertising[-_ .]?bot|\bads-host\b|l9[-_ .]?state(?![a-z])|urn:l9:state\b",
    re.IGNORECASE,
)


def pinned() -> dict[str, str]:
    """The copied schemas and the digest the record beside each of them pins."""
    found: dict[str, str] = {}
    for record in SCHEMAS.glob("*.yaml"):
        schemas = yaml.safe_load(record.read_text(encoding="utf-8")).get("schemas")
        if isinstance(schemas, dict):
            found |= {entry["path"]: entry["digest"] for entry in schemas.values()}
    return found


def named(text: str) -> list[str]:
    return sorted({match.group(0) for match in WITNESS.finditer(text)})


def test_no_source_file_names_a_witness_product() -> None:
    copies, looked_at, wrong = pinned(), 0, {}
    for path in sorted(SOURCE.rglob("*")):
        made_by_tools = "__pycache__" in path.parts or "egg-info" in str(path.parent)
        if not path.is_file() or made_by_tools:
            continue
        looked_at += 1
        raw = path.read_bytes()
        if path.parent == SCHEMAS and path.name in copies:
            digest = "sha256:" + hashlib.sha256(raw).hexdigest()
            assert digest == copies[path.name], f"{path.name} is not the copy"
            continue
        text = f"{path.relative_to(SOURCE)}\n{raw.decode('utf-8')}"
        if found := named(text):
            wrong[str(path.relative_to(SOURCE))] = found
    assert copies and looked_at > len(copies)
    assert wrong == {}


@pytest.mark.parametrize(
    "text",
    [
        'if product_ref == "l9.advertising-bot":',
        "from advertising_bot_service import ledger_store",
        "class AdvertisingBot:",
        "ADS-HOST-TENANT",
        "Quantum-L9/l9-state",
        "import l9_state",
        "class L9State:",
        "urn:l9:state:contract:StateStorePort",
    ],
)
def test_the_search_finds_a_name(text: str) -> None:
    assert named(text)


@pytest.mark.parametrize(
    "text", ["l9_statement", "urn:l9:statement", "the state of it"]
)
def test_the_search_leaves_other_words_alone(text: str) -> None:
    assert not named(text)
