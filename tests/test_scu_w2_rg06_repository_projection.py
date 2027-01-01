"""W2-RG06: ``/projection_compilation`` consumption and no node binding for a non-node product.

Spec: docs/campaigns/scu-2026-12/W2-RG06.spec.md. The witness is the Cog W2 RepositorySpec
(docs/evidence/cog-rebirth-01/W2/run1/product), on a temporary copy whose
``product_binding.product_ref`` is rebound to the bound topology's ``product.id`` (W2-U01 refuses
the committed value). Node output and the self-host stay byte-identical: their goldens are
``tests/test_node_repo_contracts.py`` and ``tests/test_selfhost.py``, unedited.
"""

from __future__ import annotations

import copy
import shutil
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import InvalidRequest, InvalidSpec
from l9_semantic_compiler.passes.node_birth import NODE_BIRTH_BINDING
from l9_semantic_compiler.passes.node_docs import cited_binding
from l9_semantic_compiler.passes.repository_projection import (
    AUTHORED_SHELL_ABSENT,
    CALCULUS_NOT_ADMITTED,
    CALCULUS_UNSUPPORTED,
    MODE_NOT_ADMITTED,
    REGION_MEANING_NOT_ADMITTED,
    TARGET_BINDING_NOT_DECLARED,
    TARGET_NOT_COMPILED,
    UNOWNED_POLICY_NOT_ADMITTED,
    apply_authored_shell,
    projection_plan,
    repository_projection_gate,
)
from l9_semantic_compiler.passes.repository_projection import (
    REPOSITORY_PROJECTION_PENDING_ADMISSION_GATE as GATE,
)

ROOT = Path(__file__).resolve().parents[1]
W2 = ROOT / "docs" / "evidence" / "cog-rebirth-01" / "W2" / "run1" / "product"
COMMITTED_REF = "  product_ref: l9.product/l9-cognitive-runtime\n"
BOUND_REF = "  product_ref: l9.cognitive-runtime\n"
W2_RS = yaml.safe_load((W2 / "repository-spec.yaml").read_text(encoding="utf-8"))
REASON = "no admitted .github target binding applies to product kind 'dependency'"


def _w2_root(tmp_path: Path) -> Path:
    root = tmp_path / "w2"
    shutil.copytree(W2, root)
    spec = root / "repository-spec.yaml"
    text = spec.read_text(encoding="utf-8")
    assert text.count(COMMITTED_REF) == 1
    spec.write_text(text.replace(COMMITTED_REF, BOUND_REF), encoding="utf-8")
    return root


def _repo_contracts(root: Path, out: Path, capsys, *extra: str, code: int = 0) -> dict:
    exit_code = main(
        [
            "repo-contracts",
            "--topology",
            str(root / "product-topology.yaml"),
            "--repository-spec",
            str(root / "repository-spec.yaml"),
            "--workflow-spec",
            str(root / "workflow-spec.yaml"),
            "--authority-lock",
            str(root / "semantics.lock.yaml"),
            "--output-dir",
            str(out),
            *extra,
        ]
    )
    report = yaml.safe_load(capsys.readouterr().out)
    assert exit_code == code, report
    return report


def _tree(out: Path) -> dict[str, bytes]:
    return {
        p.relative_to(out).as_posix(): p.read_bytes()
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }


# ─────────────────────────────────────────────── A. no node binding for a non-node product


def test_the_node_binding_is_cited_only_for_a_node_product():
    assert cited_binding("node") == NODE_BIRTH_BINDING
    for kind in ("dependency", "library", None, {"unresolved": "x"}):
        assert cited_binding(kind) == "unresolved"


def test_a_dependency_cites_no_node_binding_and_names_why(tmp_path, capsys):
    out = tmp_path / "out"
    _repo_contracts(_w2_root(tmp_path), out, capsys)
    tree = _tree(out)
    assert set(tree) == {
        ".l9/architecture.yaml",
        ".l9/ownership.yaml",
        ".l9/repo-contracts.json",
        "AGENTS.md",
        "ARCHITECTURE.md",
        "README.md",
        "llm.txt",
    }
    for path, content in tree.items():
        assert NODE_BIRTH_BINDING.encode() not in content, path
    for path in ("AGENTS.md", "ARCHITECTURE.md", "README.md", "llm.txt"):
        assert " binding=unresolved " in tree[path].decode().splitlines()[0]
    for path in ("AGENTS.md", "ARCHITECTURE.md", "README.md"):
        assert f"binding unresolved: {REASON}" in tree[path].decode()
    for path in (".l9/architecture.yaml", ".l9/ownership.yaml"):
        provenance = yaml.safe_load(tree[path])["provenance"]
        assert provenance["binding"] == "unresolved"
        assert provenance["binding_unresolved_reason"] == REASON
    contracts = yaml.safe_load(tree[".l9/repo-contracts.json"])
    assert contracts["binding"] == "unresolved"
    assert contracts["binding_unresolved_reason"] == REASON


def test_two_runs_are_byte_identical(tmp_path, capsys):
    root = _w2_root(tmp_path)
    _repo_contracts(root, tmp_path / "a", capsys)
    _repo_contracts(root, tmp_path / "b", capsys)
    assert _tree(tmp_path / "a") == _tree(tmp_path / "b")


# ─────────────────────────────────────────────── B. projection plan


def test_without_the_gate_every_output_and_binding_is_unresolved():
    plan = projection_plan(W2_RS, gate=None, compiled_targets=["AGENTS.md"])
    assert plan["authority_status"] == "not_admitted"
    assert plan["calculus_ref"] == "l9.repository-projection/v1"
    assert [o["id"] for o in plan["outputs"]] == [
        "human.readme",
        "agent.general",
        "agent.claude",
        "architecture.machine",
        "ownership.machine",
    ]
    assert {o["disposition"] for o in plan["outputs"]} == {"unresolved"}
    assert {tuple(o["reasons"]) for o in plan["outputs"]} == {(CALCULUS_NOT_ADMITTED,)}
    assert [b["id"] for b in plan["target_bindings"]] == [
        "markdown/v1",
        "yaml/v1",
        "agent-instructions/v1",
    ]
    assert {b["disposition"] for b in plan["target_bindings"]} == {"unresolved"}
    assert "gate" not in plan


def test_under_the_gate_the_plan_is_candidate_and_claims_nothing_admitted():
    compiled = ["AGENTS.md", ".l9/architecture.yaml", ".l9/ownership.yaml", "README.md"]
    plan = projection_plan(W2_RS, gate=GATE, compiled_targets=compiled)
    assert plan["authority_status"] == "candidate_pending_admission"
    assert plan["gate"] == GATE
    outputs = {o["id"]: o for o in plan["outputs"]}
    readme = outputs["human.readme"]
    assert readme["disposition"] == "unresolved"
    assert readme["reasons"] == [REGION_MEANING_NOT_ADMITTED]
    assert [(r["name"], r["disposition"], r["reasons"]) for r in readme["regions"]] == [
        (name, "unresolved", [REGION_MEANING_NOT_ADMITTED])
        for name in (
            "identity",
            "mission",
            "architecture_summary",
            "capabilities",
            "status",
        )
    ]
    for oid in ("agent.general", "architecture.machine", "ownership.machine"):
        assert (outputs[oid]["disposition"], outputs[oid]["reasons"]) == (
            "candidate",
            [],
        )
    assert outputs["agent.claude"]["disposition"] == "unresolved"
    assert outputs["agent.claude"]["reasons"] == [TARGET_NOT_COMPILED]
    assert {b["disposition"] for b in plan["target_bindings"]} == {"candidate_local"}
    assert "admitted" not in {o["disposition"] for o in plan["outputs"]}


def test_a_compiled_readme_never_satisfies_an_authored_shell_output():
    plan = projection_plan(W2_RS, gate=GATE, compiled_targets=["README.md"])
    assert plan["outputs"][0]["disposition"] == "unresolved"


def _with_block(**changes):
    rs = copy.deepcopy(W2_RS)
    rs["projection_compilation"].update(changes)
    return rs


def test_an_unsupported_calculus_leaves_everything_unresolved():
    plan = projection_plan(_with_block(calculus_ref="x.calculus/v9"), gate=GATE)
    assert {tuple(o["reasons"]) for o in plan["outputs"]} == {(CALCULUS_UNSUPPORTED,)}
    assert {tuple(b["reasons"]) for b in plan["target_bindings"]} == {
        (CALCULUS_UNSUPPORTED,)
    }


def test_an_unknown_mode_and_an_undeclared_binding_are_unresolved():
    rs = copy.deepcopy(W2_RS)
    rs["projection_compilation"]["outputs"][1]["mode"] = "templated"
    rs["projection_compilation"]["target_bindings"] = ["markdown/v1", "html/v1"]
    plan = projection_plan(rs, gate=GATE, compiled_targets=["AGENTS.md"])
    assert plan["outputs"][1]["reasons"] == [MODE_NOT_ADMITTED]
    assert plan["target_bindings"] == [
        {"id": "markdown/v1", "disposition": "candidate_local", "reasons": []},
        {
            "id": "html/v1",
            "disposition": "unresolved",
            "reasons": [TARGET_BINDING_NOT_DECLARED],
        },
    ]


def test_an_unowned_content_policy_other_than_true_is_named():
    rs = copy.deepcopy(W2_RS)
    rs["projection_compilation"]["outputs"][0]["preserve_unowned_content"] = False
    plan = projection_plan(rs, gate=GATE)
    assert plan["outputs"][0]["reasons"] == [
        REGION_MEANING_NOT_ADMITTED,
        UNOWNED_POLICY_NOT_ADMITTED,
    ]


@pytest.mark.parametrize("value", ["", "l9.semantic-compiler.gate/other@1", 1])
def test_an_unknown_gate_is_refused_before_input_is_read(value):
    with pytest.raises(InvalidRequest):
        repository_projection_gate(value)
    with pytest.raises(InvalidRequest):
        projection_plan({}, gate=value)


@pytest.mark.parametrize(
    ("mutate", "field"),
    [
        (lambda rs: rs.pop("projection_compilation"), "projection_compilation"),
        (lambda rs: rs["projection_compilation"].update(outputs={}), ".outputs"),
        (lambda rs: rs["projection_compilation"]["outputs"].append("x"), ".outputs[5]"),
        (lambda rs: rs["projection_compilation"]["outputs"][0].pop("mode"), ".mode"),
        (
            lambda rs: rs["projection_compilation"]["outputs"].append(
                dict(rs["projection_compilation"]["outputs"][1], target="X.md")
            ),
            ".id",
        ),
        (
            lambda rs: rs["projection_compilation"]["outputs"].append(
                dict(rs["projection_compilation"]["outputs"][1], id="dup.target")
            ),
            ".target",
        ),
        (
            lambda rs: rs["projection_compilation"].update(target_bindings="x"),
            ".target_bindings",
        ),
        (
            lambda rs: rs["projection_compilation"]["outputs"][0].update(
                compiler_owned_regions=["identity", "identity"]
            ),
            ".compiler_owned_regions",
        ),
    ],
)
def test_a_malformed_block_is_refused(mutate, field):
    rs = copy.deepcopy(W2_RS)
    mutate(rs)
    with pytest.raises(InvalidSpec) as caught:
        projection_plan(rs, gate=GATE)
    assert caught.value.diagnostics["field"].endswith(field)


def test_the_plan_is_deterministic():
    assert projection_plan(
        W2_RS, gate=GATE, compiled_targets=["AGENTS.md"]
    ) == projection_plan(
        copy.deepcopy(W2_RS), gate=GATE, compiled_targets=["AGENTS.md"]
    )


# ─────────────────────────────────────────────── B. authored shell


SHELL = (
    b"# Authored title\r\n\nHand-written intro \xe2\x80\x94 kept.\n\n"
    b"<!-- L9:BEGIN identity -->\nold\n<!-- L9:END identity -->\n\nTrailing authored text"
)


def test_only_compiler_owned_regions_change_and_the_shell_is_kept_byte_for_byte():
    result = apply_authored_shell(SHELL, {"identity": "- Product: p"})
    before, after = SHELL.split(b"<!-- L9:BEGIN identity -->")
    assert result.startswith(before + b"<!-- L9:BEGIN identity -->\n- Product: p\n")
    assert result.endswith(b"<!-- L9:END identity -->\n\nTrailing authored text")
    assert apply_authored_shell(result, {"identity": "- Product: p"}) == result


def test_a_region_absent_from_the_shell_is_appended_after_it():
    result = apply_authored_shell(b"# Authored\n", {"status": "ok"})
    assert (
        result
        == b"# Authored\n\n<!-- L9:BEGIN status -->\nok\n<!-- L9:END status -->\n"
    )


@pytest.mark.parametrize(
    "shell",
    [
        b"<!-- L9:BEGIN identity -->\nx\n",
        b"<!-- L9:BEGIN identity -->\n<!-- L9:END identity -->\n"
        b"<!-- L9:BEGIN identity -->\n<!-- L9:END identity -->\n",
        b"<!-- L9:END identity -->\n<!-- L9:BEGIN identity -->\n",
    ],
)
def test_malformed_or_duplicate_markers_are_refused(shell):
    with pytest.raises(ValueError):
        apply_authored_shell(shell, {"identity": "x"})


def test_an_absent_shell_is_refused_never_invented():
    with pytest.raises(InvalidRequest) as caught:
        apply_authored_shell(None, {"identity": "x"})
    assert caught.value.diagnostics["reason"] == AUTHORED_SHELL_ABSENT


# ─────────────────────────────────────────────── wiring: repo-contracts


def test_repo_contracts_reports_the_plan_unresolved_without_the_gate(tmp_path, capsys):
    report = _repo_contracts(_w2_root(tmp_path), tmp_path / "out", capsys)
    projection = report["projection"]
    assert projection["authority_status"] == "not_admitted"
    assert {o["disposition"] for o in projection["outputs"]} == {"unresolved"}
    assert {tuple(o["reasons"]) for o in projection["outputs"]} == {
        (CALCULUS_NOT_ADMITTED,)
    }


def test_repo_contracts_plans_candidates_under_the_gate_and_writes_the_same_bytes(
    tmp_path, capsys
):
    root = _w2_root(tmp_path)
    _repo_contracts(root, tmp_path / "plain", capsys)
    report = _repo_contracts(
        root, tmp_path / "gated", capsys, "--pending-admission-gate", GATE
    )
    projection = report["projection"]
    assert projection["authority_status"] == "candidate_pending_admission"
    assert {o["id"]: o["disposition"] for o in projection["outputs"]} == {
        "human.readme": "unresolved",
        "agent.general": "candidate",
        "agent.claude": "unresolved",
        "architecture.machine": "candidate",
        "ownership.machine": "candidate",
    }
    # The gate plans; it never writes anything extra or different.
    assert _tree(tmp_path / "plain") == _tree(tmp_path / "gated")


def test_an_unknown_gate_is_refused_before_anything_is_written(tmp_path, capsys):
    out = tmp_path / "out"
    report = _repo_contracts(
        _w2_root(tmp_path),
        out,
        capsys,
        "--pending-admission-gate",
        "l9.semantic-compiler.gate/other@1",
        code=2,
    )
    assert report["status"] == "refused"
    assert not out.exists()


def test_the_plan_target_irs_cite_no_node_binding_for_a_dependency(tmp_path):
    from l9_semantic_compiler.product.compiler import (
        compile_product,
        compile_repo_contracts,
    )

    root = _w2_root(tmp_path)
    paths = {
        "topology_path": root / "product-topology.yaml",
        "repository_path": root / "repository-spec.yaml",
        "workflow_path": root / "workflow-spec.yaml",
        "authority_lock_path": root / "semantics.lock.yaml",
    }
    product = compile_product(**paths)
    build = compile_repo_contracts(product, **paths)
    refs = [a.artifact_ref for a in build.plan.artifacts]
    assert refs and all(r.startswith("unresolved#") for r in refs)
    assert not any(NODE_BIRTH_BINDING in r for r in refs)


# ─────────────────────────────────────────────── audit of #278: RC-7 at the command


def _declares(root: Path, block: dict) -> None:
    spec = root / "repository-spec.yaml"
    document = yaml.safe_load(spec.read_text(encoding="utf-8"))
    document["projection_compilation"] = block
    spec.write_text(yaml.safe_dump(document, sort_keys=False), encoding="utf-8")


def _asked(root: Path, out: Path, capsys, *extra: str) -> tuple[int, str]:
    argv = ["repo-contracts", "--output-dir", str(out), *extra]
    for option, name in (
        ("--topology", "product-topology.yaml"),
        ("--repository-spec", "repository-spec.yaml"),
        ("--workflow-spec", "workflow-spec.yaml"),
        ("--authority-lock", "semantics.lock.yaml"),
    ):
        argv += [option, str(root / name)]
    code = main(argv)
    return code, capsys.readouterr().out


@pytest.mark.parametrize("extra", [(), ("--check",)], ids=["write", "check"])
def test_the_command_refuses_a_declared_projection_without_an_output(
    tmp_path, capsys, extra
):
    """QUALIFICATION.md of the pack, RC-7: "Refused, with the field named".

    Whether the documents are still written is open here. That the command says so is not: exit 0 beside
    ``emitted`` or ``current`` is what main answers for a sound declaration.
    """
    root, out = _w2_root(tmp_path), tmp_path / "out"
    _declares(root, {"status": "declared"})
    if extra:
        _asked(root, out, capsys)
    code, said = _asked(root, out, capsys, *extra)
    assert "projection_compilation.outputs" in said, said
    assert code != 0, said


def test_the_command_accepts_a_declared_projection_with_an_output(tmp_path, capsys):
    root = _w2_root(tmp_path)
    output = {"id": "readme", "target": "README.md", "mode": "fully_compiled"}
    _declares(root, {"status": "declared", "outputs": [output], "target_bindings": []})
    assert _asked(root, tmp_path / "out", capsys)[0] == 0
    assert _asked(root, tmp_path / "out", capsys, "--check")[0] == 0


@pytest.mark.parametrize("extra", [(), ("--check",)], ids=["write", "check"])
def test_an_outputs_key_with_no_value_is_no_output_either(tmp_path, capsys, extra):
    """``outputs:`` with nothing after it names no output: decision 5 of the lane covers it (F278-2)."""
    root, out = _w2_root(tmp_path), tmp_path / "out"
    _declares(root, {"status": "declared", "outputs": None})
    if extra:
        _asked(root, out, capsys)
    code, said = _asked(root, out, capsys, *extra)
    assert "projection_compilation.outputs" in said, said
    assert code != 0, said
