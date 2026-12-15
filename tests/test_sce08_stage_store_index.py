"""SCE-08 (CONSTELLATION-ADVANCE): the stage checkpoint store's lookup cost is O(lookups).

SCE-07 measured warm staged reuse at about 3.3x slower than cold recompute: ``candidates_for`` and
``attempt_chain`` called ``load_all`` on every lookup, so a reusing session re-read and re-verified
every stored object once per reused stage. The store now (``engine/stages.py``):

* verifies an object on its first read in a session and memoizes it by file state
  (mtime_ns, ctime_ns, size, inode), so an object rewritten later is verified again, even
  in place, at the same length, with its mtime restored;
* keeps an immutable lookup index, ``index/<compilation key>/<stage ref digest>/<checkpoint>``,
  written after each object, so a lookup verifies only the matching stage's objects;
* falls back to the memoized full scan for a store that is not fully indexed (written before
  SCE-08, or interrupted between an object and its marker).

Witnesses on two non-State fixtures: the A3 example spec (light) and a generated spec whose body
carries real stage work (heavy).
* Positive: warm reuse is faster than cold (median of 5) and reuses all 8 reusable stages; a warm
  session never reads another compilation's objects and verifies each object at most once; a
  legacy store still reuses.
* Negative: a tampered object is refused, including one rewritten after its first read in the
  same session; a deleted object is not consumed (its stage is recomputed, as before the index);
  stale evidence is not consumed; and there is no reuse across specs.
"""

from __future__ import annotations

import os
import shutil
import statistics
import time
from pathlib import Path

import pytest
import yaml

from l9_semantic_compiler.engine.compiler import CompilationRequest, SemanticCompiler
from l9_semantic_compiler.engine.errors import InternalFailure
from l9_semantic_compiler.engine.loader import load_document
from l9_semantic_compiler.engine.registry import SemanticRegistry
from l9_semantic_compiler.engine.stages import REUSABLE_STAGE_REFS, StageCheckpointStore

LIGHT_SPEC = "examples/semantic-spec.yaml"
HEAVY_ITEMS = 150  # the evidence record's heavy fixture uses this same size


def _heavy_spec(directory: Path) -> Path:
    """A semantic spec whose body is large enough that P3-P10 do real work."""
    path = directory / "heavy-spec.yaml"
    if not path.exists():
        directory.mkdir(parents=True, exist_ok=True)
        body = {
            "items": {
                f"k{i:04d}": {
                    "name": f"item-{i}",
                    "values": list(range(i % 17, i % 17 + 12)),
                    "flags": {"enabled": i % 2 == 0, "weight": i * 3},
                }
                for i in range(HEAVY_ITEMS)
            }
        }
        document = {
            "schema": "l9.semantic-spec/v1",
            "id": "l9.example/heavy",
            "revision": "l9.revision/heavy-1",
            "body": body,
            "dimensions": {},
            "semantic_inputs": [],
        }
        path.write_text(yaml.safe_dump(document, sort_keys=True))
    return path


@pytest.fixture(params=["light", "heavy"])
def spec(request, tmp_path_factory) -> str:
    if request.param == "light":
        return LIGHT_SPEC
    return str(_heavy_spec(tmp_path_factory.mktemp("sce08-heavy")))


def _request(
    spec_path: str, out: Path, *, store: Path, mode: str
) -> CompilationRequest:
    loaded = load_document(spec_path)
    return CompilationRequest(
        spec_path,
        loaded.document["id"],
        loaded.document["revision"],
        loaded.digest,
        {
            "ref": "l9.compilation/example@1",
            "revision": "version:1",
            "digest": "sha256:" + "a" * 64,
        },
        [
            {
                "id": "a",
                "path": "a.yaml",
                "target_ir_contract": "l9.target-ir/yaml@1",
                "binding_chain": ["yaml/v1"],
            },
            {
                "id": "b",
                "path": "b.json",
                "target_ir_contract": "l9.target-ir/json@1",
                "binding_chain": ["json/v1"],
            },
        ],
        True,
        [],
        "STRUCTURAL",
        str(out),
        None,
        None,
        {"enabled": True, "mode": mode, "store_root": str(store)},
    )


def _compile(spec_path: str, out: Path, store: Path, mode: str, **kwargs):
    return SemanticCompiler(**kwargs).compile(
        _request(spec_path, out, store=store, mode=mode), registry=SemanticRegistry()
    )


def _reused(result) -> set[str]:
    return set(result.provenance["recovery"]["reused_stage_refs"])


def _reusable_object(store: Path, compilation_key: str | None = None) -> Path:
    for path in sorted((store / "objects").glob("*.yaml")):
        document = yaml.safe_load(path.read_text())
        if document.get("reusable") and (
            compilation_key is None
            or document.get("compilation_key") == compilation_key
        ):
            return path
    raise AssertionError("no reusable checkpoint in the store")


def _tamper(path: Path) -> None:
    document = yaml.safe_load(path.read_text())
    document["output_payload"] = {"tampered": True}
    path.write_text(yaml.safe_dump(document, sort_keys=True))


class _VerifyCounter:
    """Records every object the store parses and verifies (the expensive step)."""

    def __init__(self, monkeypatch):
        self.paths: list[Path] = []
        original = StageCheckpointStore._verify_object
        counter = self

        def counted(store_self, path):
            counter.paths.append(Path(path))
            return original(store_self, path)

        monkeypatch.setattr(StageCheckpointStore, "_verify_object", counted)


# --- positive -----------------------------------------------------------------------------------


def test_warm_reuse_is_faster_than_cold_median_of_five(spec, tmp_path):
    _compile(spec, tmp_path / "warmup-out", tmp_path / "warmup-store", "record_only")
    cold, warm = [], []
    for i in range(5):
        store, out = tmp_path / f"store-{i}", tmp_path / f"out-{i}"
        start = time.perf_counter()
        first = _compile(spec, out, store, "record_only")
        cold.append(time.perf_counter() - start)
        start = time.perf_counter()
        second = _compile(spec, out, store, "reuse")
        warm.append(time.perf_counter() - start)
        assert _reused(first) == set()
        assert _reused(second) == REUSABLE_STAGE_REFS
    assert statistics.median(warm) < statistics.median(cold), {
        "cold": cold,
        "warm": warm,
    }


def test_warm_session_reads_only_its_own_compilation_and_each_object_once(
    tmp_path, monkeypatch
):
    store = tmp_path / "store"
    heavy = str(_heavy_spec(tmp_path / "heavy"))
    _compile(heavy, tmp_path / "out-heavy", store, "record_only")
    other_objects = {p.name for p in (store / "objects").glob("*.yaml")}
    _compile(LIGHT_SPEC, tmp_path / "out-light", store, "record_only")

    counter = _VerifyCounter(monkeypatch)
    warm = _compile(LIGHT_SPEC, tmp_path / "out-light", store, "reuse")

    assert _reused(warm) == REUSABLE_STAGE_REFS
    names = [p.name for p in counter.paths]
    assert not set(names) & other_objects, (
        "a lookup read another compilation's checkpoints"
    )
    assert len(names) == len(set(names)), "an unchanged object was verified twice"


def test_a_store_written_before_the_index_still_reuses(spec, tmp_path):
    store, out = tmp_path / "store", tmp_path / "out"
    _compile(spec, out, store, "record_only")
    shutil.rmtree(store / "index")  # a pre-SCE-08 store: objects, no markers
    warm = _compile(spec, out, store, "reuse")
    assert _reused(warm) == REUSABLE_STAGE_REFS


# --- negative -----------------------------------------------------------------------------------


def test_tampered_object_is_refused(spec, tmp_path):
    store, out = tmp_path / "store", tmp_path / "out"
    _compile(spec, out, store, "record_only")
    _tamper(_reusable_object(store))
    with pytest.raises(InternalFailure, match="checkpoint"):
        _compile(spec, out, store, "reuse")


def test_object_rewritten_after_its_first_read_is_verified_again_and_refused(tmp_path):
    store, out = tmp_path / "store", tmp_path / "out"
    first = _compile(LIGHT_SPEC, out, store, "record_only")
    key = first.provenance["recovery"]["compilation_key"]
    reader = StageCheckpointStore(store)
    assert reader.candidates_for(key)  # first read: verified and memoized
    path = _reusable_object(store, key)
    _tamper(path)
    with pytest.raises(InternalFailure, match="checkpoint"):
        reader.candidates_for(key)
    with pytest.raises(InternalFailure, match="checkpoint"):
        reader.candidates_for(key)  # a refusal is not memoized


def test_same_length_rewrite_with_restored_mtime_is_verified_again_and_refused(
    tmp_path,
):
    # Codex review on #207: (mtime_ns, size, inode) alone misses an in-place, same-length
    # rewrite whose mtime is restored with os.utime; ctime cannot be restored, so it is keyed.
    store, out = tmp_path / "store", tmp_path / "out"
    first = _compile(LIGHT_SPEC, out, store, "record_only")
    key = first.provenance["recovery"]["compilation_key"]
    reader = StageCheckpointStore(store)
    assert reader.candidates_for(key)  # verified and memoized
    path = _reusable_object(store, key)
    before = path.stat()
    raw = path.read_bytes()
    marker = b"output_digest: sha256:"
    at = raw.index(marker) + len(marker)
    flipped = b"0" if raw[at : at + 1] != b"0" else b"1"
    time.sleep(0.01)  # let the clock that stamps ctime move
    with path.open("r+b") as handle:  # in place: same inode, same length
        handle.seek(at)
        handle.write(flipped)
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns))
    after = path.stat()
    assert (after.st_mtime_ns, after.st_size, after.st_ino) == (
        before.st_mtime_ns,
        before.st_size,
        before.st_ino,
    )
    with pytest.raises(InternalFailure, match="checkpoint"):
        reader.candidates_for(key)


def test_a_deleted_object_named_by_the_index_is_not_consumed(tmp_path):
    # Behaviour kept from before the index: a missing checkpoint is absent, never consumed,
    # and its stage is recomputed (A3 6c); the index does not resurrect or fabricate it.
    store, out = tmp_path / "store", tmp_path / "out"
    first = _compile(LIGHT_SPEC, out, store, "record_only")
    key = first.provenance["recovery"]["compilation_key"]
    deleted = _reusable_object(store, key)
    deleted_stage = yaml.safe_load(deleted.read_text())["stage_ref"]
    deleted.unlink()
    assert all(
        x["stage_ref"] != deleted_stage
        or x["checkpoint_digest"].split(":")[1] != deleted.stem
        for x in StageCheckpointStore(store).candidates_for(key)
    )
    successor = _compile(LIGHT_SPEC, out, store, "reuse")
    assert deleted_stage not in _reused(successor)


def test_stale_evidence_is_not_consumed(spec, tmp_path):
    store, out = tmp_path / "store", tmp_path / "out"
    _compile(spec, out, store, "record_only")
    successor = _compile(
        spec,
        out,
        store,
        "reuse",
        authority_revision="assumed-admitted-semantic-compiler-foundation@2",
    )
    assert _reused(successor) == set()


def test_no_reuse_across_specs(tmp_path):
    store = tmp_path / "store"
    heavy = str(_heavy_spec(tmp_path / "heavy"))
    _compile(LIGHT_SPEC, tmp_path / "out-light", store, "record_only")
    other = _compile(heavy, tmp_path / "out-heavy", store, "reuse")
    assert _reused(other) == set()
    # and the heavy spec's own evidence is then reusable by the heavy spec alone
    again = _compile(heavy, tmp_path / "out-heavy", store, "reuse")
    assert _reused(again) == REUSABLE_STAGE_REFS
