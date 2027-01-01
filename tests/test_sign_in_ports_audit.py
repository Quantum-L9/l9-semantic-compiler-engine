"""Audit of SERVICE-SIGNIN-PORT (docs/adr/0047): a value is named only when it is determined."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import synthetic_http_service as shs
import synthetic_sign_in_service as sis
import test_sign_in_ports as said

from l9_semantic_compiler.passes import sign_in_ports as sip

store = said.store


DIGEST: dict[str, Any] = {
    "op": "digest",
    "canonicalization": "rfc8785",
    "encoding": "prefixed",
    "of": {"record": {"session": {"var": "input.session"}}},
}


def _asks_with_a_digest(document: dict[str, Any]) -> None:
    """The caller names a tenant, and the product looks for the digest of the session and not for the session."""
    sis.asks_by_tenant(document)
    (who,) = document["ports"][0]["operations"]
    (session,) = (p for p in who["parameters"] if p["name"] == "session")
    session["sort"] = "digest"
    arguments = document["steps"][0]["read"]["arguments"]
    arguments["session"] = {"var": "looked_for"}
    step = {"name": "looked_for", "sort": "digest", "value": DIGEST}
    document["steps"].insert(0, {"derive": step})


def test_a_derived_credential_does_not_make_the_tenant_the_credential(
    store: Path, tmp_path: Path
) -> None:
    """F302-1. Two arguments come from the request, one of them through a digest. The tenant is no credential."""
    source = shs.SOURCE.replace("*, session", "*, tenant_ref: str, session")
    root = shs.write_service(
        tmp_path / "s",
        store,
        edit_behavior=_asks_with_a_digest,
        source=source,
    )
    ((entry,), items, _) = said._said(root, store, tmp_path / "o")
    assert entry["realized_by"] == "product_source"
    assert entry["credential_parameter"] is None
    assert items == [
        {"reason": sip.NOT_ONE, **said.ACCESS, "field": "credential_parameter"}
    ]
