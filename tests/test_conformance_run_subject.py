"""SCE-10: a pytest/v2 conformance run record names the subject the driver exercised.

Generic gap: the rendered suite's outcome record named no subject, so a run against an in-memory
double and a run against a real provider were indistinguishable. The run record (written to
``L9_CONFORMANCE_RUN`` beside the unchanged outcome record) carries the identity the driver reports
through the optional ``subject_identity()``. A run whose subject is missing, malformed or varies
between cases is unqualified. The run record is evidence only: ``subject_identified`` names the
subject and qualifies nothing, and no compiler path enforces a non-live rule on it. The last two
tests only show what a consumer that applies the existing, unwired non-live receipt rule
(passes/provider_compatibility.py) would get from these records; they are not enforcement.

The drivers are synthetic: the counter corpus of test_pytest_suite.py plus a store-like double.
No real product is named.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_f1_corpus import HARNESS_SURFACE
from test_fixture_ir import POSITIVE as FIXTURE_IR
from test_provider_compatibility import ADMITTED, _load, _p01_case_with_receipt
from test_provider_compatibility import _run as evaluate_case
from test_pytest_suite import COUNTER_DRIVER

from l9_semantic_compiler.passes import provider_compatibility as pc
from l9_semantic_compiler.passes.pytest_suite import (
    RUN_RECORD_ENV,
    SUBJECT_IDENTIFIED,
    render_pytest_suite,
    runtime_receipt_subject,
)

STORE_IDENTITY = {
    "subject_ref": "urn:example:adapter:DocumentStore:1",
    "subject_kind": "live_deployment",
    "provider": "ExampleDB",
    "provider_server_version": "9.0.9",
}
COUNTER_IDENTITY = {
    "subject_ref": "urn:example:counter:InMemoryCounter:1",
    "subject_kind": "in_memory",
    "provider": None,
    "provider_server_version": None,
}

SUBJECT_DRIVERS = f"""
import itertools

from counter_driver import Counter

STORE_IDENTITY = {STORE_IDENTITY!r}
COUNTER_IDENTITY = {COUNTER_IDENTITY!r}


class StoreLike(Counter):
    def subject_identity(self):
        return dict(STORE_IDENTITY)


class InMemoryCounter(Counter):
    def subject_identity(self):
        return dict(COUNTER_IDENTITY)


class MissingKey(Counter):
    def subject_identity(self):
        return {{"subject_ref": "urn:example:x:1", "subject_kind": "in_memory"}}


class Raises(Counter):
    def subject_identity(self):
        raise RuntimeError("no identity")


class EmptyKind(Counter):
    def subject_identity(self):
        return dict(COUNTER_IDENTITY, subject_kind="")


_SEQUENCE = itertools.count()


class Varying(Counter):
    def __init__(self):
        super().__init__()
        self.n = next(_SEQUENCE)

    def subject_identity(self):
        return dict(COUNTER_IDENTITY, subject_ref=f"urn:example:counter:Instance:{{self.n}}")


def store_like():
    return StoreLike()


def in_memory_counter():
    return InMemoryCounter()


def no_identity():
    return Counter()


def missing_key():
    return MissingKey()


def raises():
    return Raises()


def empty_kind():
    return EmptyKind()


def varying():
    return Varying()


_CONSTRUCTED = itertools.count()


def fails_first_init():
    # The first case's driver never comes up; every later case's driver reports a valid identity.
    if next(_CONSTRUCTED) == 0:
        raise RuntimeError("driver could not start")
    return StoreLike()
"""


@pytest.fixture(scope="module")
def suite_files() -> dict[str, bytes]:
    return render_pytest_suite(FIXTURE_IR, HARNESS_SURFACE)


@pytest.fixture(scope="module")
def technology_capabilities():
    return _load(ADMITTED / "technology_capabilities.yaml")


@pytest.fixture(scope="module")
def ledger_bindings():
    return pc.provider_bindings(_load(ADMITTED / "binding_catalog.yaml"))


def _run(
    tmp_path: Path, files: dict[str, bytes], factory: str, *, run_record: bool = True
) -> tuple[dict, dict | None]:
    """Run the rendered suite with one subject driver; return the outcome and run records."""
    suite = tmp_path / "suite"
    suite.mkdir()
    for name, content in files.items():
        (suite / name).write_bytes(content)
    drivers = tmp_path / "drivers"
    drivers.mkdir()
    (drivers / "counter_driver.py").write_text(COUNTER_DRIVER)
    (drivers / "subject_drivers.py").write_text(SUBJECT_DRIVERS)
    outcomes = tmp_path / "outcomes.json"
    run = tmp_path / "run.json"
    env = {
        **os.environ,
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTHONPATH": str(drivers),
        "L9_CONFORMANCE_OUTCOMES": str(outcomes),
        "L9_CONFORMANCE_DRIVER": f"subject_drivers:{factory}",
    }
    env.pop(RUN_RECORD_ENV, None)
    if run_record:
        env[RUN_RECORD_ENV] = str(run)
    subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(suite)],
        cwd=suite,
        env=env,
        capture_output=True,
        check=False,
    )
    record = json.loads(run.read_text()) if run.is_file() else None
    return json.loads(outcomes.read_text()), record


# --- positive witnesses -------------------------------------------------------------------------


def test_a_store_like_driver_run_record_names_its_subject(tmp_path, suite_files):
    outcomes, record = _run(tmp_path, suite_files, "store_like")
    assert record["binding"] == "pytest/v2"
    assert record["subject"] == STORE_IDENTITY
    assert record["subject_status"] == "identified"
    assert record["qualification"] == SUBJECT_IDENTIFIED
    # The outcome record is unchanged in shape and agrees with the run record.
    assert record["outcomes"] == outcomes
    assert all(isinstance(v, str) for v in outcomes.values())


def test_a_non_state_fixture_driver_run_record_names_its_own_subject(
    tmp_path, suite_files
):
    outcomes, record = _run(tmp_path, suite_files, "in_memory_counter")
    assert record["subject"] == COUNTER_IDENTITY
    assert record["subject_status"] == "identified"
    assert record["qualification"] == SUBJECT_IDENTIFIED
    assert record["outcomes"] == outcomes


def test_without_the_run_record_path_only_the_outcome_record_is_written(
    tmp_path, suite_files
):
    outcomes, record = _run(tmp_path, suite_files, "store_like", run_record=False)
    assert record is None
    assert outcomes and all(
        v in {"pass", "fail", "error", "unresolved"} for v in outcomes.values()
    )


# --- negative witnesses: never silently qualified ------------------------------------------------


def test_a_driver_without_an_identity_is_unqualified(tmp_path, suite_files):
    _, record = _run(tmp_path, suite_files, "no_identity")
    assert record["subject"] is None
    assert record["subject_status"] == "absent"
    assert record["qualification"] == "unqualified"
    assert runtime_receipt_subject(record) is None


@pytest.mark.parametrize("factory", ["missing_key", "raises", "empty_kind"])
def test_a_malformed_identity_is_unqualified(tmp_path, suite_files, factory):
    _, record = _run(tmp_path, suite_files, factory)
    assert record["subject"] is None
    assert record["subject_status"] == "malformed"
    assert record["qualification"] == "unqualified"
    assert runtime_receipt_subject(record) is None


def test_an_identity_that_varies_between_cases_is_unqualified(tmp_path, suite_files):
    _, record = _run(tmp_path, suite_files, "varying")
    assert record["subject"] is None
    assert record["subject_status"] == "inconsistent"
    assert record["qualification"] == "unqualified"
    assert runtime_receipt_subject(record) is None


def test_a_case_whose_driver_never_starts_leaves_the_run_unqualified(
    tmp_path, suite_files
):
    outcomes, record = _run(tmp_path, suite_files, "fails_first_init")
    # One case errored in setup, the others ran against a driver that reported an identity.
    assert "error" in outcomes.values()
    assert set(outcomes.values()) - {"error"}
    assert record["subject"] is None
    assert record["subject_status"] == "absent"
    assert record["qualification"] == "unqualified"
    assert runtime_receipt_subject(record) is None


# --- consumer view: the unwired non-live receipt rule applied to run records ---------------------
# Not enforcement: no compiler path imports passes/provider_compatibility.py (BLK-1). These show
# that the record carries what that rule needs, if a consumer applies it.


def _token_with_run_subject(record, technology_capabilities, ledger_bindings):
    """Evaluate the p01 receipt case with the receipt's subject taken from a run record."""
    coordinates = runtime_receipt_subject(record)
    assert coordinates is not None
    doc = _p01_case_with_receipt("replica_set", "replica_set")
    doc["case"]["receipts"][0]["subject_kind"] = coordinates["subject_kind"]
    return evaluate_case(doc, technology_capabilities, ledger_bindings)["tokens"][
        "conditional_updates"
    ]


def test_an_in_memory_run_subject_fails_the_non_live_rule_when_a_consumer_applies_it(
    tmp_path, suite_files, technology_capabilities, ledger_bindings
):
    _, record = _run(tmp_path, suite_files, "in_memory_counter")
    assert record["qualification"] == SUBJECT_IDENTIFIED
    token = _token_with_run_subject(record, technology_capabilities, ledger_bindings)
    assert token["result"] != pc.RUNTIME
    assert token["receipts_ignored"] == 1


def test_a_live_run_subject_passes_the_non_live_rule_when_a_consumer_applies_it(
    tmp_path, suite_files, technology_capabilities, ledger_bindings
):
    # Control for the test above: the same receipt with a live subject passes, so the in-memory
    # refusal comes from the subject kind and not some other coordinate.
    _, record = _run(tmp_path, suite_files, "store_like")
    token = _token_with_run_subject(record, technology_capabilities, ledger_bindings)
    assert token["result"] == pc.RUNTIME
    assert token["receipts_ignored"] == 0
