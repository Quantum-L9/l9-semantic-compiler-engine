"""Shared pieces of the ``l9.binding/json-schema-2020-12@2`` candidate tests (ADR-0018).

``accepts`` and the generators below are written from the text of
``l9.schema/structural-requirements-ir@1`` and import nothing of the compiler, so a misreading in the
compiler is not repeated here.

The fixtures are the bytes of the Foundation candidate, pinned by git blob id in
``test_structural_requirements.py``. No Foundation revision is named: the candidate moves until it
is admitted, its content is what is tested.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import os
import random
import re
import subprocess
from pathlib import Path
from typing import Any

import yaml

FIXTURES = Path(__file__).parent / "fixtures" / "structural_requirements"
SCHEMA_PATH = FIXTURES / "structural_requirements_ir.schema.yaml"
BINDING_PATH = FIXTURES / "json_schema_2020_12_v2.binding.yaml"
ADMITTED_CATALOG = Path("authority/admitted/.github/binding_catalog.yaml")
GATE = "l9.semantic-compiler.gate/json-schema-2-pending-foundation-admission@1"
BINDING = "l9.binding/json-schema-2020-12@2"
DIGEST = "structural_requirements_digest"
SPECIMENS = ("notice_target", "outline", "parcel_manifest", "reading_series")


def small_budget(monkeypatch: Any) -> None:
    """A fifth of the self-check's budget: every rule about it holds for any size of it."""
    module = "l9_semantic_compiler.passes.enforcement_witness"
    monkeypatch.setattr(f"{module}.WORK_STEPS", 1_200_000)
    monkeypatch.setattr(f"{module}.CONSTRUCT_STEPS", 100_000)


def git_blob(raw: bytes) -> str:
    return hashlib.sha1(
        b"blob %d\0" % len(raw) + raw, usedforsecurity=False
    ).hexdigest()


def candidate_catalog() -> bytes:
    """The candidate binding catalog: the admitted one with @2 after @1."""
    admitted = ADMITTED_CATALOG.read_bytes()
    at = admitted.index(b"- id: pytest/v1\n")
    return admitted[:at] + BINDING_PATH.read_bytes() + admitted[at:]


def commit_candidate(root: Path, files: dict[str, bytes]) -> str:
    """One commit holding *files*; returns its id."""
    for name, raw in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    env = {
        **os.environ,
        **{f"GIT_{who}_NAME": "t" for who in ("AUTHOR", "COMMITTER")},
        **{f"GIT_{who}_EMAIL": "t@example.invalid" for who in ("AUTHOR", "COMMITTER")},
    }
    for command in (
        ["git", "init", "-q"],
        ["git", "add", "semantics"],
        ["git", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "candidate"],
    ):
        subprocess.run(command, cwd=root, env=env, check=True)
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    )
    return done.stdout.strip()


def candidate_files() -> dict[str, bytes]:
    return {
        "semantics/structural_requirements_ir.schema.yaml": SCHEMA_PATH.read_bytes(),
        "semantics/binding_catalog.yaml": candidate_catalog(),
    }


def specimen(name: str) -> dict[str, Any]:
    return yaml.safe_load((FIXTURES / "positive" / f"{name}.yaml").read_text())


def request(source: Path, output_root: Path, **changes: Any) -> dict[str, Any]:
    raw = source.read_bytes()
    return {
        "schema": "l9.semantic-compile-request/v1",
        "authorized": True,
        "semantic_spec": {
            "path": str(source),
            "ref": "urn:example:structural-requirements",
            "revision": "1",
            "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
        },
        "compilation_profile": {
            "ref": "l9.compilation/example@1",
            "revision": "version:1",
            "digest": "sha256:" + "a" * 64,
        },
        "outputs": [
            {
                "id": "schema",
                "path": "contract.schema.json",
                "target_ir_contract": "l9.json-schema-ir/v1",
                "binding_chain": [BINDING],
            }
        ],
        "output_root": str(output_root),
        **changes,
    }


# --- the grammar, read again from its text -----------------------------------------------------
def _same(left: Any, right: Any) -> bool:
    if isinstance(left, bool) or isinstance(right, bool):
        return left is right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left == right
    if type(left) is not type(right):
        return False
    if isinstance(left, list):
        return len(left) == len(right) and all(map(_same, left, right))
    if isinstance(left, dict):
        return set(left) == set(right) and all(_same(left[k], right[k]) for k in left)
    return left == right


def _date_time(text: str) -> bool:
    found = re.fullmatch(
        r"(\d{4})-(\d\d)-(\d\d)[Tt](\d\d):(\d\d):(\d\d)(\.\d+)?([Zz]|[+-](\d\d):(\d\d))",
        text,
        re.ASCII,
    )
    if not found:
        return False
    year, month, day, hour, minute, second = map(int, found.group(1, 2, 3, 4, 5, 6))
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return (
        1 <= month <= 12
        and 1 <= day <= days[month - 1]
        and hour <= 23
        and minute <= 59
        and second <= 59
        and (found[9] is None or (int(found[9]) <= 23 and int(found[10]) <= 59))
    )


def _matches(pattern: str, text: str) -> bool:
    # $ outside a class is the very end of the text, which Python spells \Z.
    spelled, in_class, index = "", False, 0
    while index < len(pattern):
        char = pattern[index]
        if char == "\\":
            spelled += pattern[index : index + 2]
            index += 2
            continue
        in_class = (in_class or char == "[") and char != "]"
        spelled += r"\Z" if char == "$" and not in_class else char
        index += 1
    return re.search(spelled, text) is not None


def accepts(shape: dict, value: Any, definitions: dict) -> bool:
    def inner(other: dict, part: Any = value) -> bool:
        return accepts(other, part, definitions)

    if "definition" in shape:
        return inner(definitions[shape["definition"]])
    if "const" in shape:
        return _same(value, shape["const"])
    if "enum" in shape:
        return any(_same(value, literal) for literal in shape["enum"])
    if "all_of" in shape:
        return all([inner(member) for member in shape["all_of"]])
    if "any_of" in shape:
        return any([inner(member) for member in shape["any_of"]])
    if "one_of" in shape:
        return [inner(member) for member in shape["one_of"]].count(True) == 1
    if "not" in shape:
        return not inner(shape["not"])
    if "when" in shape:
        if inner(shape["when"]):
            return inner(shape["then"])
        return "else" not in shape or inner(shape["else"])
    kind = shape["type"]
    if kind == "any":
        return True
    if kind == "null":
        return value is None
    if kind == "boolean":
        return value is True or value is False
    if kind == "semantic_digest":
        return isinstance(value, str) and bool(
            re.fullmatch("sha256:[0-9a-f]{64}", value)
        )
    if kind == "reference":
        return isinstance(value, str) and value != ""
    if kind in ("integer", "number"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return False
        if kind == "integer" and value != math.floor(value):
            return False
        return not (
            ("minimum" in shape and value < shape["minimum"])
            or ("maximum" in shape and value > shape["maximum"])
            or ("exclusive_minimum" in shape and value <= shape["exclusive_minimum"])
            or ("exclusive_maximum" in shape and value >= shape["exclusive_maximum"])
        )

    def sized(unit: str, size: int) -> bool:
        return size >= shape.get(f"min_{unit}", 0) and size <= shape.get(
            f"max_{unit}", size
        )

    if kind == "string":
        return (
            isinstance(value, str)
            and sized("length", len(value))
            and ("pattern" not in shape or _matches(shape["pattern"], value))
            and ("format" not in shape or _date_time(value))
        )
    if kind == "array":
        if not isinstance(value, list) or not sized("items", len(value)):
            return False
        if shape.get("unique_items") and any(
            _same(item, other) for i, item in enumerate(value) for other in value[:i]
        ):
            return False
        return all(inner(shape["items"], item) for item in value)
    assert kind == "object", shape
    if not isinstance(value, dict) or not sized("properties", len(value)):
        return False
    if any(name not in value for name in shape["required"]):
        return False
    for name, item in value.items():
        if "property_names" in shape and not inner(shape["property_names"], name):
            return False
        if name in shape["properties"]:
            if not inner(shape["properties"][name], item):
                return False
        elif shape["additional_properties"] is False:
            return False
        elif shape["additional_properties"] is not True and not inner(
            shape["additional_properties"], item
        ):
            return False
    return True


# --- random documents and values ---------------------------------------------------------------
_TYPES = (
    "string",
    "integer",
    "number",
    "boolean",
    "null",
    "object",
    "array",
    "semantic_digest",
    "reference",
    "any",
)
_NAMES = ("a", "b", "kind", "é", "$ref", "x/y", "title", "$comment")
_TEXTS = (
    *("", "a", "ab", "abc", "A1", "a\n", "é", "\U0001f600", "1", "true", "x y"),
    "2024-02-29T23:59:59Z",
    "2023-02-29T00:00:00Z",
    "1998-12-31T23:59:60Z",
    "2024-01-01T00:00:00.5+05:30",
    "2024-01-01T00:00:00Z\n",
    "sha256:" + "a" * 64,
    "sha256:" + "a" * 64 + "\n",
)
_PATTERNS = ("^[a-z]+$", "^a", "b$", "^(?:a|ab)$", "[0-9]", "^[^a$]*$", "^(?!a)", "$")


class Generator:
    """Random valid shapes and values; one seed, one sequence."""

    def __init__(self, seed: int) -> None:
        self.random = random.Random(seed)

    def _range(self, unit: str, top: int) -> dict[str, int]:
        low = self.random.randint(0, top)
        out = {f"min_{unit}": low} if self.random.random() < 0.4 else {}
        if self.random.random() < 0.4:
            out[f"max_{unit}"] = self.random.randint(low if out else 0, top + 1)
        return out

    def shape(self, depth: int, names: tuple[str, ...]) -> dict[str, Any]:
        pick, chance = self.random.choice, self.random.random
        roll = chance()
        if depth and roll < 0.3:
            kind = pick(("all_of", "any_of", "one_of", "not", "when"))
            if kind == "not":
                return {"not": self.shape(depth - 1, names)}
            if kind == "when":
                parts = ("when", "then", *(("else",) if chance() < 0.6 else ()))
                return {part: self.shape(depth - 1, names) for part in parts}
            count = self.random.randint(2, 3)
            return {kind: [self.shape(depth - 1, names) for _ in range(count)]}
        if names and roll < 0.36:
            return {"definition": pick(names)}
        if roll < 0.45:
            return {"const": pick((0, 1, 2, -1, True, False, None, "", "a", "é", "1"))}
        if roll < 0.52:
            pool = (0, 1, 2, True, False, None, "", "a", "ab")
            return {"enum": self.random.sample(pool, self.random.randint(1, 4))}
        kind = pick((*_TYPES, *(("object", "array") * 2 if depth else ())))
        shape: dict[str, Any] = {"type": kind}
        if kind == "string":
            roll = chance()
            if roll < 0.2:
                return {**shape, "format": "rfc3339_date_time_no_leap_second"}
            shape |= self._range("length", 3)
            if roll < 0.6:
                shape["pattern"] = pick(_PATTERNS)
        elif kind in ("integer", "number"):
            for bound in (
                "minimum",
                "maximum",
                "exclusive_minimum",
                "exclusive_maximum",
            ):
                if chance() < 0.25:
                    shape[bound] = self.random.randint(-3, 3)
        elif kind == "array":
            shape["items"] = self.shape(depth - 1, names) if depth else {"type": "any"}
            shape |= self._range("items", 3)
            if chance() < 0.4:
                shape["unique_items"] = True
        elif kind == "object":
            named = self.random.sample(_NAMES, self.random.randint(0, 3))
            child = {"type": "any"}
            shape["properties"] = {
                n: self.shape(depth - 1, names) if depth else child for n in named
            }
            shape["required"] = [n for n in named if chance() < 0.5]
            shape["additional_properties"] = pick(
                (True, False, self.shape(depth - 1, names) if depth else child)
            )
            if chance() < 0.25:
                shape["property_names"] = {"type": "string", "max_length": 4}
            shape |= self._range("properties", 3)
        return shape

    def value(self, depth: int) -> Any:
        roll = self.random.random()
        if depth and roll < 0.3:
            return [self.value(depth - 1) for _ in range(self.random.randint(0, 4))]
        if depth and roll < 0.65:
            names = self.random.sample((*_NAMES, "c", "longname"), 4)
            return {
                n: self.value(depth - 1) for n in names[: self.random.randint(0, 4)]
            }
        pool = (None, True, False, 0, 1, 1.0, 2, 2.5, -1, -3, 3, 0.5, 1e2, *_TEXTS)
        return self.random.choice(pool)

    def document(self) -> dict[str, Any]:
        """A document with random shapes; it may still break a rule."""
        names = ("d1", "d2")[: self.random.randint(0, 2)]
        document = specimen("parcel_manifest")
        document["definitions"] = {name: self.shape(2, names) for name in names}
        document["root"] = self.shape(3, names)
        return document


# --- damaged schemas ---------------------------------------------------------------------------
_ONE_LESS = {"minLength", "minItems", "minProperties", "minimum", "exclusiveMinimum"}
_ONE_MORE = {"maxLength", "maxItems", "maxProperties", "maximum", "exclusiveMaximum"}
_SUBSCHEMA = {
    "additionalProperties",
    "propertyNames",
    "items",
    "not",
    "if",
    "then",
    "else",
}


def schema_nodes(schema: dict, path: tuple = ()) -> list[tuple[tuple, dict]]:
    """Every schema object of a rendered schema, by position; property names are not keywords."""
    found = [(path, schema)]
    for keyword, value in schema.items():
        if keyword in ("properties", "$defs"):
            for name, child in value.items():
                found += schema_nodes(child, (*path, keyword, name))
        elif keyword in ("allOf", "anyOf", "oneOf"):
            for index, child in enumerate(value):
                found += schema_nodes(child, (*path, keyword, index))
        elif keyword in _SUBSCHEMA and isinstance(value, dict):
            found += schema_nodes(value, (*path, keyword))
    return found


def _changed(schema: dict, path: tuple, change: dict, drop: str | None = None) -> dict:
    out = copy.deepcopy(schema)
    node = out
    for key in path:
        node = node[key]
    if drop is not None:
        node.pop(drop)
    node.update(copy.deepcopy(change))
    return out


def _weaker(keyword: str, value: Any, node: dict) -> list[dict]:
    """Replacements of one keyword that let more through at its own schema object."""
    if keyword in _ONE_LESS:
        return [{keyword: value - 1}] if value > 0 or "Length" not in keyword else []
    if keyword in _ONE_MORE:
        return [{keyword: value + 1}]
    if keyword == "type":
        wider = "number" if value == "integer" else [value, "null"]
        return [{"type": wider if value != "null" else ["null", "string"]}]
    if keyword == "required":
        return [{"required": [n for n in value if n != name]} for name in value]
    if keyword == "pattern":
        return [{"pattern": value.replace(r"(?![\s\S])", "$")}, {"pattern": ""}]
    if keyword == "enum":
        return [{"enum": [*value, "\u2603"]}]
    if keyword == "additionalProperties":
        return [{keyword: True}] if value is not True else []
    if keyword == "uniqueItems":
        return [{keyword: False}]
    if keyword == "allOf":
        return [{"allOf": value[1:]}, {"allOf": [value[0], {}]}]
    if keyword == "anyOf":
        return [{"anyOf": [*value, {}]}]
    if keyword == "const":
        return [{keyword: "\u2603"}]
    if keyword == "$ref":
        return [{keyword: "#/$defs/" + "open"}]
    if keyword in ("items", "propertyNames", "then", "else"):
        return [{keyword: {}}] if value != {} else []
    if keyword == "if":
        return [{keyword: {"not": {}}}]
    if keyword == "not":
        return [{keyword: {"not": {}}}]
    if keyword == "properties":
        return [{keyword: {**value, n: {}}} for n, child in value.items() if child]
    return []


def damaged(schema: dict) -> list[tuple[str, str, dict]]:
    """(kind, keyword, schema) for every single deletion, weakening and strengthening.

    ``$schema``, ``$id`` and ``$comment`` stay intact in all of them.
    """
    out: list[tuple[str, str, dict]] = []
    kept = ("$schema", "$id", "$comment", "$defs")
    for path, node in schema_nodes(schema):
        for keyword, value in node.items():
            if keyword in kept:
                continue
            out.append(("delete", keyword, _changed(schema, path, {}, keyword)))
            for change in _weaker(keyword, value, node):
                weak = _changed(schema, path, change)
                if keyword == "$ref":
                    weak["$defs"]["open"] = {}
                out.append(("weaken", keyword, weak))
            if keyword == "oneOf":
                weak = _changed(schema, path, {"anyOf": value}, "oneOf")
                out.append(("weaken", keyword, weak))
        for change in (
            {"dependentRequired": {"a": ["b"]}},
            {"format": "date-time"},
            {"multipleOf": 7},
            {"unevaluatedProperties": False},
            {"contains": {"const": 1}},
            {"minLength": 9},
            {"x-unknown": 1},
        ):
            if not set(change) & set(node):
                keyword = next(iter(change))
                out.append(("strengthen", keyword, _changed(schema, path, change)))
    return out


def as_bytes(schema: dict) -> bytes:
    return json.dumps(schema).encode()
