"""What the compiler says to compositions it does not refuse, printed and never judged. Not a test.

    python tests/composition_observations.py [WORK]

Each case is one row of docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/COMPOSITION-CENSUS.md that names a
defect or a limit. The products are the synthetic layers of ``tests/synthetic_layers.py``; WORK is an empty
folder for them (default: a temporary one). A correction turns the row into a refusal and gets a test then.
"""

from __future__ import annotations

import contextlib
import io
import shutil
import sys
import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import synthetic_layers as sl
import yaml
from test_product import _canonical_authority_store

from l9_semantic_compiler.cli import main
from l9_semantic_compiler.engine.canonical import digest, digest_bytes

ALPHA = sl.Layer("alpha", own=1, limit=30)
BETA = sl.Layer("beta", own=10, limit=15, upstream=(ALPHA,))
# Offers alpha's capability under alpha's contract.
RIVAL = sl.Layer("rival", own=5, limit=30, offers="alpha")
# Ships under alpha's import name.
NAMESAKE = sl.Layer("namesake", own=7, limit=30, module="layer_alpha")


class Observer:
    def __init__(self, base: Path) -> None:
        self.base = base
        self.count = 0
        self.authority = _canonical_authority_store(base / "authority")

    def fresh(self, name: str) -> Path:
        self.count += 1
        return self.base / f"{self.count}-{name}"

    def write(self, layer: sl.Layer, **edits: Any) -> sdp.Product:
        with contextlib.redirect_stdout(io.StringIO()):
            return sl.write(layer, self.fresh(layer.name), self.authority, **edits)

    def run(
        self, command: str, product: sdp.Product, *given: Path
    ) -> tuple[int, dict[str, Any], Path]:
        out, printed = self.fresh(command), io.StringIO()
        with contextlib.redirect_stdout(printed):
            code = main(sl.arguments(command, product, self.authority, out, given))
        return code, yaml.safe_load(printed.getvalue()), out

    def package(self, layer: sl.Layer, *given: Path) -> Path:
        code, report, out = self.run("package-build", self.write(layer), *given)
        assert code == 0, report
        return out / "package"

    def say(self, case: str, product: sdp.Product, *given: Path) -> None:
        print(f"\n{case}")
        for command in ("package-build", "birth-closure"):
            code, report, _ = self.run(command, product, *given)
            told = report.get("diagnostics") or {}
            why = [r["code"] for r in told.get("refusals") or []] or told.get("problem")
            providers = {
                e["capability_ref"].rpartition("/")[2]: e["provided_by"]
                for e in report.get("required_capabilities") or []
            }
            print(f"  {command}: exit {code}, {report['status']}, {why or providers}")


def _sealed_again(package: Path) -> None:
    """Changes alpha's rule in its generated module and writes every digest over it again."""
    module = package / "src/layer_alpha/behavior_alpha.py"
    module.write_text(module.read_text().replace("+ 1", "+ 7"))
    path = package / "evidence/artifact-manifest.yaml"
    manifest = yaml.safe_load(path.read_text())
    emission = manifest["emission"]
    for entry in emission["artifacts"]:
        if entry["path"].endswith("behavior_alpha.py"):
            entry["digest"] = digest_bytes(module.read_bytes())
    del emission["record_digest"]
    emission["record_digest"] = digest(emission)
    path.write_text(yaml.safe_dump(manifest, sort_keys=True, allow_unicode=True))
    path = package / "evidence/compilation-receipt.yaml"
    receipt = yaml.safe_load(path.read_text())
    receipt["output"]["digest"] = digest(manifest)
    del receipt["receipt_digest"]
    receipt["receipt_digest"] = digest(receipt)
    path.write_text(yaml.safe_dump(receipt, sort_keys=True, allow_unicode=True))


def observe(base: Path) -> None:
    seen = Observer(base)
    alpha = seen.package(ALPHA)
    beta = seen.write(BETA)

    def one_need(topology: dict[str, Any]) -> None:
        del topology["capabilities"]["requires"][1]

    rivals = seen.write(replace(BETA, carried=(RIVAL,)), topology=one_need)
    seen.say(
        "OBS-1 two products provide one contract; beta's code calls example/alpha",
        rivals,
        alpha,
        seen.package(RIVAL),
    )
    seen.say(
        "OBS-2 two consumed packages are both imported as layer_alpha",
        seen.write(replace(BETA, carried=(NAMESAKE,))),
        alpha,
        seen.package(NAMESAKE),
    )

    gamma = sl.Layer("gamma", own=100, limit=40, upstream=(BETA,), carried=(ALPHA,))
    over_alpha = seen.run("package-build", beta, alpha)[2] / "package"
    louder = seen.package(replace(ALPHA, own=3))
    seen.say(
        "OBS-3 beta was built against another alpha than the one given beside it",
        seen.write(gamma),
        over_alpha,
        louder,
    )
    seen.say(
        "OBS-4 the package gamma calls is not given at all",
        seen.write(gamma),
        alpha,
    )

    service = seen.fresh("service")
    with contextlib.redirect_stdout(io.StringIO()):
        shs.write_service(service, seen.authority)
    built = seen.run("package-build", sdp.Product(service, "", "example/o", None))[2]

    def needs_service(topology: dict[str, Any]) -> None:
        topology["relationships"]["products"].append(
            {"product_ref": shs.PRODUCT, "relation": "compose"}
        )
        topology["capabilities"]["requires"].append(
            {"capability_ref": shs.CAPABILITY, "contract_refs": [shs.ORDER]}
        )

    seen.say(
        "OBS-5 a dependency consumes the package of a service",
        seen.write(
            BETA,
            topology=needs_service,
            repository=lambda r: r["packaging"]["runtime_dependencies"].append(
                "example-order-service==0.3.0"
            ),
        ),
        alpha,
        built / "package",
    )

    forged = seen.fresh("forged")
    shutil.copytree(alpha, forged)
    _sealed_again(forged)
    seen.say(
        "OBS-6 alpha's generated rule was edited and every digest written again",
        beta,
        forged,
    )


if __name__ == "__main__":
    if len(sys.argv) > 1:
        observe(Path(sys.argv[1]).resolve())
    else:
        with tempfile.TemporaryDirectory() as folder:
            observe(Path(folder))
