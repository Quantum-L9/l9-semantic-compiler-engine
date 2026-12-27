"""``package-build`` of a static site: one contract, exact inputs, declared routes (ADR-0024).

End to end through the CLI on a synthetic website product. The binding is a candidate, so it is
served by a throwaway object store: the admitted catalog's bytes plus the one candidate entry in
``fixtures/synthetic_static_site/binding-candidate.yaml``.
"""

from __future__ import annotations

import hashlib
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from synthetic_dependency_product import commit
from test_product import (
    _ADMITTED_GITHUB,
    _CANONICAL_AUTHORITY_REVISION,
    _canonical_authority_store,
)

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import (
    InvalidRequest,
    RevisionMismatch,
    UnsatisfiedPrecondition,
)
from l9_semantic_compiler.passes.implementation import (
    IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE,
)
from l9_semantic_compiler.passes.static_site import applies, served_path
from l9_semantic_compiler.product.compiler import verify_package_build

FIXTURE = Path(__file__).parent / "fixtures/synthetic_static_site"
BINDING = "l9.binding/astro-static-website@2"
SITE_CONTRACT = "example.site/harbor.contract/site-realization@1"
ERROR = "l9.semantic-compiler.error/"
Edit = Callable[[dict[str, Any]], None]


def sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _edited(path: Path, edit: Edit | None) -> dict[str, Any]:
    document = yaml.safe_load(path.read_text())
    if edit is not None:
        edit(document)
    return document


def _site(
    root: Path,
    *,
    contract: Edit | None = None,
    topology: Edit | None = None,
    repository: Edit | None = None,
) -> Path:
    """The synthetic product at *root* with every pin current after the edits."""
    shutil.copytree(FIXTURE, root)
    (root / "binding-candidate.yaml").unlink()
    site = _edited(root / "site-realization.yaml", None)
    for row in site["semantic_inputs"]:
        row["digest"] = sha256((root / row["path"]).read_bytes())
    for row in site["outputs"]:
        pin = row.get("template") or row["asset"]
        pin["digest"] = sha256((root / pin["path"]).read_bytes())
    if contract is not None:
        contract(site)
    (root / "site-realization.yaml").write_text(yaml.safe_dump(site, sort_keys=False))
    t = _edited(root / "product-topology.yaml", topology)
    raw = yaml.safe_dump(t, sort_keys=False).encode()
    (root / "product-topology.yaml").write_bytes(raw)
    r = _edited(root / "repository-spec.yaml", None)
    r["product_binding"]["topology"]["digest"] = sha256(raw)
    r["provenance"]["product_topology_digest"] = sha256(raw)
    r["source_surfaces"]["authoritative"]["domain"][0]["digest"] = sha256(
        (root / "site-realization.yaml").read_bytes()
    )
    if repository is not None:
        repository(r)
    (root / "repository-spec.yaml").write_text(yaml.safe_dump(r, sort_keys=False))
    return root


@pytest.fixture(scope="module")
def stores(tmp_path_factory) -> tuple[Path, Path, str]:
    """(admitted object store, candidate object store, candidate revision)."""
    base = tmp_path_factory.mktemp("authority")
    candidate = base / "candidate"
    semantics = candidate / "semantics"
    semantics.mkdir(parents=True)
    for name in ("implementation_ir_v2.schema.yaml", "technology_capabilities.yaml"):
        shutil.copy(_ADMITTED_GITHUB / name, semantics / name)
    catalog = (_ADMITTED_GITHUB / "binding_catalog.yaml").read_text()
    marker = "- id: l9.binding/validation/local-sat-law-ir@1\n"
    assert catalog.count(marker) == 1
    entry = (FIXTURE / "binding-candidate.yaml").read_text()
    (semantics / "binding_catalog.yaml").write_text(
        catalog.replace(marker, entry + marker)
    )
    revision = commit(candidate)
    return _canonical_authority_store(base), candidate / ".git", revision


def _run(capsys, *argv: str) -> tuple[int, dict[str, Any]]:
    capsys.readouterr()
    code = main(list(argv))
    return code, yaml.safe_load(capsys.readouterr().out)


def _build(capsys, stores, root: Path, out: Path, *, lock: bool = True):
    admitted, candidate, revision = stores
    if lock:
        code, report = _run(
            capsys,
            "product-lock",
            *("--topology", str(root / "product-topology.yaml")),
            *("--repository-spec", str(root / "repository-spec.yaml")),
            *("--workflow-spec", str(root / "workflow-spec.yaml")),
            *("--authority-root", str(admitted)),
            *("--authority-revision", _CANONICAL_AUTHORITY_REVISION),
            *("--output", str(root / "semantics.lock.yaml")),
        )
        assert code == 0, report
    return _run(
        capsys,
        "package-build",
        *("--source-root", str(root), "--output-dir", str(out)),
        *("--authority-root", str(admitted)),
        *("--pending-admission-gate", IMPLEMENTATION_IR_V2_PENDING_ADMISSION_GATE),
        *("--candidate-authority-root", str(candidate)),
        *("--candidate-authority-revision", revision),
    )


def _tree(root: Path) -> dict[str, bytes]:
    return {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file()
    }


def test_the_whole_site_source_is_built_with_its_provenance(
    capsys, stores, tmp_path
) -> None:
    out = tmp_path / "out"
    code, report = _build(capsys, stores, _site(tmp_path / "site"), out)
    assert code == 0, report
    assert report["status"] == "built_unrealized"
    assert report["binding_admission"] == "pending_admission"
    assert report["target_binding"] == BINDING
    assert report["routes"] == ["/", "/robots.txt", "/times"]
    assert (report["residual"], report["unresolved_realizations"]) == ([], [])
    package = out / "package"
    assert (package / "src/pages/times/index.astro").read_text() == (
        '---\nconst title = "Times";\nconst text = "It leaves at \\"seven\\".";\n---\n'
        "<h1>{title}</h1>\n<p>{text}</p>\n"
    )
    assert (package / "public/mark.bin").read_bytes() == (
        FIXTURE / "assets/mark.bin"
    ).read_bytes()

    manifest = verify_package_build(package)
    emission = manifest["emission"]
    assert emission["site_realization_contract"]["ref"] == SITE_CONTRACT
    assert [i["semantic_owner"] for i in emission["semantic_inputs"]] == [
        "Example/Content",
        "Example/Sites",
    ]
    reads = {
        a["path"]: a["read_from"]["semantic_inputs"] for a in emission["artifacts"]
    }
    assert reads == {
        "public/mark.bin": [],
        "src/pages/index.astro": [
            "example.content/harbor",
            "example.site-facts/harbor",
        ],
        "src/pages/robots.txt.ts": ["example.site-facts/harbor"],
        "src/pages/times/index.astro": ["example.content/harbor"],
    }
    assert emission["realization"]["status"] == "not_claimed"
    assert len(emission["realization"]["rules"]) == 2


def test_two_roots_give_the_same_bytes(capsys, stores, tmp_path) -> None:
    trees = []
    for name in ("a", "a much longer name"):
        code, report = _build(
            capsys, stores, _site(tmp_path / name / "site"), tmp_path / name / "out"
        )
        assert code == 0, report
        trees.append(_tree(tmp_path / name / "out"))
    assert trees[0] == trees[1]


def test_a_changed_input_reaches_exactly_the_files_that_read_it(
    capsys, stores, tmp_path
) -> None:
    before, after = tmp_path / "before", tmp_path / "after"
    assert _build(capsys, stores, _site(tmp_path / "one"), before)[0] == 0
    root = tmp_path / "two"

    def newer(site: dict[str, Any]) -> None:
        path = root / "inputs/content.json"
        path.write_text(path.read_text().replace("seven", "eight"))
        site["semantic_inputs"][1].update(
            revision="example.content@8", digest=sha256(path.read_bytes())
        )

    assert _build(capsys, stores, _site(root, contract=newer), after)[0] == 0
    old, new = _tree(before / "package"), _tree(after / "package")
    assert {p for p in old if old[p] != new[p]} == {
        "evidence/artifact-manifest.yaml",
        "evidence/compilation-receipt.yaml",
        "src/pages/times/index.astro",
    }


@pytest.mark.parametrize(
    "path",
    [
        "inputs/content.json",
        "templates/page.astro.template",
        "assets/mark.bin",
        "site-realization.yaml",
    ],
)
def test_a_tampered_input_is_refused_and_leaves_no_evidence(
    capsys, stores, tmp_path, path
) -> None:
    root, out = _site(tmp_path / "site"), tmp_path / "out"
    assert _build(capsys, stores, root, out)[0] == 0
    with (root / path).open("ab") as changed:
        changed.write(b"\n")
    code, report = _build(capsys, stores, root, out, lock=False)
    assert code == 2
    assert report["status"] == "refused"
    # Earlier files may stay on disk; nothing attests them any more (ADR-0013).
    assert not list((out / "package/evidence").iterdir())


def _output(site: dict[str, Any], output_id: str) -> dict[str, Any]:
    return next(o for o in site["outputs"] if o["id"] == output_id)


CONTRACT_REFUSALS: dict[str, tuple[Edit, str]] = {
    "an input without an owner": (
        lambda s: s["semantic_inputs"][1].pop("semantic_owner"),
        "UNRESOLVED_REFERENCE",
    ),
    "an input without a revision": (
        lambda s: s["semantic_inputs"][1].update(revision=""),
        "UNRESOLVED_REFERENCE",
    ),
    "an input that states another revision": (
        lambda s: s["semantic_inputs"][0].update(
            revision="example.site-facts/harbor@2"
        ),
        "REVISION_MISMATCH",
    ),
    "an input named twice": (
        lambda s: s["semantic_inputs"].append(dict(s["semantic_inputs"][0])),
        "AMBIGUOUS_SEMANTICS",
    ),
    "an input outside the product": (
        lambda s: s["semantic_inputs"][1].update(path="../content.json"),
        "OUTPUT_PATH_FORBIDDEN",
    ),
    "a template outside the product": (
        lambda s: _output(s, "home")["template"].update(path="../page.astro.template"),
        "OUTPUT_PATH_FORBIDDEN",
    ),
    "an output outside the site": (
        lambda s: _output(s, "mark").update(path="../mark.bin"),
        "OUTPUT_PATH_FORBIDDEN",
    ),
    "an output over the evidence": (
        lambda s: _output(s, "mark").update(path="evidence/mark.bin"),
        "OUTPUT_PATH_FORBIDDEN",
    ),
    "an output that is a template and an asset": (
        lambda s: _output(s, "mark").update(template={"path": "x", "digest": "y"}),
        "INVALID_REQUEST",
    ),
    "an asset with values": (
        lambda s: _output(s, "mark").update(values={"a": {"$literal": 1}}),
        "INVALID_REQUEST",
    ),
    "a placeholder without a value": (
        lambda s: _output(s, "home")["values"].pop("title"),
        "",
    ),
    "a value without a placeholder": (
        lambda s: _output(s, "home")["values"].update(extra={"$literal": 1}),
        "",
    ),
    "a selection of nothing": (
        lambda s: _output(s, "home")["values"]["text"]["$select"].update(
            selector="$.pages.missing"
        ),
        "",
    ),
    "a selection from an input not named": (
        lambda s: _output(s, "home")["values"]["text"]["$select"].update(
            source="example.other"
        ),
        "",
    ),
    "a route without an output": (
        lambda s: s["routes"][1].update(output="missing"),
        "UNRESOLVED_REFERENCE",
    ),
    "a route named twice": (
        lambda s: s["routes"][1].update(path="/"),
        "AMBIGUOUS_SEMANTICS",
    ),
    "a route its file does not serve": (
        lambda s: s["routes"][1].update(path="/timetable"),
        "UNSATISFIED_PRECONDITION",
    ),
    "a served page no route declares": (
        lambda s: s["routes"].pop(1),
        "UNSATISFIED_PRECONDITION",
    ),
    "a dynamic route file": (
        lambda s: _output(s, "times").update(path="src/pages/[slug].astro"),
        "INVALID_REQUEST",
    ),
    "a page in another markdown suffix no route declares": (
        lambda s: _output(s, "mark").update(path="src/pages/hidden.markdown"),
        "UNSATISFIED_PRECONDITION",
    ),
    "a copied page no route declares": (
        lambda s: _output(s, "mark").update(path="public/secret/index.html"),
        "UNSATISFIED_PRECONDITION",
    ),
    "a copied page at a declared route": (
        lambda s: _output(s, "mark").update(path="public/times/index.html"),
        "UNSATISFIED_PRECONDITION",
    ),
    "a route whose file Astro skips": (
        lambda s: (
            _output(s, "times").update(path="src/pages/.times.astro"),
            s["routes"][1].update(path="/.times"),
        ),
        "UNSATISFIED_PRECONDITION",
    ),
    "a route that names a list": (
        lambda s: s["routes"][1].update(output=["times"]),
        "UNRESOLVED_REFERENCE",
    ),
    "an output that is the root": (
        lambda s: _output(s, "mark").update(path="."),
        "OUTPUT_PATH_FORBIDDEN",
    ),
    "an output path with another spelling": (
        lambda s: _output(s, "mark").update(path="./public/mark.bin"),
        "OUTPUT_PATH_FORBIDDEN",
    ),
    "an output path with an empty segment": (
        lambda s: _output(s, "mark").update(path="public//mark.bin"),
        "OUTPUT_PATH_FORBIDDEN",
    ),
    "two outputs that differ only in case": (
        lambda s: s["outputs"].append(
            {**_output(s, "mark"), "id": "mark2", "path": "public/MARK.bin"}
        ),
        "AMBIGUOUS_SEMANTICS",
    ),
    "an input path that is no path": (
        lambda s: s["semantic_inputs"][1].update(path="content\x00.json"),
        "",
    ),
    "no outputs": (lambda s: s.update(outputs=[]), "UNSATISFIED_PRECONDITION"),
    "no routes part": (lambda s: s.pop("routes"), "UNRESOLVED_REFERENCE"),
}


@pytest.mark.parametrize("case", CONTRACT_REFUSALS)
def test_a_contract_that_leaves_a_question_open_is_refused(
    capsys, stores, tmp_path, case
) -> None:
    edit, error = CONTRACT_REFUSALS[case]
    root = _site(tmp_path / "site", contract=edit)
    code, report = _build(capsys, stores, root, tmp_path / "out")
    assert code == 2, report
    assert report["typed_failure"].startswith(ERROR + error), report
    assert not (tmp_path / "out/package/src").exists()
    assert not list((tmp_path / "out").glob("package/evidence/*"))


def test_a_symlink_loop_is_refused(capsys, stores, tmp_path) -> None:
    root = _site(
        tmp_path / "site",
        contract=lambda s: s["semantic_inputs"][1].update(path="loop"),
    )
    (root / "loop").symlink_to("loop")
    code, report = _build(capsys, stores, root, tmp_path / "out")
    assert code == 2 and report["typed_failure"] == ERROR + "OUTPUT_PATH_FORBIDDEN"


def test_a_second_site_contract_is_refused(capsys, stores, tmp_path) -> None:
    second = SITE_CONTRACT.replace("site-realization", "other-realization")

    def topology(t: dict[str, Any]) -> None:
        t["capabilities"]["provides"][0]["contract_refs"].append(second)
        t["contracts"]["public"].append(second)

    def repository(r: dict[str, Any]) -> None:
        rows = r["source_surfaces"]["authoritative"]["domain"]
        rows.append({**rows[0], "coordinate": second})

    root = _site(tmp_path / "site", topology=topology, repository=repository)
    code, report = _build(capsys, stores, root, tmp_path / "out")
    assert code == 2
    assert report["typed_failure"] == ERROR + "AMBIGUOUS_SEMANTICS", report


def test_an_edited_site_no_longer_verifies(capsys, stores, tmp_path) -> None:
    out = tmp_path / "out"
    assert _build(capsys, stores, _site(tmp_path / "site"), out)[0] == 0
    page = out / "package/src/pages/index.astro"
    page.write_text(page.read_text() + "<!-- by hand -->\n")
    with pytest.raises((RevisionMismatch, UnsatisfiedPrecondition)):
        verify_package_build(out / "package")


@pytest.mark.parametrize(
    ("path", "route"),
    [
        ("src/pages/index.astro", "/"),
        ("src/pages/about.astro", "/about"),
        ("src/pages/about/index.astro", "/about"),
        ("src/pages/about/me.md", "/about/me"),
        ("src/pages/data.json.ts", "/data.json"),
        ("src/pages/_draft.astro", None),
        ("src/pages/_parts/a.astro", None),
        ("src/pages/style.css", None),
        ("src/components/a.astro", None),
        ("src/pages/about/me.markdown", "/about/me"),
        ("src/pages/index.html.ts", "/"),
        ("src/pages/.well-known/a.json.ts", "/.well-known/a.json"),
        ("src/pages/.hidden.astro", None),
        ("public/a.html", "/a.html"),
        ("public/a/index.html", "/a"),
        ("public/a.woff2", None),
    ],
)
def test_the_served_path_follows_file_based_routing(path, route) -> None:
    assert served_path(path) == route


def test_a_dynamic_segment_names_no_exact_path() -> None:
    with pytest.raises(InvalidRequest):
        served_path("src/pages/[...all].astro")


def test_only_a_binding_that_declares_the_whole_form_applies() -> None:
    entry = yaml.safe_load((FIXTURE / "binding-candidate.yaml").read_text())[0]
    assert entry["id"] == BINDING
    assert applies(entry)
    for removed in ("maps", "site_realization_contract", "rules"):
        assert not applies({k: v for k, v in entry.items() if k != removed})
    admitted = yaml.safe_load((_ADMITTED_GITHUB / "binding_catalog.yaml").read_text())
    assert not any(applies(b) for b in admitted["bindings"])
