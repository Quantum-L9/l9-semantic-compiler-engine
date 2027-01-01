from __future__ import annotations

import hashlib
import json
import os
import tempfile
from dataclasses import asdict, is_dataclass
from datetime import date
from pathlib import Path
from typing import Any

from .errors import UnquotedDate


def normalize(value: Any) -> Any:
    if is_dataclass(value):
        if isinstance(value, type):
            # asdict() raises exactly this for a dataclass type; stated here so
            # the instance branch below is proven to receive an instance.
            raise TypeError("asdict() should be called on dataclass instances")
        return normalize(asdict(value))
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return {"$bytes_hex": value.hex()}
    if isinstance(value, dict):
        return {
            str(k): normalize(value[k]) for k in sorted(value, key=lambda x: str(x))
        }
    if isinstance(value, list):
        return [normalize(v) for v in value]
    if isinstance(value, tuple):
        return [normalize(v) for v in value]
    return value


def canonical_json(value: Any) -> bytes:
    normal = normalize(value)
    try:
        text = json.dumps(
            normal, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
    except TypeError:
        if dates := date_places(normal):
            raise UnquotedDate(dates) from None
        raise
    return text.encode("utf-8")


def date_places(value: Any, at: str = "") -> dict[str, str]:
    """Every date in *value*, by its place. A ``datetime`` is a date too."""
    if isinstance(value, date):
        return {at: str(value)}
    found: dict[str, str] = {}
    if isinstance(value, dict):
        for key, item in value.items():
            found |= date_places(item, f"{at}.{key}" if at else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found |= date_places(item, f"{at}[{index}]")
    return found


def digest(value: Any) -> str:
    return "sha256:" + hashlib.sha256(canonical_json(value)).hexdigest()


def digest_bytes(value: bytes) -> str:
    return "sha256:" + hashlib.sha256(value).hexdigest()


def _fsync_directory(path: Path) -> None:
    flags = getattr(os, "O_DIRECTORY", 0) | os.O_RDONLY
    fd = os.open(path, flags)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def atomic_write_immutable_bytes(path: str | Path, data: bytes) -> bool:
    """Atomically publish immutable bytes at *path*.

    Returns True when this call creates the path and False when identical bytes
    already exist. A conflicting existing path raises FileExistsError. The final
    name is created only after the temporary inode has been fully written and
    fsynced, so an interrupted publication cannot expose a partial target file.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        if target.read_bytes() == data:
            return False
        raise FileExistsError(f"immutable content collision: {target}")

    fd, raw_temp = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temp = Path(raw_temp)
    try:
        with os.fdopen(fd, "wb", closefd=True) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(temp, target)
        except FileExistsError:
            if target.read_bytes() == data:
                return False
            raise FileExistsError(f"immutable content collision: {target}")
        _fsync_directory(target.parent)
        return True
    finally:
        temp.unlink(missing_ok=True)


def atomic_write_immutable_text(
    path: str | Path, text: str, *, encoding: str = "utf-8"
) -> bool:
    return atomic_write_immutable_bytes(path, text.encode(encoding))


def atomic_write_if_changed_bytes(path: str | Path, data: bytes) -> bool:
    """Atomically replace *path* only when its bytes change.

    Returns True when the target changed and False for byte-identical content.
    A fully written, fsynced temporary file is atomically renamed over the
    target, so readers never observe a partially written generated artifact.
    """
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.read_bytes() == data:
        return False
    fd, raw_temp = tempfile.mkstemp(
        prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
    )
    temp = Path(raw_temp)
    try:
        with os.fdopen(fd, "wb", closefd=True) as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, target)
        _fsync_directory(target.parent)
        return True
    finally:
        temp.unlink(missing_ok=True)


def atomic_write_if_changed_text(
    path: str | Path, text: str, *, encoding: str = "utf-8"
) -> bool:
    return atomic_write_if_changed_bytes(path, text.encode(encoding))
