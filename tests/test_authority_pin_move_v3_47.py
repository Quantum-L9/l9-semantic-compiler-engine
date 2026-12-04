"""A04c: the canonical Quantum-L9/.github pin moved acbd296b (v3.46.0) -> 95015fcb (v3.47.0).

v3.47.0 (ADR-044) adds l9.projection/stage-provider-bindings@2 and changes only semantics/ files
this compiler does not consume, so every pinned catalog keeps its bytes: the move relabels the
authority, it does not change any consumed coordinate. These tests prove that offline, from the real
git objects of both revisions (commit -> root tree -> semantics/ tree, each verified against its
own object id), and prove the replays:

* AC-01: _CANONICAL_AUTHORITY_REVISION is 95015fcb; every pinned catalog's admitted bytes are the
  blob its pin names, that blob is the one 95015fcb's semantics/ tree names, and its semantic digest
  matches; the self-host lock binds every consumed catalog at that one revision; mixed, stale and
  unknown revisions are refused.
* AC-02: dcd9d009 still replays (its four changed catalogs verify from authority/replay/dcd9d009/,
  and they are exactly the catalogs whose dcd9d009 bytes differ from the new pin); acbd296b replays
  with no override, because 95015fcb overwrites none of its consumed catalogs.
"""

from __future__ import annotations

import base64
import hashlib
import zlib
from pathlib import Path

import pytest
import yaml
from test_product import (
    _CANONICAL_GIT_OBJECTS,
    _derived_state,
    _edit_derived_lock,
    _lock_failures,
)

from l9_semantic_compiler.engine.canonical import digest
from l9_semantic_compiler.engine.errors import RevisionMismatch
from l9_semantic_compiler.engine.loader import load_document_bytes
from l9_semantic_compiler.product.compiler import (
    _CANONICAL_AUTHORITY_REVISION,
    _CANONICAL_CATALOG_PINS,
    _HISTORICAL_REPLAY_CATALOG_PINS,
    _catalog_pins_for_revision,
    _git_blob_sha,
    _lock_source_revision,
    _pinned_catalog,
    generate_product_lock,
)

_PIN = "95015fcb19fa5125073d38b1f706088676853598"
_PRIOR = "acbd296b0714d83000e4262c737e4aa34ace32d3"
_REPLAY = "dcd9d0092740756c19ac681d399bd438409bdc52"
_ADMITTED = Path("authority/admitted/.github")
_DCD9_REPLAY = Path("authority/replay/dcd9d009")
_ACBD_REPLAY = Path("authority/replay/acbd296b")

# The exact Quantum-L9/.github objects that name revision acbd296b: the commit, its root tree and its
# semantics/ tree, as zlib-compressed git loose objects, produced with `git cat-file` from a clone of
# Quantum-L9/.github. Each is verified against its own object id before it is read.
_PRIOR_GIT_OBJECTS = {
    "acbd296b0714d83000e4262c737e4aa34ace32d3": (
        "eNp9VMuyozYQzZqvUFU2M0V8LUC8UpPUALaxMeaCDb7gHQKBsXkYEPixykfkC/MlITfJLhUtTpe6dFqnq7pP0lRVQQEncOgH2hECMhFm"
        "PI9jOYZqDHlJiSVOkaRElTgVCYTDWMx4RcbMLe5ITUEqKimEiM8yjqAk4VUJEiGVoIAlTohTqHACRhjJ/75XeZ7nEM/LSSLHwkRQUlXI"
        "YhFL/FRJ4cTpEyirGRMP9Nx0YJNPoJNnWdTgm8DJCMmqyCbd80abR9rk34eedP1b3XTkVj7f8oKeB/yWNNWvgJNViZfEKYAZFCFkks9m"
        "KemAWdD1gMG3f2jf/5eW3/K+yMHsr6MvzY0DXNMFh43paH6wX37mGcCAe79KdE3TDU3zdM/qlo6Pjb3BxZ48DGJwLjVNg17jaXpYldSK"
        "Xam+aEfu6LFzyjYoYYCcXROSf8wjxIn5U3eQNnr7mmXz4lIh5UgUWGM/WOX1y9LVKVD7HDgwOdNNjbaXDjIAHsgxMzGnv96bwl1GGbYv"
        "BF98fQxxd++CLLI1bn08FjyL2Ppg1nYhnNV+EQm9cz9SkwH9gzZ90PJpGyO4L8J1tAyf+ssgbhu2fRwMct8FOx37deN7qzlnL6yzZr3y"
        "WLpm6/uCZ4AfcE/K8mU9Xh+O3Y5DZoT3UKcmbDhV5auDNeDriC/QZs1RPrl9YAabXXN5aCMvv3ZPBjipdaxejbH/gBRruyI661vFXrWv"
        "LEeXQ+DCofGc0RiiJVQPQmhj/4TI7ekYHVp00YMwQDn6WSMYryC/Y+tsJlekZmIknlgf9oZuqaetZjhPLXXyRH2FQ9ihe1gejcX2WQ3a"
        "+bZlQOSuDu8Kvcof+VlaiWte49k29bvVO+2ej+teqvsHpCU8uXqOCc6vquBsy217G8dNvApZBth66O6XpN5nUHQbtOvuFUo3WxMttN5W"
        "jYiz2Ar773502gf2Sd70rXupg5bDqrBj3T5lQChQbxcf5vr8ITjUswx5aQvmhnK1czXR3OHlQ24pFK0XyYXnuqI6ri1xU9hXstVgKE0T"
        "Ve8FC9oC6ccg6oKYfzy7pXeqHps2fLzy8XIdOH2IBLcNqDyfj/cq85enUrK6983H8ra4TVONWcfvV7vK/NDi2F16Lzwp+6U66BLz904s"
        "ncV/bwSzI11OwG0oS9CRdiA9BT/yqgqyrqmAN8Q1HaqZrc6TMh5SMkuaCe4Ezy9NWT5nJC36pp4l40WNB4bJSEy/9KSaWEXSf/0ZFHVK"
        "bmSCms4m/mRjZXwHcZ2Cz1vTzciDJAMtmvo7B/747XcwCm9IeoMgTj99IAVftMV+BpHw9SdQfWo9kzIF2WQ5Jq+AL/1wm8yFpKSfdCvS"
        "1z8B1HmjMg=="
    ),
    "f50f22ba7a09a0268a61866c961943e1bb5f287b": (
        "eNorKUpNVTA0NDVmMDEAAgW95JzE0pRUho2St4xvzlvWfy+y/OyuNDapqt89SwwNDMxMTIBK8lNSixKTkjJL9CoTc3MYdE2bd2Xlc2wx"
        "f3Y1niu08vmNyiW3oaalZ5ZklCYxLODsvax3ivPa5Cb1Ff+spdpXRqbbw0wDKslMz8svSmWQsJ14c9fnZaZ/G8pyHd5ZbeOYtPgz1Jwc"
        "S4Z663Vb5pwuVI488fVA0pPO3yKigY5Q2bJikJMY9PJuB81sefJ1ReqTvrdJh75+9njzBGYLyKE5mXlAFwMdfPDaBR+TQNaDG8QbAtLP"
        "x01+Fuy+A6rQ0d3VLyRYLzeFoXjHvLD7k//MKWzbuYTJvHWa/peHk6GKnP1dXOP93eKd/f1cQp1DQKoddL42hu+ZW/zn8t4c0V/mfIKt"
        "5vlw1X4hQZ5OoSGefu4gpVNvSD65ceJMk6uF7DqTWQVx673ZnkM84mMZHxwWHwwMjsSc+LDUouLM/LzUlPjg0uTk1OLi/KL4gKL8tMyc"
        "1OL4MpN4IwMjM11DQ11DAwbBiK1dG/VCJ77LlyhfbmAnPPWA312o5T6ezq5+wa4MSU4zin2/M9jOsfHSePjv8cspn6aLQJX4Jmangkxl"
        "+DBp14vOdCvWs98WJhY0aaVq35nwCaomyNXRxdcV5PrMGfJLBM6+XspezRY7v7KPfdYMbhaYotSCfL3cbAadnXGsL/c8sbhYWryRx4K1"
        "8d75w/egSoJdnUODPEMiQSYtZXzr5D+3q2xr6ULHXiljpmVm50/AlIUGBPgHgQNWMmCmSObXrPdRcUpx32V+vTpi7GgCVRXi7+IPUnIv"
        "t/t6m8+J+dt0sxe5rjLksdB+vAgSoCn5ycUM7k6CwkeWVUm48LYcX92p9XdtWaUF1IScnFy9kooShg8l69+EF/3SPeEiefGH5RHv7tVm"
        "HyEm5BcUM7xvX/x898/PB8uDdvTvE3nt9TM59zxEtiA/JzM5M7WYYVPCbF+O+vpUmWjhL96rO9lv++4ugygpAgZKUUkxQ9Lc3X51DGXz"
        "L7CaK+leNtdJfnk+DaqiFBijqUAlLYUKMgoH3JjNH/5XOdLOP2NRjNwHiJLi5KLMAqCKXx/eWCo8i2tQ9NjgOlEokOHEbiY/qIrU3MS8"
        "kkygd9ftfKs1oeClvPyTja+ehWRNPOX10RmmpqQkMy+9mOHl1r6Xc8wTTntf/qRnyh+Xaimfdh+qpKQosSQ1vZIhre3KYY9DjKxxARGh"
        "d+w3cx10beOGKClJzS3IASoqZmB5lrQ9y236nw3vrW4+lkzZbhqwKAkasOX5RdlpOfnlusAsl1qUlpicqluUmp4JNL4SnANXPdN+7elS"
        "YR60R/Tc/B/zuOdsZpwCAGC6zco="
    ),
    "aeb9ed2a9070e91f1fe4b1eae6546a91ca4af143": (
        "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"
    ),
}


def _object(objects: dict, sha: str) -> tuple[str, bytes]:
    raw = zlib.decompress(base64.b64decode("".join(objects[sha])))
    assert hashlib.sha1(raw, usedforsecurity=False).hexdigest() == sha, sha
    header, _, body = raw.partition(b"\0")
    kind, _, size = header.decode().partition(" ")
    assert int(size) == len(body), sha
    return kind, body


def _tree(objects: dict, sha: str) -> dict[str, str]:
    kind, body = _object(objects, sha)
    assert kind == "tree", sha
    entries, rest = {}, body
    while rest:
        head, _, rest = rest.partition(b"\0")
        _, _, name = head.decode().partition(" ")
        entries[name] = rest[:20].hex()
        rest = rest[20:]
    return entries


def _semantics_blobs(objects: dict, revision: str) -> dict[str, str]:
    """semantics/ file name -> blob id at *revision*, read commit -> root tree -> semantics/."""
    kind, body = _object(objects, revision)
    assert kind == "commit"
    root = body.decode().splitlines()[0].removeprefix("tree ")
    return _tree(objects, _tree(objects, root)["semantics"])


# ── AC-01: the new pin, by bytes ──────────────────────────────────────────────


def test_v3_47_0_is_the_canonical_pin():
    assert _CANONICAL_AUTHORITY_REVISION == _PIN
    assert _PIN in _CANONICAL_GIT_OBJECTS


def test_every_pinned_catalog_is_the_blob_95015fcb_names():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    for name, (_, blob_sha, semantic_digest) in _CANONICAL_CATALOG_PINS.items():
        raw = (_ADMITTED / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha, name
        assert at_pin[name] == blob_sha, name
        assert digest(load_document_bytes(name, raw).document) == semantic_digest, name


def test_the_self_host_lock_binds_every_consumed_catalog_at_the_one_new_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    sources = lock["authority"]["current_global_sources"]
    for name, (_, blob_sha, semantic_digest) in _CANONICAL_CATALOG_PINS.items():
        assert sources[name]["source_revision"] == _PIN, name
        assert sources[name]["blob_sha"] == blob_sha, name
        assert sources[name]["semantic_digest"] == semantic_digest, name
    assert _lock_source_revision(lock) == _PIN


def test_a_derived_lock_is_generated_at_the_new_pin(tmp_path):
    args = _derived_state(tmp_path)
    lock = yaml.safe_load(Path(args["authority_lock_path"]).read_text())
    assert lock["authority"]["baseline_revision"] == _PIN
    assert lock["authority"]["effective_revision"] == f"Quantum-L9/.github@{_PIN}"
    assert _lock_source_revision(lock) == _PIN


# ── AC-01 known bad: mixed, stale and unknown revisions ──────────────────────


def test_a_lock_mixing_the_new_pin_and_acbd296b_has_no_revision():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    lock["authority"]["current_global_sources"]["product_kinds.yaml"][
        "source_revision"
    ] = _PRIOR
    assert _lock_source_revision(lock) is None


def test_a_derived_lock_with_one_catalog_at_acbd296b_is_refused(tmp_path):
    args = _derived_state(tmp_path)
    _edit_derived_lock(
        args,
        lambda lock: lock["authority"]["current_global_sources"][
            "binding_catalog.yaml"
        ].update(source_revision=_PRIOR),
    )
    assert "source_revision:binding_catalog.yaml" in _lock_failures(args)


@pytest.mark.parametrize("stale", [_PRIOR, _REPLAY])
def test_a_stale_revision_is_refused_as_the_authority_to_derive_a_lock_at(
    tmp_path, stale
):
    args = _derived_state(tmp_path)
    with pytest.raises(RevisionMismatch):
        generate_product_lock(
            topology_path=args["topology_path"],
            repository_path=args["repository_path"],
            workflow_path=args["workflow_path"],
            authority_root=args["authority_root"],
            authority_revision=stale,
            lock_path=args["authority_lock_path"],
        )


def test_an_unknown_revision_has_no_pins():
    assert _catalog_pins_for_revision("f" * 40) is None


# ── AC-02: the replays ────────────────────────────────────────────────────────


def test_95015fcb_overwrites_no_consumed_catalog_of_acbd296b():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    at_prior = _semantics_blobs(_PRIOR_GIT_OBJECTS, _PRIOR)
    assert {name: at_prior[name] for name in _CANONICAL_CATALOG_PINS} == {
        name: at_pin[name] for name in _CANONICAL_CATALOG_PINS
    }


def test_acbd296b_replays_with_no_override_and_no_replay_files():
    assert _HISTORICAL_REPLAY_CATALOG_PINS[_PRIOR] == {}
    assert _catalog_pins_for_revision(_PRIOR) == _CANONICAL_CATALOG_PINS
    assert not _ACBD_REPLAY.exists()


def test_a_lock_coherent_at_acbd296b_resolves_as_a_historical_replay_not_current():
    lock = yaml.safe_load(Path("semantics.lock.yaml").read_text())
    for source in lock["authority"]["current_global_sources"].values():
        if "source_revision" in source:
            source["source_revision"] = _PRIOR
    assert _lock_source_revision(lock) == _PRIOR != _CANONICAL_AUTHORITY_REVISION
    for name in _CANONICAL_CATALOG_PINS:
        assert _pinned_catalog(lock, Path("."), name) is not None, name


def test_the_dcd9d009_replay_holds_exactly_the_catalogs_differing_from_the_new_pin():
    at_pin = _semantics_blobs(_CANONICAL_GIT_OBJECTS, _PIN)
    overrides = _HISTORICAL_REPLAY_CATALOG_PINS[_REPLAY]
    differing = {
        name
        for name in _CANONICAL_CATALOG_PINS
        if name in overrides and overrides[name][1] != at_pin[name]
    }
    assert {p.name for p in _DCD9_REPLAY.iterdir() if p.is_file()} == set(overrides)
    assert set(overrides) == differing
    for name, (_, blob_sha, semantic_digest) in overrides.items():
        raw = (_DCD9_REPLAY / name).read_bytes()
        assert _git_blob_sha(raw) == blob_sha, name
        assert digest(load_document_bytes(name, raw).document) == semantic_digest, name
    assert _catalog_pins_for_revision(_REPLAY) == {
        **_CANONICAL_CATALOG_PINS,
        **overrides,
    }
