"""What a recorded package build saves its closure, printed and never judged. Not a test.

    python tests/stage_handover_measurements.py [ROUNDS]

Run from the repository root. For each synthetic product of ``tests/test_stage_handover.py``, and for the
dependency with 300 more modules of its own: how many times a file is opened and the median seconds (default: of
7 rounds), for the closure from source and the closure from the recorded package. The openings are counted with
Python's audit hook, in the product's source and everywhere. The seconds are of one machine and only compare
the two. The rows are in docs/campaigns/SCE-FULL-PRODUCT-REALIZATION-01/lanes/CORE-C7B3.md.
"""

from __future__ import annotations

import contextlib
import io
import statistics
import sys
import tempfile
import time
from dataclasses import replace
from pathlib import Path
from typing import Any

import synthetic_dependency_product as sdp
import synthetic_http_service as shs
import synthetic_layers as sl
from test_product import _canonical_authority_store
from test_stage_handover import ALPHA, BETA, Case

from l9_semantic_compiler.product import birth_closure, dependency_closure

_MORE = 300
_seconds: dict[str, float] = {}
_opened: list[str] | None = None


def _hook(event: str, args: tuple[Any, ...]) -> None:
    if event == "open" and _opened is not None and isinstance(args[0], str):
        if args[1] is None or "r" in str(args[1]):
            _opened.append(args[0])


def _timed(module: Any, name: str) -> None:
    """Add up the seconds of one stage under its name."""
    plain = getattr(module, name)

    def run(*args: Any, **kwargs: Any) -> Any:
        start = time.perf_counter()
        try:
            return plain(*args, **kwargs)
        finally:
            _seconds[name] = _seconds.get(name, 0.0) + time.perf_counter() - start

    setattr(module, name, run)


def _measure(
    case: Case, command: str, base: Path, rounds: int, *extra: Any
) -> dict[str, float]:
    global _opened
    root = str(case.product.root.resolve())
    totals, stages = [], []
    source = every = 0
    for index in range(rounds):
        _seconds.clear()
        _opened = []
        start = time.perf_counter()
        code, report, _ = case.run(command, base / str(index), *extra)
        totals.append(time.perf_counter() - start)
        assert code == 0, report
        source = sum(path.startswith(root) for path in _opened)
        every = len(_opened)
        _opened = None
        stages.append(sum(_seconds.values()))
    return {
        "source": source,
        "every": every,
        "total": statistics.median(totals),
        "stages": statistics.median(stages),
    }


def _products(base: Path, authority: Path) -> dict[str, Case]:
    def compiled(product: sdp.Product, out: Path) -> Path:
        code, report, _ = Case(product, authority).run("package-build", out)
        assert code == 0, report
        return out / "package"

    with contextlib.redirect_stdout(io.StringIO()):
        alpha = sl.write(ALPHA, base / "alpha", authority)
        wide = sl.write(ALPHA, base / "wide", authority)
        for index in range(_MORE):
            body = "".join(
                f"def f{n}(x: int) -> int:\n    return x + {n}\n\n\n" for n in range(40)
            )
            (wide.root / f"src/layer_alpha/own_{index}.py").write_text(body)
        beta = sl.write(BETA, base / "beta", authority)
        provider = shs.write_provider(base / "provider", authority)
        service = shs.write_conforming_service(base / "service", authority)
    below = compiled(alpha, base / "below")
    priced = compiled(sdp.Product(provider, "", shs.PROVIDER, None), base / "priced")
    order = sdp.Product(service, sdp.commit(service), "example/order-service", None)
    return {
        "dependency": Case(alpha, authority),
        f"dependency, {_MORE} more modules": Case(
            replace(wide, commit=sdp.commit(wide.root)), authority
        ),
        "composed dependency": Case(beta, authority, (below,)),
        "composed service": Case(order, authority, (priced,)),
    }


def main(rounds: int) -> None:
    sys.addaudithook(_hook)
    _timed(birth_closure, "compile_implementation")
    _timed(dependency_closure, "compile_package")
    _timed(birth_closure, "reuse_package_stage")
    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        authority = _canonical_authority_store(base / "authority")
        print(
            "| Product | Closure | Source opened | All opened | Stage, s | Command, s |"
        )
        print("|---|---|---|---|---|---|")
        for number, (name, case) in enumerate(_products(base, authority).items()):
            held = base / f"r{number}"
            kept = case.recorded(held)
            # The first run of a process imports and warms what every later one finds.
            _measure(case, "birth-closure", held / "warm", 1)
            for label, at, extra in (
                ("from source", held / "cold", ()),
                ("from the record", held / "given", ("--stage-store", kept.store)),
            ):
                m = _measure(case, "birth-closure", at, rounds, *extra)
                print(
                    f"| {name} | {label} | {m['source']:.0f} | {m['every']:.0f} "
                    f"| {m['stages']:.3f} | {m['total']:.2f} |"
                )
            plain = _measure(case, "package-build", held / "plain", rounds)
            told = _measure(
                case,
                "package-build",
                held / "told",
                rounds,
                "--stage-store",
                held / "s",
            )
            print(
                f"| {name} | package-build, plain and recording | {plain['source']:.0f}, "
                f"{told['source']:.0f} | {plain['every']:.0f}, {told['every']:.0f} | "
                f"| {plain['total']:.2f}, {told['total']:.2f} |"
            )


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 7)
