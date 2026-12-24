"""Declared operating rules: the typed source of agent instructions (ADR-0011).

A repository declares one ``l9.operating-rules/v1`` file as a ``source_surfaces.authoritative``
entry with the semantic role ``compiled_operating_rules``, under a declared documentation root.
Its rules are compiled into the agent documents they name (``AGENTS.md``, ``CLAUDE.md``).

A rule either states an instruction (``statement``) or points at the file that owns it (``topic``
plus ``authority``). The compiler copies the text; it never infers, merges or ranks rules. A
malformed, duplicated or dangling rule refuses the compile and names the rule.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Mapping, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from ..engine.canonical import digest
from ..engine.errors import AmbiguousSemantics, UnresolvedReference

OPERATING_RULES_SCHEMA = "l9.operating-rules/v1"
OPERATING_RULES_ROLE = "compiled_operating_rules"
RULE_DOCUMENTS = ("AGENTS.md", "CLAUDE.md")

_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
# Every string that opens or closes an HTML comment in the WHATWG HTML tokenizer: "<!--" opens one
# (and covers the abrupt "<!-->" and "<!--->" forms); "-->" closes one, and so does "--!>" (comment
# end bang state). Rule text with any of them could open or end a comment in the compiled document
# and swallow or expose the compiler's comment-delimited regions. Plain substring tests, not a
# regex: the set is closed, and none of these delimiters has a case or whitespace variant.
_COMMENT_DELIMITERS = ("<!--", "-->", "--!>")


def _carries_comment_delimiter(text: str) -> bool:
    return any(delimiter in text for delimiter in _COMMENT_DELIMITERS)


_TOP_KEYS = {"schema", "sections", "rules"}
_SECTION_KEYS = {"id", "title"}
_RULE_KEYS = {
    "id",
    "section",
    "documents",
    "statement",
    "topic",
    "authority",
    "supersedes",
}


class _StrictLoader(yaml.SafeLoader):
    """Safe YAML that refuses a duplicate mapping key: the last one would win silently."""


def _strict_mapping(loader: yaml.SafeLoader, node: yaml.MappingNode) -> dict:
    keys = [loader.construct_object(key, deep=True) for key, _ in node.value]
    for key in keys:
        if keys.count(key) > 1:
            raise yaml.constructor.ConstructorError(
                None, None, f"duplicate key {key!r}", node.start_mark
            )
    return loader.construct_mapping(node, deep=True)


_StrictLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _strict_mapping
)


def _refuse(message: str, field: str, **diagnostics: Any) -> UnresolvedReference:
    return UnresolvedReference(message, diagnostics={"field": field, **diagnostics})


def _keys(entry: Any, allowed: set[str], field: str) -> Mapping[str, Any]:
    if not isinstance(entry, Mapping):
        raise _refuse("operating rules entry is not a mapping", field)
    unknown = sorted(str(k) for k in entry if k not in allowed)
    if unknown:
        raise _refuse(
            "operating rules entry has unknown fields", field, unknown=unknown
        )
    return entry


def _line(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise _refuse("operating rules text is not a non-empty string", field)
    line = " ".join(value.split())
    if _carries_comment_delimiter(value) or _carries_comment_delimiter(line):
        raise _refuse("operating rules text carries a comment marker", field)
    return line


def _identifier(value: Any, field: str) -> str:
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise _refuse("operating rules id is not lower-kebab-case", field, id=value)
    return value


def _names(value: Any, field: str) -> list[str]:
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(v, str) for v in value)
        or len(set(value)) != len(value)
    ):
        raise _refuse("operating rules field is not a list of distinct names", field)
    return list(value)


def _authority(value: Any, field: str, repo_root: Path) -> str:
    """``path`` or ``path#fragment``: the path exists here and the fragment occurs in it."""
    if not isinstance(value, str) or not value or "\\" in value or "`" in value:
        raise _refuse("rule authority is not a repository path", field, authority=value)
    if _carries_comment_delimiter(value):
        # The authority is copied into the compiled document too (render_operating_rules).
        raise _refuse(
            "operating rules text carries a comment marker", field, authority=value
        )
    raw, _, fragment = value.partition("#")
    normalized = posixpath.normpath(raw)
    if PurePosixPath(raw).is_absolute() or PurePosixPath(normalized).parts[:1] == (
        "..",
    ):
        raise _refuse("rule authority escapes the repository", field, authority=value)
    base = repo_root.resolve()
    path = (base / normalized).resolve()
    if base not in path.parents or not path.exists():
        raise _refuse("rule authority does not exist", field, authority=value)
    if fragment and (
        not path.is_file()
        or fragment not in path.read_text(encoding="utf-8", errors="replace")
    ):
        raise _refuse(
            "rule authority fragment does not occur in its file", field, authority=value
        )
    return value


def _sections(value: Any) -> list[tuple[str, str]]:
    if not isinstance(value, list) or not value:
        raise _refuse("operating rules declare no sections", "sections")
    sections: list[tuple[str, str]] = []
    for index, raw in enumerate(value):
        field = f"sections[{index}]"
        entry = _keys(raw, _SECTION_KEYS, field)
        identifier = _identifier(entry.get("id"), f"{field}.id")
        if any(identifier == known for known, _ in sections):
            raise AmbiguousSemantics(
                "operating rules section id is declared twice",
                diagnostics={"field": field, "id": identifier},
            )
        sections.append((identifier, _line(entry.get("title"), f"{field}.title")))
    return sections


def _rule(raw: Any, index: int, sections: set[str], repo_root: Path) -> dict[str, Any]:
    entry = _keys(raw, _RULE_KEYS, f"rules[{index}]")
    identifier = _identifier(entry.get("id"), f"rules[{index}].id")
    field = f"rules[{identifier}]"
    section = entry.get("section")
    if section not in sections:
        raise _refuse(
            "rule names an undeclared section", f"{field}.section", section=section
        )
    documents = _names(entry.get("documents"), f"{field}.documents")
    if not set(documents) <= set(RULE_DOCUMENTS):
        raise _refuse(
            "rule names a document that carries no operating rules",
            f"{field}.documents",
            documents=documents,
            allowed=list(RULE_DOCUMENTS),
        )
    if ("statement" in entry) == ("topic" in entry):
        raise _refuse("rule declares exactly one of statement and topic", field)
    kind = "statement" if "statement" in entry else "topic"
    rule: dict[str, Any] = {
        "id": identifier,
        "section": section,
        "documents": documents,
        kind: _line(entry[kind], f"{field}.{kind}"),
        "supersedes": _names(entry["supersedes"], f"{field}.supersedes")
        if "supersedes" in entry
        else [],
    }
    if "authority" in entry:
        rule["authority"] = _authority(
            entry["authority"], f"{field}.authority", repo_root
        )
    elif kind == "topic":
        raise _refuse(
            "a topic rule names the authority that owns it", f"{field}.authority"
        )
    return rule


def _rules(
    value: Any, sections: Sequence[tuple[str, str]], repo_root: Path
) -> list[dict[str, Any]]:
    if not isinstance(value, list) or not value:
        raise _refuse("operating rules declare no rules", "rules")
    known = {identifier for identifier, _ in sections}
    rules = [_rule(raw, i, known, repo_root) for i, raw in enumerate(value)]
    in_force: set[str] = set()
    texts: dict[str, str] = {}
    for rule in rules:
        text = str(rule.get("statement") or rule.get("topic"))
        if rule["id"] in in_force or text.casefold() in texts:
            raise AmbiguousSemantics(
                "operating rule is declared twice",
                diagnostics={
                    "field": f"rules[{rule['id']}]",
                    "duplicate_of": texts.get(text.casefold(), rule["id"]),
                },
            )
        in_force.add(rule["id"])
        texts[text.casefold()] = rule["id"]
    for rule in rules:
        live = sorted(in_force & set(rule["supersedes"]))
        if live:
            raise AmbiguousSemantics(
                "a superseded operating rule is still in force",
                diagnostics={"field": f"rules[{rule['id']}].supersedes", "live": live},
            )
    unused = sorted(known - {rule["section"] for rule in rules})
    if unused:
        raise _refuse(
            "operating rules section holds no rule", "sections", sections=unused
        )
    return rules


def load_operating_rules(
    path: Path, source: str, repo_root: Path
) -> dict[str, dict[str, Any]]:
    """``{document: {source, digest, sections}}`` for every document at least one rule names.

    ``digest`` covers that document's own rules only, so changing a rule changes exactly the
    documents the rule names.
    """
    try:
        declared = yaml.load(  # nosec B506 - a SafeLoader subclass
            path.read_text(encoding="utf-8"), Loader=_StrictLoader
        )
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise _refuse(
            "operating rules file is not valid UTF-8 YAML", source, error=str(exc)
        ) from exc
    top = _keys(declared, _TOP_KEYS, source)
    if top.get("schema") != OPERATING_RULES_SCHEMA:
        raise _refuse(
            f"operating rules file does not declare {OPERATING_RULES_SCHEMA}",
            "schema",
            path=source,
        )
    sections = _sections(top.get("sections"))
    rules = _rules(top.get("rules"), sections, repo_root)
    compiled: dict[str, dict[str, Any]] = {}
    for document in RULE_DOCUMENTS:
        body = [
            {
                "title": title,
                "rules": [
                    {
                        k: rule[k]
                        for k in ("id", "statement", "topic", "authority")
                        if k in rule
                    }
                    for rule in rules
                    if rule["section"] == identifier and document in rule["documents"]
                ],
            }
            for identifier, title in sections
        ]
        body = [section for section in body if section["rules"]]
        if body:
            compiled[document] = {
                "source": source,
                "digest": digest(body),
                "sections": body,
            }
    return compiled


def render_operating_rules(rules: Mapping[str, Any]) -> list[str]:
    """The markdown lines of one document's rules; ends with a blank line."""
    lines = [
        f"<!-- operating rules: source={rules['source']} digest={rules['digest']} -->",
        "",
    ]
    for section in rules["sections"]:
        lines += [f"## {section['title']}", ""]
        for rule in section["rules"]:
            authority = rule.get("authority")
            if "topic" in rule:
                lines.append(f"- {rule['topic']}: `{authority}`")
            else:
                suffix = f" (`{authority}`)" if authority else ""
                lines.append(f"- {rule['statement']}{suffix}")
        lines.append("")
    return lines
