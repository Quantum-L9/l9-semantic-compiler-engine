"""Builds a synthetic ``dependency`` product on disk that can be compiled to a conformance closure.

The topology, RepositorySpec and WorkflowSpec are the compiler's own dependency re-declared, as
``test_package_build._product`` does it; everything product-specific is the synthetic tally package of
``tests/fixtures/synthetic_dependency_closure``. Its conformance profile lives in a throwaway owner
repository, resolved through ``product-lock`` exactly as a published one is. Nothing here names a
real product, and nothing here is a test.
"""

from __future__ import annotations

import copy
import hashlib
import shutil
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from test_product import _CANONICAL_AUTHORITY_REVISION

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.loader import load_document

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/synthetic_dependency_closure"
BINDING = "l9.binding/python-dependency-package@1"
PACKAGE = "synthetic_tally"
ARCHETYPE = "l9.dependency-archetype/semantic-subsystem@1"
SURFACE = {
    "id": "tally",
    "capability_ref": "l9.capability/semantic-compilation",
    "contract_ref": "l9.semantic-compiler.contract/compile@1",
}
PACKAGING = {
    "distribution_name": "synthetic-tally",
    "import_package": PACKAGE,
    "version": "0.1.0",
    "requires_python": ">=3.11",
    "runtime_dependencies": [],
    "build_system": {
        "backend": "setuptools.build_meta",
        "requires": ["setuptools>=75"],
        "package_dir": {"": "src"},
        "packages": [PACKAGE, f"{PACKAGE}.core"],
    },
}
FIXTURE_REF = "urn:synthetic:tally:fixtures:Tally:1.0"
INVARIANTS_REF = "urn:synthetic:tally:invariants"
LAWS = ("TALLY-SUM-001", "TALLY-RESUME-001", "TALLY-REJECT-001")
PROFILE = "l9.fixture-profile/synthetic-dependency-core@0"
PROFILE_PATH = "catalog/fixture-profile-synthetic-dependency-core-0.yaml"
# Obligations the profile carries beyond the product's own law; the text is the test's.
PROFILE_LAWS = {
    "l9.product-kinds/global@1#kinds.dependency.forbidden.implicit_gate_registration": (
        "static_inspection"
    ),
    "l9.product-kinds/global@1#kinds.dependency.requires.installable_artifact": (
        "external_runtime_evidence"
    ),
}
_GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@t",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@t",
    "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z",
    "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z",
    "GIT_CONFIG_GLOBAL": "/dev/null",
    "GIT_CONFIG_NOSYSTEM": "1",
    "PATH": "/usr/bin:/bin:/usr/local/bin",
}
Edit = Callable[[dict[str, Any]], None]


def sha256(raw: bytes) -> str:
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", *args],
        cwd=root,
        env=_GIT_ENV,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def commit(root: Path) -> str:
    """Commit everything under *root* and return the commit's id."""
    git(root, "init", "-q")
    git(root, "add", ".")
    git(root, "commit", "-q", "--no-gpg-sign", "-m", "synthetic")
    return git(root, "rev-parse", "HEAD")


@dataclass
class Product:
    root: Path
    commit: str
    repository_id: str
    # The owner catalog holding the bound profile, or None when the product declares none.
    catalog: Path | None

    def inputs(self) -> list[str]:
        return [
            "--topology",
            str(self.root / "product-topology.yaml"),
            "--repository-spec",
            str(self.root / "repository-spec.yaml"),
            "--workflow-spec",
            str(self.root / "workflow-spec.yaml"),
        ]


def _dump(path: Path, document: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(document, sort_keys=False), "utf-8")


def _profile_store(
    root: Path,
    fixture_digest: str,
    product_ref: str,
    law: dict[str, Any],
    edit: Edit | None,
) -> tuple[Path, str]:
    profile: dict[str, Any] = {
        "schema": "l9-conformance/fixture-profile@1",
        "id": PROFILE,
        "status": "candidate",
        "lifecycle_stage": "candidate",
        "conformance_class": "core",
        "synthetic": True,
        "scope": {"product_kind": "dependency", "archetype_ref": ARCHETYPE},
        "obligations": [
            {
                "id": f"O-{entry['id']}",
                "law_ref": entry["id"],
                "statement": entry["statement"],
                "verification_class": entry["verification_class"],
            }
            for entry in law["invariants"]
        ]
        + [
            {
                "id": f"O-KIND-{n}",
                "law_ref": ref,
                "statement": f"Synthetic statement of {ref}.",
                "verification_class": verification,
            }
            for n, (ref, verification) in enumerate(PROFILE_LAWS.items())
        ],
        "product_fixture_sets": {
            "sets": [
                {
                    "product_ref": product_ref,
                    "ref": FIXTURE_REF,
                    "digest": fixture_digest,
                }
            ]
        },
    }
    if edit is not None:
        edit(profile)
    raw = yaml.safe_dump(profile, sort_keys=False).encode()
    (root / "catalog").mkdir(parents=True)
    (root / PROFILE_PATH).write_bytes(raw)
    _dump(
        root / "catalog/INDEX.yaml",
        {
            "schema": "l9-conformance/profile-catalog@1",
            "profiles": [
                {
                    "id": PROFILE,
                    "status": "candidate",
                    "conformance_class": "core",
                    "path": PROFILE_PATH,
                    "digest": sha256(raw),
                }
            ],
        },
    )
    return root, commit(root)


def write_product(
    base: Path,
    authority: Path,
    *,
    fixture: Edit | None = None,
    topology: Edit | None = None,
    repository: Edit | None = None,
    workflow: Edit | None = None,
    profile: Edit | None = None,
    source: Callable[[Path], None] | None = None,
    laws: Sequence[dict[str, Any]] = (),
    bind_profile: bool = True,
) -> Product:
    """Write, lock and commit the synthetic product under *base*; edits run before any digest.

    *laws* are further invariants of the product, beside the ones its fixture states.
    """
    root = base / "product"
    root.mkdir(parents=True)
    shutil.copytree(FIXTURE / "src", root / "src")
    shutil.copytree(FIXTURE / "tests", root / "tests")
    shutil.copytree(ROOT / "contracts", root / "contracts")
    if source is not None:
        source(root)

    invariants = (FIXTURE / "conformance/invariants.yaml").read_bytes()
    law = yaml.safe_load(invariants)
    if laws:
        law["invariants"] += laws
        invariants = yaml.safe_dump(law, sort_keys=False).encode()
    (root / "conformance").mkdir()
    (root / "conformance/invariants.yaml").write_bytes(invariants)
    document = yaml.safe_load(
        (FIXTURE / "conformance/fixture-cases.yaml").read_text("utf-8")
    )
    document["law_index"] = [
        {
            "law_ref": entry["id"],
            "law_kind": "product_invariant",
            "statement": entry["statement"],
            "verification_class": entry["verification_class"],
            "source": {
                "artifact": INVARIANTS_REF,
                "revision": law["revision"],
                "digest": sha256(invariants),
            },
        }
        for entry in law["invariants"]
    ]
    if fixture is not None:
        fixture(document)
    _dump(root / "conformance/fixture-cases.yaml", document)
    fixture_digest = sha256((root / "conformance/fixture-cases.yaml").read_bytes())

    t = yaml.safe_load((ROOT / "product-topology.yaml").read_text("utf-8"))
    t["interfaces"] = {"actions": [], "public_programmatic_surfaces": [dict(SURFACE)]}
    t["ports"]["inbound"][0]["implementation_ref"] = (
        f"src/{PACKAGE}/core/service.py::TallyService"
    )
    t["effects"]["consequential_operations"] = []
    t["build"]["target_binding_refs"] = [BINDING]
    t["conformance"] = {
        "profile_refs": [PROFILE] if bind_profile else [],
        "required_classes": ["core"],
        "final_conformance_required": True,
        "fixture_case_refs": [{"ref": FIXTURE_REF, "digest": fixture_digest}],
    }
    if topology is not None:
        topology(t)
    _dump(root / "product-topology.yaml", t)

    r = yaml.safe_load((ROOT / "repository-spec.yaml").read_text("utf-8"))
    r["product_binding"]["topology"]["digest"] = load_document(
        root / "product-topology.yaml"
    ).digest
    # The compiler's own stage ledgers and self-host sources are not this product's.
    r["repository_structure"].pop("compiler_domain_ledgers")
    r["packaging"] = copy.deepcopy(PACKAGING)
    r["source_surfaces"]["authoritative"]["compiler_domain"] = [
        entry
        for entry in r["source_surfaces"]["authoritative"]["compiler_domain"]
        if entry["path"] in ("workflow-spec.yaml", "contracts/compiler-core.yaml")
    ]
    r["source_surfaces"]["authoritative"]["conformance"] = [
        {
            "path": "conformance/invariants.yaml",
            "semantic_role": "invariant_catalog",
            "coordinate": INVARIANTS_REF,
        },
        {
            "path": "conformance/fixture-cases.yaml",
            "semantic_role": "conformance_fixture_cases",
            "coordinate": FIXTURE_REF,
        },
    ]
    if repository is not None:
        repository(r)
    _dump(root / "repository-spec.yaml", r)

    w = yaml.safe_load((ROOT / "workflow-spec.yaml").read_text("utf-8"))
    if workflow is not None:
        workflow(w)
    _dump(root / "workflow-spec.yaml", w)

    product = Product(root, "", r["repository"]["id"], None)
    lock = [
        "product-lock",
        *product.inputs(),
        "--authority-root",
        str(authority),
        "--authority-revision",
        _CANONICAL_AUTHORITY_REVISION,
        "--output",
        str(root / "semantics.lock.yaml"),
    ]
    if bind_profile:
        product.catalog, revision = _profile_store(
            base / "conformance-owner", fixture_digest, t["product"]["id"], law, profile
        )
        lock += [
            "--conformance-root",
            str(product.catalog),
            "--conformance-revision",
            revision,
        ]
    assert main(lock) == 0
    product.commit = commit(root)
    return product
