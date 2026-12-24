"""Typed operating rules compiled into AGENTS.md and CLAUDE.md (ADR-0011).

A neutral rules file over the State specimen (a node) and over the same specimen declared as a
``dependency``, the kind that carries CLAUDE.md. Every test works on a temporary copy.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml
from test_node_docs import _bytes, _mutate, _repo_contracts, _sha, _state

from l9_semantic_compiler.engine.errors import AmbiguousSemantics, UnresolvedReference
from l9_semantic_compiler.passes.node_docs import declared_operating_rules
from l9_semantic_compiler.passes.operating_rules import OPERATING_RULES_ROLE
from l9_semantic_compiler.repo_contracts import (
    REPO_CONTRACTS_FILE,
    check_compiled_documents,
)

_RULES = {
    "schema": "l9.operating-rules/v1",
    "sections": [
        {"id": "publishing", "title": "Publishing"},
        {"id": "reading", "title": "Where to read more"},
    ],
    "rules": [
        {
            "id": "publish-one-way",
            "section": "publishing",
            "documents": ["AGENTS.md"],
            "statement": "Publish through the one governed command.",
            "supersedes": ["publish-by-hand"],
        },
        {
            "id": "spec-owner",
            "section": "reading",
            "documents": ["AGENTS.md"],
            "topic": "Repository ownership",
            "authority": "repository-spec.yaml#ownership",
        },
    ],
}


def _declare(root: Path, rules: object, rel: str = "docs/rules.yaml") -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        rules if isinstance(rules, str) else yaml.safe_dump(rules, sort_keys=False)
    )

    def add(repository):
        repository["repository_structure"]["documentation_roots"] = ["docs/"]
        repository["source_surfaces"]["authoritative"]["repository"].append(
            {"path": rel, "semantic_role": OPERATING_RULES_ROLE}
        )

    _mutate(root, add)


def _load(root: Path):
    return declared_operating_rules(
        yaml.safe_load((root / "repository-spec.yaml").read_text()), root
    )


def _rules(**changes) -> dict:
    """The neutral rules with fields of the first rule replaced."""
    rules = copy.deepcopy(_RULES)
    rules["rules"][0].update(changes)
    return rules


def test_rules_are_compiled_into_the_document_they_name_only(tmp_path, capsys):
    root, plain, out = _state(tmp_path), tmp_path / "plain", tmp_path / "out"
    assert _repo_contracts(root, plain) == 0
    _declare(root, _RULES)
    assert _repo_contracts(root, out) == 0
    capsys.readouterr()
    agents = (out / "AGENTS.md").read_text()
    assert "## Publishing\n\n- Publish through the one governed command.\n" in agents
    assert "- Repository ownership: `repository-spec.yaml#ownership`\n" in agents
    assert "source=docs/rules.yaml digest=sha256:" in agents
    assert "each opens with an `l9:compiled-document` line" in agents
    assert "`README.md`, `AGENTS.md`, `llm.txt`" in (plain / "AGENTS.md").read_text()
    for name in ("README.md", "ARCHITECTURE.md", "llm.txt"):
        assert (out / name).read_bytes() == (plain / name).read_bytes()
    assert not (out / "CLAUDE.md").exists()
    assert check_compiled_documents(out) == []


def test_rule_compilation_is_deterministic_and_a_hand_edit_is_drift(tmp_path, capsys):
    root, one, two = _state(tmp_path), tmp_path / "one", tmp_path / "two"
    _declare(root, _RULES)
    assert _repo_contracts(root, one) == 0
    assert _repo_contracts(root, two) == 0
    assert _bytes(one) == _bytes(two)
    assert _repo_contracts(root, one, "--check") == 0
    agents = one / "AGENTS.md"
    agents.write_text(agents.read_text().replace("governed command", "other command"))
    assert _repo_contracts(root, one, "--check") == 1
    capsys.readouterr()
    assert check_compiled_documents(one) == [
        {"path": "AGENTS.md", "status": "modified"}
    ]


def test_a_node_repository_may_not_name_claude_md(tmp_path, capsys):
    root = _state(tmp_path)
    _declare(root, _rules(documents=["AGENTS.md", "CLAUDE.md"]))
    assert _repo_contracts(root, tmp_path / "out") == 2
    assert "undecided" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"severity": "high"}, UnresolvedReference),  # unknown field
        ({"section": "nowhere"}, UnresolvedReference),
        ({"documents": ["README.md"]}, UnresolvedReference),
        ({"documents": []}, UnresolvedReference),
        ({"topic": "Both"}, UnresolvedReference),  # statement and topic
        ({"statement": "x <!-- l9:repo-contracts:begin -->"}, UnresolvedReference),
        ({"authority": "docs/absent.md"}, UnresolvedReference),
        ({"authority": "../outside.md"}, UnresolvedReference),
        ({"authority": "repository-spec.yaml#not in it"}, UnresolvedReference),
        ({"supersedes": ["spec-owner"]}, AmbiguousSemantics),  # still in force
        ({"id": "spec-owner"}, AmbiguousSemantics),  # duplicate id
        ({"statement": "repository  Ownership"}, AmbiguousSemantics),  # duplicate text
        ({"id": "Not Kebab"}, UnresolvedReference),
    ],
)
def test_malformed_rules_are_refused(tmp_path, changes, error):
    root = _state(tmp_path)
    _declare(root, _rules(**changes))
    with pytest.raises(error):
        _load(root)


# SCE-CODEQL-118 (CodeQL py/bad-tag-filter): the guard refuses every HTML comment delimiter the
# WHATWG tokenizer honours, including the "--!>" close that the old `<!--|-->` regex missed.
@pytest.mark.parametrize("field", ["statement", "topic"])
@pytest.mark.parametrize(
    "text",
    [
        "closes early --!> here",  # comment end bang state
        "x --!>",
        "line one\n--!>\nline two",  # the delimiter on its own line
        "abrupt <!--> empty comment",
        "abrupt <!---> empty comment",
        "opens <!--\nacross a newline",
        "<!-- l9:product-prose:end --!>",
        "plain close -->",
    ],
)
def test_every_html_comment_delimiter_is_refused(tmp_path, field, text):
    root = _state(tmp_path)
    if field == "topic":
        rules = _rules(topic=text, authority="repository-spec.yaml")
        del rules["rules"][0]["statement"]
    else:
        rules = _rules(statement=text)
    _declare(root, rules)
    with pytest.raises(UnresolvedReference, match="comment marker"):
        _load(root)


@pytest.mark.parametrize(
    "fragment",
    ["--!>", "-->", "<!--", "<!-- l9:product-prose:end -->"],
)
def test_an_authority_carrying_a_comment_delimiter_is_refused(tmp_path, fragment):
    # Audit F-239-1: the authority is rendered into the compiled document as well. The rules file
    # always contains its own authority string, so the "fragment occurs in its file" check alone
    # let a delimiter through.
    root = _state(tmp_path)
    _declare(root, _rules(authority=f"docs/rules.yaml#{fragment}"))
    with pytest.raises(UnresolvedReference, match="comment marker") as refused:
        _load(root)
    assert refused.value.diagnostics["field"].endswith("authority")


@pytest.mark.parametrize(
    "text",
    [
        "Mixed case <SCRIPT>tags</Script> stay text",
        "A tag with attributes <a href='x' onclick=\"y\"> stays text",
        "An unclosed <b tag stays text",
        "A newline inside <script\ntype=module> collapses to a space",
        "An end tag variant </script > or </SCRIPT\t> stays text",
        "Near misses: <!- -- > -- ! > <! -- stay text",
    ],
)
def test_markup_that_opens_no_comment_is_copied_unchanged(tmp_path, text):
    # The guard's scope is comment delimiters only (it was never a tag sanitizer); the fix must not
    # widen it, so other markup is still copied with whitespace collapsed, exactly as before.
    root = _state(tmp_path)
    _declare(root, _rules(statement=text))
    compiled = _load(root)
    statements = [
        rule.get("statement")
        for section in compiled["AGENTS.md"]["sections"]
        for rule in section["rules"]
    ]
    assert " ".join(text.split()) in statements


@pytest.mark.parametrize(
    "text",
    [
        "[unclosed",
        "- a list\n",
        "schema: l9.operating-rules/v2\nsections: []\nrules: []\n",
        yaml.safe_dump(_RULES) + "schema: l9.operating-rules/v1\n",  # duplicate key
        yaml.safe_dump({**_RULES, "extra": 1}),
        yaml.safe_dump({**_RULES, "rules": []}),
        yaml.safe_dump(
            {
                **_RULES,
                "sections": [*_RULES["sections"], {"id": "empty", "title": "Empty"}],
            }
        ),
    ],
)
def test_malformed_rules_files_are_refused(tmp_path, text):
    root = _state(tmp_path)
    _declare(root, text)
    with pytest.raises(UnresolvedReference):
        _load(root)


def test_a_topic_without_an_authority_is_refused(tmp_path):
    root = _state(tmp_path)
    rules = copy.deepcopy(_RULES)
    del rules["rules"][1]["authority"]
    _declare(root, rules)
    with pytest.raises(UnresolvedReference):
        _load(root)


def test_two_rules_files_are_ambiguous_and_none_is_empty(tmp_path):
    root = _state(tmp_path)
    assert _load(root) == {}
    _declare(root, _RULES, "docs/a.yaml")
    _declare(root, _RULES, "docs/b.yaml")
    with pytest.raises(AmbiguousSemantics):
        _load(root)


def test_a_rule_edit_changes_the_digest_of_its_own_documents_only(tmp_path):
    root = _state(tmp_path)
    rules = _rules(documents=["CLAUDE.md"])
    _declare(root, rules)
    before = _load(root)
    rules["rules"][0]["statement"] = "Publish through the new governed command."
    (root / "docs/rules.yaml").write_text(yaml.safe_dump(rules))
    after = _load(root)
    assert before["AGENTS.md"] == after["AGENTS.md"]
    assert before["CLAUDE.md"]["digest"] != after["CLAUDE.md"]["digest"]


def test_a_dependency_claude_md_carries_rules_the_binding_facts_and_a_digest(
    tmp_path, capsys
):
    from test_nonnode_architecture_spec import _dependency_root
    from test_nonnode_architecture_spec import _repo_contracts as _dependency_contracts

    root, plain, out = (
        _dependency_root(tmp_path),
        tmp_path / "plain",
        tmp_path / "out",
    )
    _dependency_contracts(root, plain, capsys)
    index = json.loads((plain / REPO_CONTRACTS_FILE).read_text())
    assert "CLAUDE.md" not in [e["path"] for e in index["compiled_documents"]]
    spec = yaml.safe_load((root / "repository-spec.yaml").read_text())
    assert not spec["source_surfaces"]["authoritative"].get("operating_rules")
    spec["source_surfaces"]["authoritative"]["operating_rules"] = [
        {"path": "docs/rules.yaml", "semantic_role": OPERATING_RULES_ROLE}
    ]
    spec["repository_structure"]["documentation_roots"] = ["docs/"]
    (root / "repository-spec.yaml").write_text(yaml.safe_dump(spec, sort_keys=False))
    (root / "docs").mkdir()
    (root / "docs/rules.yaml").write_text(
        yaml.safe_dump(_rules(documents=["CLAUDE.md"]), sort_keys=False)
    )
    _dependency_contracts(root, out, capsys)
    text = (out / "CLAUDE.md").read_text()
    assert "- Publish through the one governed command.\n" in text
    assert "- Product: `l9.semantic-compiler`\n" in text
    # The binding's prohibitions bind the projection, not the agent that reads it.
    assert "The projection itself never grants or decides:" in text
    # Every prohibition the plain projection states is still stated.
    projected = (plain / "CLAUDE.md").read_text().split("# forbidden\n")[1]
    forbidden = projected.split("# _l9_projection_metadata")[0].split("\n")
    assert len([line for line in forbidden if line]) == 5
    assert all(line in text for line in forbidden if line)
    assert "Publish through" not in (out / "AGENTS.md").read_text()
    index = json.loads((out / REPO_CONTRACTS_FILE).read_text())
    assert {
        "path": "CLAUDE.md",
        "sha256": _sha((out / "CLAUDE.md").read_bytes()),
    } in index["compiled_documents"]
    ownership = yaml.safe_load((out / ".l9/ownership.yaml").read_text())
    assert ownership["compiler_derived"].count("CLAUDE.md") == 1
    (out / "CLAUDE.md").write_text(text + "edited\n")
    assert check_compiled_documents(out) == [
        {"path": "CLAUDE.md", "status": "modified"}
    ]


@pytest.mark.parametrize(
    ("facade", "heading"),
    [
        ("make-v2", "## Execution phases (make-v2)"),
        ({"unresolved": "undeclared"}, "## Execution phases"),
    ],
)
def test_the_phases_heading_names_the_declared_facade(facade, heading):
    from l9_semantic_compiler.passes.node_docs import _phases_heading

    assert _phases_heading(facade, {}) == heading
    assert _phases_heading(facade, None) == "## Execution phases (make-v1)"
