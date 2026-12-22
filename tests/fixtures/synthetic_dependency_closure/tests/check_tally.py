"""Product-owned validation source; never part of the shipped package."""

from synthetic_tally.api import tally


def check() -> None:
    assert tally({"entries": [1]})["total"] == 1
