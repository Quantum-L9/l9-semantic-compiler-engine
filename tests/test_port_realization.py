"""Declared adapters: what a declaration may say, and what is written from it (docs/adr/0036).

Documents only; nothing is run. The generated service runs against a real PostgreSQL in
``tests/test_port_realization_postgres.py``.
"""

from __future__ import annotations

import ast
import copy
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any

import pytest
import synthetic_register_service as srs
import yaml

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.errors import InvalidSpec, SemanticCompilerError
from l9_semantic_compiler.passes.port_realization import (
    _TOKEN_REQUIRES,
    _providers,
    compile_port_realizations,
    stale_files,
    verified_port_realizations,
)

ROOT = Path(__file__).resolve().parents[1]
# The first version of each distribution without a known defect of high or critical severity (OSV, 2027-01-02).
# Raise a number when a later defect makes it wrong. Lowering one lets a consumer install the defect.
SOUND_SINCE = {
    "pymongo": (4, 18, 3),  # CVE-2026-106435, CVE-2026-96749, CVE-2026-96748
    "PyJWT": (2, 14),  # CVE-2026-102268 and four more
    "cryptography": (50, 0),  # CVE-2026-69247
    "psycopg": (3, 2),  # none known
}


def _unsound(requirements: list[str]) -> list[str]:
    """Each of *requirements* that admits a version from before its defects were repaired."""
    wrong = []
    for requirement in requirements:
        said = re.fullmatch(
            r"([A-Za-z0-9-]+)(?:\[[a-z,]+\])?(?:>=([0-9]+(?:\.[0-9]+)*))?", requirement
        )
        assert said, requirement
        floor = tuple(int(part) for part in (said[2] or "0").split("."))
        if floor < SOUND_SINCE[said[1]]:
            wrong.append(requirement)
    return wrong


def test_no_generated_requirement_admits_a_version_with_a_known_high_defect():
    required = [r for p in _providers().values() for r in p.requires]
    required += _TOKEN_REQUIRES
    assert {re.split(r"[\[>]", r)[0] for r in required} == set(SOUND_SINCE)
    assert _unsound(required) == []
    # What this repository runs the generated modules with.
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())
    assert _unsound(project["dependency-groups"]["store-acceptance"]) == []


@pytest.mark.parametrize(
    "lower", ["pymongo>=4.18.2", "pymongo>=4.13", "PyJWT>=2.13", "cryptography"]
)
def test_a_lower_floor_is_noticed(lower):
    assert _unsound([lower]) == [lower]


class Product:
    """The declarations of the synthetic service, without a lock or a build."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.behaviors = srs.behaviors()
        self.documents = {
            name: copy.deepcopy(document) for _, name, document in srs.PORTS
        }
        self.topology: dict[str, Any] = {
            "ports": {
                "outbound": [
                    {"port_ref": ref, "implementation_ref": d["implementation_ref"]}
                    for ref, _, d in srs.PORTS
                ]
            }
        }

    def compile(self) -> list[Any]:
        surfaces = []
        for name, document in self.behaviors.items():
            path = f"behavior/{name}.yaml"
            self._write(path, yaml.safe_dump(document, sort_keys=False))
            surfaces.append({"path": path, "semantic_role": "behavior_contract"})
        for name, document in self.documents.items():
            self._write(f"stores/{name}.yaml", yaml.safe_dump(document))
        self._write(f"{srs.SOURCE}/register_queries.py", srs.QUERIES)
        self.repository: dict[str, Any] = {
            "source_surfaces": {"authoritative": {"domain": surfaces}},
            "port_realizations": {
                "schema": "l9.port-realizations/v1",
                "documents": [f"stores/{name}.yaml" for name in self.documents],
            },
        }
        return compile_port_realizations(self.topology, self.repository, self.root)

    def _write(self, path: str, text: str) -> None:
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)


@pytest.fixture
def product(tmp_path: Path) -> Product:
    return Product(tmp_path)


def test_a_product_that_declares_none_has_none(tmp_path):
    assert verified_port_realizations({}, {}, tmp_path) == []


def test_the_same_declaration_gives_the_same_bytes(product, tmp_path):
    first, second = product.compile(), product.compile()
    assert [b.files for b in first] == [b.files for b in second]


def test_a_product_names_the_groups_of_its_sources_itself(product):
    """What a source is for, its role says. The name of the group it is declared in says nothing."""
    first = product.compile()
    groups = product.repository["source_surfaces"]["authoritative"]
    surfaces = groups.pop("domain")
    groups["ledger_domain"] = surfaces[:1]
    groups["register_domain"] = surfaces[1:]
    groups["product"] = [
        {"path": "product-topology.yaml", "semantic_role": "product_contract"}
    ]
    again = compile_port_realizations(
        product.topology, product.repository, product.root
    )
    assert [b.files for b in again] == [b.files for b in first]


def test_the_record_says_what_the_product_still_owns(product):
    access, register, audience = [b.record for b in product.compile()]
    assert register["shared_scope"] == {
        "scope": "everyone",
        "written_by": ["commit_entry"],
    }
    assert register["operations"] == {
        "commit_entry": {
            "class": "commit",
            "product_functions": [],
            "identity_within": ["tenant_ref"],
        },
        "read_entry": {"class": "read", "product_functions": ["totals"]},
    }
    assert access["product_functions"] == {}
    assert "commit_identity" not in access
    assert access["requires"][-2:] == ["PyJWT>=2.14", "cryptography>=50.0"]
    assert register["requires"] == ["psycopg[binary,pool]>=3.2"]
    assert "binds it to the content" in register["commit_identity"]
    assert audience["reason"] == "nobody counts people yet"
    assert {r["authority_status"] for r in (access, register, audience)} == {
        "compiler_owned"
    }


def test_every_table_is_under_row_security(product):
    _, register, _ = product.compile()
    source = register.files[f"{srs.SOURCE}/register_store.py"].decode()
    tables = source.count("CREATE TABLE") - 1  # l9_store holds no row of a tenant
    assert tables == 5
    for clause in ("ENABLE ROW", "FORCE ROW", "CREATE POLICY own"):
        assert source.count(clause) == tables, clause
    assert source.count("CREATE POLICY shared") == 1


def test_what_is_written_passes_the_checks_of_a_born_repository(product, tmp_path):
    """The Ruff preset l9-ci-core stamps into it: 100 columns, sorted imports."""
    _register(product)["functions"]["more"] = f"{srs.SOURCE}/register_queries.py::more"
    _fields(product)["entries"] = {
        "op": "add",
        "args": [{"query": ["totals", "entries"]}, {"query": ["more", "entries"]}],
    }
    at = tmp_path / "born"
    for built in product.compile():
        for path, raw in built.files.items():
            (at / path).parent.mkdir(parents=True, exist_ok=True)
            (at / path).write_bytes(raw)
    (at / "ruff.toml").write_text(
        'line-length = 100\ntarget-version = "py312"\n'
        '[lint]\nselect = ["E", "F", "B", "I", "UP"]\nignore = ["E501"]\n'
    )
    for command in (["check"], ["format", "--check"]):
        ran = subprocess.run(
            [sys.executable, "-m", "ruff", *command, "--no-cache", "."],
            cwd=at,
            capture_output=True,
            text=True,
            check=False,
        )
        assert ran.returncode == 0, ran.stdout + ran.stderr


def _forbidden_calls(source: str) -> list[str]:
    """What `make hygiene-check` of a born repository refuses under src/: a call of one of three bare names."""
    return [
        f"{node.lineno}: {node.func.id}()"
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"eval", "exec", "print"}
    ]


def test_no_generated_file_has_a_call_a_born_repository_forbids(product):
    files = {p: raw.decode() for b in product.compile() for p, raw in b.files.items()}
    assert len(files) == 6
    assert {
        p: found for p, text in files.items() if (found := _forbidden_calls(text))
    } == {}
    # The rule still sees a call that is written into the same file.
    store = files[f"{srs.SOURCE}/register_store.py"]
    lines = store.count("\n")
    assert _forbidden_calls(store + 'print("here")\n') == [f"{lines + 1}: print()"]


def test_a_store_run_as_a_script_writes_its_schema_and_nothing_else(product, tmp_path):
    store = product.compile()[1].files[f"{srs.SOURCE}/register_store.py"]
    package = tmp_path / "alone/example"
    package.mkdir(parents=True)
    (package / "__init__.py").touch()
    (package / "register_store.py").write_bytes(store)
    # What the module imports beside itself. The real runtime needs a driver this test does not have.
    (package / "record_store_runtime.py").write_text(
        "from typing import Any\n_ABSENT: Any = object()\nAnswer = tuple\nclass Store: ...\n"
    )
    (package / "register_queries.py").write_text("async def totals(*_): ...\n")
    ran = subprocess.run(
        [sys.executable, "-m", "example.register_store"],
        cwd=package.parent,
        capture_output=True,
        check=False,
    )
    assert (ran.returncode, ran.stderr) == (0, b"")
    schema = next(
        ast.literal_eval(node.value)
        for node in ast.parse(store).body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id == "DATABASE_SCHEMA"
    )
    assert ran.stdout.decode() == "".join(f"{line}\n" for line in schema)
    assert schema[0] == 'CREATE SCHEMA "example_register";'
    assert schema[-1].startswith('INSERT INTO "example_register".l9_store VALUES')


def _schema_digest(product: Product) -> str:
    return str(product.compile()[1].record["database_schema_digest"])


def test_a_store_that_holds_data_opens_and_its_database_says_what_an_identity_counts_within(
    product,
):
    """The digest is the one of before this was written down, so what is stored still opens."""
    kept = "sha256:9a57e49fa581fb51aafdf363b38c0f8dcda12aa39fa8dfa2f1eced9027eea373"
    path = f"{srs.SOURCE}/register_store.py"
    assert _schema_digest(product) == kept
    said = 'identity commit_entry ["tenant_ref", "request_id"]'
    text = product.compile()[1].files[path].decode()
    assert f"VALUES (\\'{said}\\');" in text and f"\"commit_entry\": '{said}'" in text
    _commit(product)["identity_within"] = ["name"]
    other = product.compile()[1].files[path].decode()
    assert _schema_digest(product) == kept
    assert said not in other
    assert 'identity commit_entry ["tenant_ref", "name", "request_id"]' in other


def _register(product: Product) -> dict[str, Any]:
    return product.documents["Register"]


def _fields(product: Product) -> dict[str, Any]:
    return _register(product)["operations"]["read_entry"]["fields"]


def _commit(product: Product) -> dict[str, Any]:
    return _register(product)["operations"]["commit_entry"]


def _sent(product: Product, column: str) -> Any:
    """What the generated commit sends for *column* of an entry."""
    source = product.compile()[1].files[f"{srs.SOURCE}/register_store.py"].decode()
    writes = [
        ast.literal_eval(node)
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Tuple)
        and len(node.elts) == 5
        and isinstance(node.elts[1], ast.Constant)
        and str(node.elts[1].value).startswith("INSERT INTO")
    ]
    (statement, values) = next((w[1], w[2]) for w in writes if w[0] == "entry")
    names = statement.split("(", 1)[1].split(")", 1)[0].split(", ")
    return values[names.index(f'"{column}"')][0]


OPEN = (
    "lt",
    ("clock",),
    ("add", ("row", "entry", "began"), ("setting", "fresh_seconds")),
)


def test_when_and_otherwise_mean_the_same_on_top_and_inside(product):
    """A window that is over begins again (CG-1). On top `otherwise` once stood for a missing row alone."""
    said = (
        "else",
        ("if", OPEN, ("row", "entry", "began"), ("absent",)),
        ("clock",),
    )
    assert _sent(product, "began_nested") == ("add", said, ("const", 0))
    assert _sent(product, "began") == said


def test_a_column_that_only_says_when_keeps_its_value(product):
    _commit(product)["set"]["entry"]["kept_at"] = {"clock": "now", "when": srs.OPEN}
    assert _sent(product, "kept_at") == (
        "if",
        OPEN,
        ("clock",),
        ("row", "entry", "kept_at"),
    )


OUTSIDE = f"{srs.SOURCE}/../../../x.py::A"

# What is changed -> what the refusal names.
REFUSED: dict[str, tuple[Any, str]] = {
    "a field nobody gives": (
        lambda p: _fields(p).pop("text"),
        "read_entry.text: nothing says where it comes from",
    ),
    "a field the port does not have": (
        lambda p: _fields(p).update(more={"clock": "now"}),
        "are no fields of found",
    ),
    "a value of another sort": (
        lambda p: _fields(p).update(text={"clock": "now"}),
        "read_entry.text: is string, and its value is int",
    ),
    "a needed field that can be absent": (
        lambda p: _fields(p).update(text={"record": ["general", "text"]}),
        "read_entry.text: is needed, and its value can be absent",
    ),
    "a row that is not read": (
        lambda p: _fields(p).update(text={"record": ["other", "text"]}),
        "reads no row other",
    ),
    "a column that is not kept": (
        lambda p: _fields(p).update(text={"record": ["entry", "title"]}),
        "entry has no column title",
    ),
    "an expression nobody knows": (
        lambda p: _fields(p).update(text={"sql": "SELECT 1"}),
        "unknown expression sql",
    ),
    "a setting that is not declared": (
        lambda p: _register(p).pop("settings"),
        "setting fresh_seconds is not declared",
    ),
    "a function that is not declared": (
        lambda p: _register(p).pop("functions"),
        "function totals is not declared",
    ),
    "a function nobody uses": (
        lambda p: _register(p)["functions"].update(
            idle=f"{srs.SOURCE}/register_queries.py::idle"
        ),
        "['idle'] are never used",
    ),
    "a function of another package": (
        lambda p: _register(p)["functions"].update(totals="src/other/q.py::totals"),
        "a function stands beside the generated module",
    ),
    "an operation that is not mapped": (
        lambda p: _register(p)["operations"].pop("commit_entry"),
        "['commit_entry'] are not both declared and called",
    ),
    "a record that is not declared": (
        lambda p: _register(p)["records"].pop("entry"),
        "record entry is not declared",
    ),
    "a needed column no write gives": (
        lambda p: _register(p)["records"]["taken"].update(
            columns={"why": {"sort": "string"}}
        ),
        "taken: ['why'] are not stated",
    ),
    "an outcome nobody gives": (
        lambda p: _register(p)["operations"]["read_entry"]["rows"].update(
            entry={"optional": True}
        ),
        "missing is stated exactly when a row is needed",
    ),
    "a shared row without a shared scope": (
        lambda p: _register(p).pop("shared_scope"),
        "no shared_scope is declared",
    ),
    "a condition the port does not have": (
        lambda p: _commit(p).update(conditions={"name": {"const": "a"}}),
        "['name'] are no conditions",
    ),
    "a watched column that is not written": (
        lambda p: _commit(p)["raises_when_changed"].update(columns=["entry.revision"]),
        "['revision'] of entry are not written",
    ),
    "a when that says nothing": (
        lambda p: _commit(p)["set"]["entry"]["kept_at"].update(when=None),
        "commit_entry.set.entry.kept_at.when: not an expression",
    ),
    "a when that is no condition, with an otherwise": (
        lambda p: _commit(p)["set"]["entry"]["kept_at"].update(
            when={"clock": "now"}, otherwise={"const": 0}
        ),
        "commit_entry.set.entry.kept_at.when: not a condition",
    ),
    "a column that is set to no expression": (
        lambda p: _commit(p)["set"]["entry"].update(kept_at=None),
        "commit_entry.set.entry.kept_at: not an expression",
    ),
    "a counter that is not one of its scope": (
        lambda p: _commit(p).update(raises=["entry"]),
        "entry is not one counter of its scope",
    ),
    "a condition compared with itself": (
        lambda p: _commit(p).update(conditions={"expected": {"parameter": "expected"}}),
        "is not compared with what is stored alone",
    ),
    "a condition that falls back to itself": (
        lambda p: _commit(p).update(
            conditions={
                "expected": {
                    "record": ["entry", "revision"],
                    "otherwise": {"parameter": "expected"},
                }
            }
        ),
        "is not compared with what is stored alone",
    ),
    "a row that is read at one key and written at another": (
        lambda p: (
            _commit(p)["rows"].update(entry={"by": {"name": {"const": "elsewhere"}}}),
            _commit(p)["set"]["entry"].update(name={"parameter": "name"}),
        ),
        "would write another row of entry than the one it read",
    ),
    "the opposite of nothing, with a way out": (
        lambda p: _fields(p).update(
            fresh={
                "op": "not",
                "args": [
                    {
                        "op": "lt",
                        "args": [{"record": ["general", "revision"]}, {"const": 3}],
                        "otherwise": {"const": False},
                    }
                ],
            }
        ),
        "a value that can be absent",
    ),
    "a condition on the shared row in place of its own": (
        lambda p: _commit(p)["rows"].update(entry={"shared": True, "optional": True}),
        "is not the row of entry this commit is about",
    ),
    "a condition on a row of another record": (
        lambda p: _commit(p)["rows"].update(entry={"of": "ledger", "optional": True}),
        "is not the row of entry this commit is about",
    ),
    "a condition on a row of another key": (
        lambda p: _commit(p)["rows"].update(
            entry={"by": {"name": {"const": "elsewhere"}}, "optional": True}
        ),
        "is not the row of entry this commit is about",
    ),
    "a written record that is kept once": (
        lambda p: _register(p)["records"]["entry"].update(once=True),
        "a record a commit writes cannot be kept once",
    ),
    "the opposite of nothing": (
        lambda p: _fields(p).update(
            fresh={
                "op": "not",
                "args": [
                    {
                        "op": "lt",
                        "args": [{"record": ["general", "revision"]}, {"const": 3}],
                    }
                ],
            }
        ),
        "a value that can be absent",
    ),
    "a key that is no text and no number": (
        lambda p: _register(p)["records"]["entry"].update(unique=[["detail"]]),
        "is no column that is always there",
    ),
    "a unique group of nothing": (
        lambda p: _register(p)["records"]["entry"].update(unique=[[]]),
        "names no column",
    ),
    "an absent value of another sort": (
        lambda p: _register(p)["records"]["ledger"].update(absent={"revision": "0"}),
        "no value of this column",
    ),
    "an identity within what can be absent": (
        lambda p: _commit(p).update(identity_within=["expected"]),
        "identity_within names a parameter that is always there",
    ),
    "a setting of no sort": (
        lambda p: _register(p)["settings"].update(fresh_seconds="seconds"),
        "is no sort of a setting",
    ),
    "a setting that is one of nothing": (
        lambda p: _register(p)["settings"].update(mode={"one_of": []}),
        "one_of names no texts",
    ),
    "a setting not below a text": (
        lambda p: _register(p)["settings"].update(fresh_seconds={"least": "0"}),
        "least is no integer",
    ),
    "a file outside the product": (
        lambda p: (
            _register(p).update(implementation_ref=OUTSIDE),
            p.topology["ports"]["outbound"][1].update(implementation_ref=OUTSIDE),
        ),
        "is not <path>.py::<Symbol>",
    ),
    "a function that writes": (
        lambda p: _commit(p).update(effects=["totals"]),
        "expected",
    ),
    "a word that is no key": (
        lambda p: _commit(p).update(retry=3),
        "expected",
    ),
    "a name that is SQL": (
        lambda p: _register(p).update(database_schema='x"; DROP SCHEMA public; --'),
        "database_schema: not a schema name",
    ),
    "a column that is SQL": (
        lambda p: _register(p)["records"]["entry"]["columns"].update(
            {'a" text); --': {"sort": "string", "optional": True}}
        ),
        "is not a column name",
    ),
    "another provider": (
        lambda p: _register(p).update(
            provider_binding_ref="l9.binding/provider/redis@1"
        ),
        "only ['l9.binding/provider/mongodb@1', 'l9.binding/provider/postgresql@1'] are implemented",
    ),
    "a port the topology binds elsewhere": (
        lambda p: p.topology["ports"]["outbound"][1].update(
            implementation_ref="src/a.py::B"
        ),
        "the topology binds",
    ),
    "a port that is not there": (
        lambda p: p.topology["ports"]["outbound"].pop(1),
        "is no outbound port",
    ),
    "a claim without a credential": (
        lambda p: p.documents["Access"]["operations"]["role_of"].pop("credential"),
        "the operation presents no credential",
    ),
    "a credential that is refused with an answer": (
        lambda p: p.documents["Access"]["operations"]["role_of"]["credential"].update(
            refused="held"
        ),
        "held is no outcome without a field it needs",
    ),
}


@pytest.mark.parametrize("name", REFUSED)
def test_a_declaration_that_does_not_realize_its_port_is_refused(product, name):
    change, reason = REFUSED[name]
    change(product)
    with pytest.raises(InvalidSpec) as refused:
        product.compile()
    assert reason in str(refused.value.diagnostics["problems"])


@pytest.mark.parametrize("raw", [b"a: [1\n", b"\xff\xfe\x00", b"a: 2026-13-45\n"])
def test_a_declaration_that_is_no_yaml_is_refused_by_name(product, raw):
    """The last one is YAML syntax around a date that does not exist."""
    product.compile()
    (name,) = product.repository["port_realizations"]["documents"][:1]
    (product.root / name).write_bytes(raw)
    with pytest.raises(InvalidSpec) as refused:
        compile_port_realizations(product.topology, product.repository, product.root)
    assert refused.value.diagnostics["document"] == name
    assert "not readable as YAML" in refused.value.diagnostics["problems"][0]


def test_what_a_port_cannot_keep_is_refused(product):
    keep = product.behaviors["keep"]["ports"][1]["operations"][0]
    keep["writes"][0]["fields"][1]["nullable"] = True
    with pytest.raises(InvalidSpec) as refused:
        product.compile()
    assert "absent and null cannot be told apart" in str(refused.value.diagnostics)


def test_a_commit_that_does_not_know_its_repeat_is_refused(product):
    keep = product.behaviors["keep"]["ports"][1]["operations"][0]
    keep["outcomes"] = [o for o in keep["outcomes"] if o["class"] != "already_applied"]
    with pytest.raises(InvalidSpec) as refused:
        product.compile()
    assert "one outcome of class already_applied" in str(refused.value.diagnostics)


# ── the command ──────────────────────────────────────────────────────────────


@pytest.fixture
def written(product, capsys) -> Product:
    product.compile()
    for name, document in (
        ("product-topology", product.topology),
        ("repository-spec", product.repository),
    ):
        (product.root / f"{name}.yaml").write_text(yaml.safe_dump(document))
    assert main(["port-realize", "--source-root", str(product.root)]) == 0
    capsys.readouterr()
    return product


def _run(product: Product, *extra: str) -> int:
    return main(["port-realize", "--source-root", str(product.root), *extra])


def test_check_says_when_a_file_is_not_current(written, capsys):
    assert _run(written, "--check") == 0
    path = written.root / srs.SOURCE / "register_store.py"
    path.write_text(path.read_text().replace("FORCE", "NO FORCE"))
    assert _run(written, "--check") == 1
    assert "register_store.py" in capsys.readouterr().out
    built = compile_port_realizations(
        written.topology, written.repository, written.root
    )
    assert stale_files(built, written.root) == [f"{srs.SOURCE}/register_store.py"]
    with pytest.raises(SemanticCompilerError):
        verified_port_realizations(written.topology, written.repository, written.root)
    assert _run(written) == 0
    assert _run(written, "--check") == 0


def test_a_file_somebody_wrote_is_never_replaced(written, capsys):
    path = written.root / srs.SOURCE / "register_store.py"
    path.write_text("mine = 1\n")
    assert _run(written) == 2
    assert path.read_text() == "mine = 1\n"
    assert "register_store.py" in capsys.readouterr().out
