"""What a store declares beyond the plain commit protocol, and what of it is refused (docs/adr/0048).

On the synthetic slots of ``tests/synthetic_slot_store.py``. What the store then does on a real PostgreSQL is in
``tests/test_slot_store_postgres.py``.
"""

from __future__ import annotations

import copy
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any

import pytest
import synthetic_behavior_node as sbn
import synthetic_slot_store as sss
from test_http_service_package import _assert_strict

from l9_semantic_compiler.engine.errors import InvalidSpec
from l9_semantic_compiler.passes import port_realization as pr


def _contracts() -> list[dict[str, Any]]:
    return [sbn.document(action) for action in ("slot.revise", "slot.reconcile")]


@pytest.fixture
def slots() -> SimpleNamespace:
    """The document and the contracts, for a test that changes them."""
    return SimpleNamespace(store=copy.deepcopy(sss.STORE), contracts=_contracts())


@pytest.fixture
def kept() -> SimpleNamespace:
    contracts = _contracts()
    sss._with_budget(contracts[0])
    return SimpleNamespace(store=copy.deepcopy(sss.KEPT), contracts=contracts)


def _build(given: SimpleNamespace) -> tuple[dict[str, bytes], dict[str, Any]]:
    operations = pr._port_operations(given.contracts, sss.PORT)
    try:
        return pr._record_store(given.store, operations, "")
    except pr._Problem as exc:
        raise InvalidSpec(str(exc)) from exc


def _commit(given: SimpleNamespace, name: str = "commit_revision") -> dict[str, Any]:
    # A mapping of its own: the two commits are declared with shared parts.
    given.store["operations"][name] = copy.deepcopy(given.store["operations"][name])
    return given.store["operations"][name]


def _port(given: SimpleNamespace, name: str) -> dict[str, Any]:
    return next(
        o
        for p in given.contracts[0]["ports"]
        for o in p["operations"]
        if o["operation"] == name
    )


def test_the_record_says_what_goes_beyond_the_plain_protocol(kept):
    _, record = _build(kept)
    assert record["product_functions"] == {}
    revision, refusal = (
        record["operations"][n] for n in ("commit_revision", "commit_refusal")
    )
    says = {"values": ["request_digest"], "otherwise": "identity_conflict"}
    assert revision["identity_says"] == refusal["identity_says"] == says
    assert revision["identity_space"] == refusal["identity_space"] == "operations"
    assert revision["kept_refusals"] == ["revision_moved"]
    assert revision["deadline"] == {"parameter": "budget_ms", "reserve_ms": 600}
    assert "deadline" not in refusal and "kept_refusals" not in refusal
    assert record["commit_identity"].endswith("when a repeat says something else")


def test_two_behaviors_may_read_different_fields_of_one_answer(slots):
    """slot.reconcile does not name the digest slot.revise reads."""
    fields = [
        {f["name"] for o in _reads(c) for f in o["outcomes"][0]["fields"]}
        for c in slots.contracts
    ]
    assert fields == [{"request_digest", "receipt"}, {"receipt"}]
    operations = pr._port_operations(slots.contracts, sss.PORT)
    found = operations["read_receipt"]["outcomes"][0]["fields"]
    assert {f["name"] for f in found} == {"request_digest", "receipt"}


def _reads(contract: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        o
        for p in contract["ports"]
        for o in p["operations"]
        if o["operation"] == "read_receipt"
    ]


def test_a_field_one_of_them_needs_is_always_there(slots):
    (mine,), (other,) = (_reads(c) for c in slots.contracts)
    other["outcomes"][0]["fields"][0]["optional"] = False
    operations = pr._port_operations(slots.contracts, sss.PORT)
    (receipt,) = (
        f
        for f in operations["read_receipt"]["outcomes"][0]["fields"]
        if f["name"] == "receipt"
    )
    assert receipt["optional"] is False


@pytest.mark.parametrize(
    "change",
    [
        lambda o: o["outcomes"][0]["fields"][0].update(sort="string"),
        lambda o: o["outcomes"].append(
            {"outcome": "gone", "class": "returned", "fields": []}
        ),
        lambda o: o["parameters"].pop(),
    ],
    ids=["another sort", "another outcome", "another parameter"],
)
def test_two_behaviors_that_disagree_are_refused(slots, change):
    change(_reads(slots.contracts[1])[0])
    with pytest.raises(InvalidSpec, match="declare one port operation differently"):
        pr._port_operations(slots.contracts, sss.PORT)


Change = Callable[[SimpleNamespace], Any]


def _refused(**more: Any) -> dict[str, Any]:
    return {"condition": "expected_revision", "outcome": "revision_moved", **more}


REFUSED: dict[str, tuple[Change, str]] = {
    "no answer where no other is": (
        lambda g: _commit(g).pop("not_committed"),
        "not_committed says which of",
    ),
    "an outcome nothing answers": (
        lambda g: _commit(g).pop("refused"),
        "nothing answers ['revision_moved']",
    ),
    "a condition that is not one": (
        lambda g: _commit(g).update(refused=[_refused(condition="slot_id")]),
        "names one needed row or one condition",
    ),
    "a row that may be absent": (
        lambda g: _commit(g).update(
            refused=[{"row": "slot", "outcome": "revision_moved"}]
        ),
        "names one needed row or one condition",
    ),
    "two reasons at once": (
        lambda g: _commit(g).update(refused=[_refused(row="slot")]),
        "names one needed row or one condition",
    ),
    "one reason twice": (
        lambda g: _commit(g).update(refused=[_refused(), _refused()]),
        "expected_revision has an outcome already",
    ),
    "a refusal that says it was written": (
        lambda g: _commit(g).update(refused=[_refused(outcome="committed")]),
        "is no outcome of class not_committed",
    ),
    "an interruption that says it was written": (
        lambda g: _commit(g).update(interrupted="undecided"),
        "undecided is no outcome of class not_committed",
    ),
    "a shared identity nobody compares": (
        lambda g: [
            _commit(g, "read_receipt").update(rows={}, fields={}),
            *(
                _commit(g, n).pop("identity_says")
                for n in ("commit_revision", "commit_refusal")
            ),
        ],
        "says what a repeat says again",
    ),
    "operations that compare something else": (
        lambda g: _commit(g)["identity_says"].update(
            values={"slot": {"parameter": "slot_id"}}
        ),
        "what is said and the answer to a repeat have to be the same",
    ),
    "a comparison with what is stored": (
        lambda g: _commit(g)["identity_says"].update(
            values={"request_digest": {"record": ["slot", "state"]}}
        ),
        "reads no row slot",
    ),
    "a comparison with the clock": (
        lambda g: _commit(g)["identity_says"].update(
            values={"request_digest": {"clock": "now"}}
        ),
        "is not what the caller said",
    ),
    "a comparison of nothing": (
        lambda g: _commit(g)["identity_says"].update(values={}),
        "identity_says names no value",
    ),
    "a space with the name of an operation": (
        lambda g: _commit(g).update(identity_space="commit_refusal"),
        "is not the name of an identity space",
    ),
    "a deadline without an answer for it": (
        lambda g: _commit(g).pop("interrupted"),
        "a deadline needs interrupted",
    ),
    "a deadline that is no int": (
        lambda g: _commit(g)["deadline"].update(parameter="slot_id"),
        "the deadline names no int that is always there",
    ),
    "a deadline that keeps nothing back": (
        lambda g: _commit(g)["deadline"].update(reserve_ms=0),
        "reserve_ms is no positive number",
    ),
    "a late read that has an answer": (
        lambda g: _commit(g, "read_slot")["deadline"].update(late="looked_up"),
        "looked_up is no outcome that says no answer",
    ),
    "a kept refusal the other operation cannot repeat": (
        lambda g: _port(g, "commit_refusal")["outcomes"].pop(),
        "each of them has this outcome",
    ),
    "a refusal with a field of another sort": (
        lambda g: _commit(g)["refused"][0]["fields"].update(
            decided_at={"parameter": "slot_id"}
        ),
        "decided_at: is int, and its value is string",
    ),
    "a receipt of an unknown space": (
        lambda g: _commit(g, "read_receipt")["rows"]["prior"].update(receipt_of="x"),
        "x is no identity space",
    ),
    "a receipt taken for certain": (
        lambda g: _commit(g, "read_receipt")["rows"]["prior"].pop("optional"),
        "a receipt is optional",
    ),
    "a receipt by half its identity": (
        lambda g: _commit(g, "read_receipt")["rows"]["prior"].update(identity=[]),
        "an identity of operations has 1 parts",
    ),
    "something no receipt holds": (
        lambda g: _commit(g, "read_receipt")["fields"].update(
            receipt={"record": ["prior", "body"]}
        ),
        "a receipt does not hold body",
    ),
    "a null that nobody decided about": (
        lambda g: g.store["records"]["slot"]["columns"].pop("note"),
        "slot.note: absent and null cannot be told apart",
    ),
}


@pytest.mark.parametrize("name", REFUSED)
def test_what_a_store_cannot_keep_its_word_on_is_refused(slots, kept, name):
    needs_kept = ("deadline", "late", "kept", "field of another sort")
    given = kept if any(n in name for n in needs_kept) else slots
    change, reason = REFUSED[name]
    _build(given)
    change(given)
    with pytest.raises(InvalidSpec) as refused:
        _build(given)
    assert reason in str(refused.value)


def test_a_refusal_for_a_missing_row_uses_only_what_was_read_before_it(slots):
    commit = _commit(slots)
    commit["rows"] = {"slot": {"optional": False}}
    gone = {"outcome": "gone", "class": "not_committed", "fields": []}
    _port(slots, "commit_revision")["outcomes"].append(gone)
    entry = {"row": "slot", "outcome": "gone", "kept": False}
    commit["refused"].append(entry)
    files, _ = _build(slots)
    assert b'"row:slot": ("gone", False, {})' in files[sss.STORE_FILE]
    gone["fields"] = [sss._optional("state", "string")]
    entry["fields"] = {"state": {"record": ["slot", "state"]}}
    with pytest.raises(InvalidSpec, match="reads no row slot"):
        _build(slots)


def test_a_refusal_for_a_missing_row_names_no_receipt_that_is_read_later(slots):
    commit = _commit(slots)
    prior = copy.deepcopy(slots.store["operations"]["read_receipt"]["rows"]["prior"])
    gone = {
        "outcome": "gone",
        "class": "not_committed",
        "fields": [sss._optional("earlier", "digest")],
    }
    _port(slots, "commit_revision")["outcomes"].append(gone)
    said = {"earlier": {"record": ["prior", "request_digest"]}}
    commit["refused"].append({"row": "slot", "outcome": "gone", "fields": said})
    commit["rows"] = {"prior": prior, "slot": {"optional": False}}
    _build(slots)
    commit["rows"] = {"slot": {"optional": False}, "prior": prior}
    with pytest.raises(InvalidSpec, match="reads no row prior"):
        _build(slots)


def _meant_otherwise() -> dict[str, Callable[[SimpleNamespace], Any]]:
    """Declarations under which a stored receipt would mean something else."""
    both = ("commit_revision", "commit_refusal")

    def space(g: SimpleNamespace) -> None:
        for name in both:
            _commit(g, name)["identity_space"] = "renamed"
        _commit(g, "read_receipt")["rows"]["prior"]["receipt_of"] = "renamed"

    def says(g: SimpleNamespace) -> None:
        for name in both:
            _commit(g, name)["identity_says"]["values"] = {
                "request_digest": {"const": "a"}
            }

    def within(g: SimpleNamespace) -> None:
        for name in both:
            _commit(g, name)["identity_within"] = ["request_digest"]
        prior = _commit(g, "read_receipt")["rows"]["prior"]
        prior["identity"] = [sss.OPERATION, sss.OPERATION]

    return {"space": space, "says": says, "within": within}


@pytest.mark.parametrize("provider", ["postgresql", "mongodb"])
@pytest.mark.parametrize("name", _meant_otherwise())
def test_a_store_whose_identities_mean_something_else_has_another_digest(
    slots, name, provider
):
    """Otherwise it would start on data of the one before, and an identity that was used would count as new."""
    before = _in(slots, provider)[1]["database_schema_digest"]
    assert _in(slots, provider)[1]["database_schema_digest"] == before
    _meant_otherwise()[name](slots)
    assert _in(slots, provider)[1]["database_schema_digest"] != before


def _in(given: SimpleNamespace, provider: str) -> tuple[dict[str, bytes], Any]:
    given.store["provider_binding_ref"] = f"l9.binding/provider/{provider}@1"
    return _build(given)


def test_only_the_name_of_the_provider_decides_the_database(slots):
    """The same declaration for both, with one commit protocol and a runtime module of its own for each."""
    found = {p: _in(slots, p) for p in ("postgresql", "mongodb")}
    runtimes = {
        "postgresql": "record_store_runtime.py",
        "mongodb": "document_store_runtime.py",
    }
    core = f"{sss.SOURCE}/record_store_core.py"
    for provider, (files, _) in found.items():
        assert set(files) == {
            sss.STORE_FILE,
            core,
            f"{sss.SOURCE}/{runtimes[provider]}",
        }
    assert found["postgresql"][0][core] == found["mongodb"][0][core]
    (_, sql), (_, documents) = found.values()
    assert sql["operations"] == documents["operations"]
    assert sql["commit_identity"] == documents["commit_identity"]
    assert documents["requires"] == ["pymongo>=4.18.3"]
    # PostgreSQL keeps tenants apart itself. This one does not, and the manifest says so.
    assert "tenants" not in sql and "not by the server" in documents["tenants"]


def test_a_store_in_documents_keeps_its_keys_unique_by_the_server(slots):
    slots.store["records"]["slot"]["columns"]["label"] = {"sort": "string"}
    slots.store["records"]["slot"]["unique"] = [["label"]]
    slots.store["records"]["taken"] = {
        "key": ["slot_id"],
        "once": True,
        "exclusive": True,
    }
    _commit(slots)["set"] = {"taken": {}}
    text = _in(slots, "mongodb")[0][sss.STORE_FILE].decode()
    assert '{"scope": 1, "label": 1}, {unique: true});' in text
    # The key of an exclusive record is one for every scope, and no write of it can go unnoticed.
    assert (
        '("once", "taken", ("slot_id",), True, ("slot_id",), ("slot_id",), ())' in text
    )


def test_a_row_every_scope_shares_needs_a_provider_that_can_hold_it(slots):
    slots.store["shared_scope"] = "everyone"
    _in(slots, "postgresql")
    with pytest.raises(InvalidSpec, match="cannot keep a row it only reads"):
        _in(slots, "mongodb")


@pytest.mark.parametrize(
    "change",
    [
        lambda store: store["records"]["slot"]["columns"].update(
            more={"sort": "int", "optional": True}
        ),
        lambda store: store["records"]["slot"]["columns"]["state"].update(
            optional=True
        ),
    ],
    ids=["a new column", "a column that can be missing now"],
)
def test_the_digest_of_a_store_in_documents_covers_its_columns(slots, change):
    """No collection states its fields, so nothing else would tell a store from one with others."""
    before = _in(slots, "mongodb")[1]["database_schema_digest"]
    change(slots.store)
    assert _in(slots, "mongodb")[1]["database_schema_digest"] != before


@pytest.mark.parametrize("provider", ["postgresql", "mongodb"])
def test_what_is_written_for_either_database_passes_a_strict_type_check(
    slots, tmp_path, provider
):
    """The two runtime modules. The store itself is a class of one of them, which this check does not follow."""
    files = _in(slots, provider)[0]
    del files[sss.STORE_FILE]
    for path, raw in files.items():
        written = tmp_path / path
        written.parent.mkdir(parents=True, exist_ok=True)
        written.write_bytes(raw)
        _assert_strict(written)


def test_a_store_that_declares_none_of_it_keeps_its_schema(slots):
    """Only a receipt that has to hold more gets the columns for it, so a store that holds data still starts."""
    files, _ = _build(slots)
    assert b'"  said text,"' in files[sss.STORE_FILE]
    for name in ("commit_revision", "commit_refusal"):
        commit = _commit(slots, name)
        del commit["identity_says"], commit["identity_space"]
        commit["refused"] = [
            r for r in commit.get("refused", []) if not r.get("kept")
        ] or []
        outcomes = _port(slots, name)["outcomes"]
        outcomes[:] = [o for o in outcomes if o["outcome"] != "identity_conflict"]
    slots.store["operations"]["read_receipt"] |= {"rows": {}, "fields": {}}
    files, record = _build(slots)
    assert b"said text" not in files[sss.STORE_FILE]
    assert b"RECEIPTS_SAY_MORE" not in files[sss.STORE_FILE]
    assert "identity_says" not in record["operations"]["commit_revision"]
