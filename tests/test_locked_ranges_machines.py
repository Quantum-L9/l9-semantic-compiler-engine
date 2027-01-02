"""A lock holds what the product declares on every machine the image can run on (LOCK-RANGE, F303-1 and F303-2).

Each lock above the first test is one that uv 0.13.8 wrote, with the product's own entry as it stood. The other
packages are cut down to what is read of them: the name, the version and the extras. The locks inside a test are
written by hand, for what uv does not write.
"""

from __future__ import annotations

import pytest

from l9_semantic_compiler.passes.locked_ranges import applies, range_problems

OUTSIDE = "the locked version is outside the declared range"
NOT_EVERYWHERE = "not every machine would install it"
NO_STANDARD = "it was made without the extra standard"


def _lock(own: str, *held: str, head: str = "") -> bytes:
    """*own* is the product's entry after its source. Each of *held* is a name, a version and the extras it has."""
    text = f'version = 1\nrequires-python = ">=3.12"\n{head}\n'
    text += (
        '[[package]]\nname = "node"\nversion = "0.1.0"\nsource = { virtual = "." }\n'
    )
    text += own
    for package in held:
        name, version, *extras = package.split()
        text += f'\n[[package]]\nname = "{name}"\nversion = "{version}"\n'
        text += 'source = { registry = "https://pypi.org/simple" }\n'
        if extras:
            text += "\n[package.optional-dependencies]\n"
            text += "".join(f'{e} = [{{ name = "httptools" }}]\n' for e in extras)
    return text.encode()


PYPI = 'source = { registry = "https://pypi.org/simple" }'
NUMPY = ("numpy 1.26.4", "numpy 2.6.0")
UVICORN = "uvicorn 0.58.0 standard"

# numpy<2 on aarch64, numpy>=2 elsewhere
TWO_MACHINES = _lock(
    f"""dependencies = [
    {{ name = "numpy", version = "1.26.4", {PYPI}, marker = "platform_machine == 'aarch64'" }},
    {{ name = "numpy", version = "2.6.0", {PYPI}, marker = "platform_machine != 'aarch64'" }},
]

[package.metadata]
requires-dist = [
    {{ name = "numpy", marker = "platform_machine != 'aarch64'", specifier = ">=2" }},
    {{ name = "numpy", marker = "platform_machine == 'aarch64'", specifier = "<2" }},
]
""",
    *NUMPY,
)
# The same for two machines, with ``environments`` of uv naming just these. uv turns the first marker round.
NAMED_MACHINES = _lock(
    f"""dependencies = [
    {{ name = "numpy", version = "1.26.4", {PYPI}, marker = "platform_machine != 'x86_64'" }},
    {{ name = "numpy", version = "2.6.0", {PYPI}, marker = "platform_machine == 'x86_64'" }},
]

[package.metadata]
requires-dist = [
    {{ name = "numpy", marker = "platform_machine == 'aarch64'", specifier = "<2" }},
    {{ name = "numpy", marker = "platform_machine == 'x86_64'", specifier = ">=2" }},
]
""",
    *NUMPY,
    head="supported-markers = [\n    \"platform_machine == 'aarch64'\",\n    \"platform_machine == 'x86_64'\",\n]\n",
)
# numpy, and two extras of the product that exclude each other: a = numpy<2, b = numpy>=2
CONFLICT = _lock(
    f"""dependencies = [
    {{ name = "numpy", version = "1.26.4", {PYPI}, marker = "extra == 'extra-4-node-a'" }},
    {{ name = "numpy", version = "2.6.0", {PYPI}, marker = "extra != 'extra-4-node-a' or extra == 'extra-4-node-b'" }},
]

[package.optional-dependencies]
a = [
    {{ name = "numpy", version = "1.26.4", {PYPI} }},
]
b = [
    {{ name = "numpy", version = "2.6.0", {PYPI} }},
]

[package.metadata]
requires-dist = [
    {{ name = "numpy" }},
    {{ name = "numpy", marker = "extra == 'a'", specifier = "<2" }},
    {{ name = "numpy", marker = "extra == 'b'", specifier = ">=2" }},
]
provides-extras = ["a", "b"]
""",
    *NUMPY,
)
ONE_MACHINE = _lock(
    """dependencies = [
    { name = "click", marker = "platform_machine == 'aarch64'" },
]

[package.metadata]
requires-dist = [{ name = "click", marker = "platform_machine == 'aarch64'" }]
""",
    "click 8.5.1",
)
# uvicorn, and uvicorn[standard] in the extra web of the product
IN_AN_EXTRA = _lock(
    """dependencies = [
    { name = "uvicorn" },
]

[package.optional-dependencies]
web = [
    { name = "uvicorn", extra = ["standard"] },
]

[package.metadata]
requires-dist = [
    { name = "uvicorn" },
    { name = "uvicorn", extras = ["standard"], marker = "extra == 'web'" },
]
provides-extras = ["web"]
""",
    UVICORN,
)


def _extra_on(marker: str) -> bytes:
    """uvicorn, and uvicorn[standard] under *marker*"""
    return _lock(
        f"""dependencies = [
    {{ name = "uvicorn" }},
    {{ name = "uvicorn", extra = ["standard"], marker = "{marker}" }},
]

[package.metadata]
requires-dist = [
    {{ name = "uvicorn" }},
    {{ name = "uvicorn", extras = ["standard"], marker = "{marker}" }},
]
""",
        UVICORN,
    )


ON_ARM = _extra_on("platform_machine == 'aarch64'")
# click, and on aarch64 an extra that click does not have
ABSENT_EXTRA = _lock(
    """dependencies = [
    { name = "click" },
    { name = "click", marker = "platform_machine == 'aarch64'" },
]

[package.metadata]
requires-dist = [
    { name = "click" },
    { name = "click", extras = ["nope"], marker = "platform_machine == 'aarch64'" },
]
""",
    "click 8.5.1",
)
VARIOUS = _lock(
    """dependencies = [
    { name = "click", marker = "platform_machine in 'x86_64 amd64'" },
    { name = "h11", marker = "python_full_version < '3.14'" },
    { name = "idna", marker = "python_full_version > '3.12.4' and python_full_version < '3.12.8'" },
    { name = "six", marker = "'azure' in platform_release" },
]

[package.metadata]
requires-dist = [
    { name = "click", marker = "platform_machine in 'x86_64 amd64'" },
    { name = "h11", marker = "python_full_version >= '3.12' and python_full_version < '3.14'" },
    { name = "idna", marker = "python_full_version > '3.12.4' and python_full_version < '3.12.8'" },
    { name = "six", marker = "'azure' in platform_release" },
]
""",
    *("click 8.5.1", "h11 0.16.0", "idna 3.10", "six 1.17.0"),
)


def _told(lock: bytes, *declared: str, extras: tuple[str, ...] = ()) -> list[str]:
    found = range_problems(
        lock,
        distribution_name="node",
        extras=extras,
        requirements=declared,
        python=(3, 12),
    )
    return [p.reason for p in found]


ARM, NOT_ARM = "platform_machine == 'aarch64'", "platform_machine != 'aarch64'"


@pytest.mark.parametrize(
    ("lock", "declared", "extras"),
    [
        (TWO_MACHINES, [f"numpy<2 ; {ARM}", f"numpy>=2 ; {NOT_ARM}"], ()),
        (TWO_MACHINES, ["numpy"], ()),
        (TWO_MACHINES, ["numpy>=1.26"], ()),
        (
            NAMED_MACHINES,
            [f"numpy<2 ; {ARM}", "numpy>=2 ; platform_machine == 'x86_64'"],
            (),
        ),
        # aarch64 is the only other machine the lock was made for.
        (NAMED_MACHINES, ["numpy<2 ; platform_machine != 'x86_64'"], ()),
        (CONFLICT, ["numpy"], ()),
        (CONFLICT, ["numpy", "numpy<2"], ("a",)),
        (CONFLICT, ["numpy", "numpy>=2"], ("b",)),
        (ONE_MACHINE, [f"click ; {ARM}"], ()),
        (IN_AN_EXTRA, ["uvicorn"], ()),
        (IN_AN_EXTRA, ["uvicorn", "uvicorn[standard]"], ("web",)),
        (ON_ARM, ["uvicorn", f"uvicorn[standard] ; {ARM}"], ()),
        (ABSENT_EXTRA, ["click", f"click[nope] ; {ARM}"], ()),
        (
            VARIOUS,
            [
                "click ; platform_machine in 'x86_64 amd64'",
                "click ; platform_machine in 'amd64 x86_64'",
                "click ; platform_machine == 'amd64'",
                "h11 ; python_version in '3.12 3.13'",
                "h11 ; python_version in '3.10 3.11'",
                "idna ; python_full_version > '3.12.4' and python_full_version < '3.12.8'",
                "six ; 'azure' in platform_release",
                # Without an entry, as uv leaves it out.
                "attrs ; python_version in '3.10 3.11'",
            ],
            (),
        ),
    ],
)
def test_a_lock_that_was_made_for_the_declaration_is_taken(lock, declared, extras):
    assert _told(lock, *declared, extras=extras) == []


@pytest.mark.parametrize(
    ("lock", "declared", "reason"),
    [
        (TWO_MACHINES, "numpy>=2", OUTSIDE),
        (TWO_MACHINES, "numpy<2", OUTSIDE),
        # Each machine gets one of the two, and this is the one of the other.
        (TWO_MACHINES, f"numpy>=2 ; {ARM}", "cannot be decided"),
        (NAMED_MACHINES, "numpy>=2", OUTSIDE),
        (CONFLICT, "numpy<2", OUTSIDE),
        (ONE_MACHINE, "click", NOT_EVERYWHERE),
        (ONE_MACHINE, "click>=8", NOT_EVERYWHERE),
        (VARIOUS, "click ; platform_machine in 'amd64 arm64'", NOT_EVERYWHERE),
        (VARIOUS, "six", NOT_EVERYWHERE),
        (VARIOUS, "idna ; python_full_version >= '3.12.4'", NOT_EVERYWHERE),
        (VARIOUS, "idna ; python_full_version <= '3.12.8'", NOT_EVERYWHERE),
    ],
)
def test_a_requirement_holds_on_every_machine_it_applies_to(lock, declared, reason):
    (told,) = _told(lock, declared)
    assert reason in told


@pytest.mark.parametrize(
    ("lock", "declared"),
    [
        (IN_AN_EXTRA, "uvicorn[standard]"),
        (_extra_on("sys_platform == 'win32'"), "uvicorn[standard]"),
        (ON_ARM, "uvicorn[standard]"),
        (ON_ARM, f"uvicorn[standard] ; {NOT_ARM}"),
    ],
)
def test_an_extra_counts_only_where_it_is_installed(lock, declared):
    assert _told(lock, declared) == [NO_STANDARD]


def test_an_extra_recorded_for_one_machine_is_missing_on_the_others():
    assert _told(ABSENT_EXTRA, "click[nope]") == ["it was made without the extra nope"]


def test_an_extra_the_distribution_has_is_in_the_edge():
    """A lock put together from two: the record is the new one and the edge the old one."""
    lock = _lock(
        'dependencies = [{ name = "uvicorn" }]\n\n[package.metadata]\n'
        'requires-dist = [{ name = "uvicorn", extras = ["standard"] }]\n',
        UVICORN,
    )
    assert _told(lock, "uvicorn[standard]") == [NO_STANDARD]


def test_a_lock_for_other_systems_only_holds_nothing():
    lock = _lock(
        'dependencies = [{ name = "click" }]\n',
        "click 8.5.1",
        head="supported-markers = [\"sys_platform == 'win32'\"]\n",
    )
    assert _told(lock, "click") == ["the image would not install it"]


def test_an_entry_whose_marker_is_not_readable_is_refused():
    lock = _lock(
        'dependencies = [{ name = "click", marker = "nonsense" }]\n', "click 8.5.1"
    )
    assert _told(lock, "click") == [
        "the marker of its entry in the lock is not readable"
    ]


def test_every_version_that_one_machine_gets_has_to_fit():
    lock = _lock(
        f"""dependencies = [
    {{ name = "numpy", version = "1.26.4", marker = "{ARM}" }},
    {{ name = "numpy", version = "2.6.0" }},
]
""",
        *NUMPY,
    )
    assert _told(lock, f"numpy<2 ; {ARM}") != []


def test_an_extra_that_only_the_version_of_another_machine_has_is_taken():
    lock = _lock(
        f"""dependencies = [
    {{ name = "uvicorn", version = "0.1.0", marker = "{ARM}" }},
    {{ name = "uvicorn", version = "0.58.0", extra = ["standard"], marker = "{NOT_ARM}" }},
]

[package.metadata]
requires-dist = [{{ name = "uvicorn", extras = ["standard"] }}]
""",
        *("uvicorn 0.1.0", UVICORN),
    )
    assert _told(lock, "uvicorn[standard]") == []


def test_an_unreadable_name_of_a_system_takes_no_machine_away():
    lock = _lock(
        'dependencies = [{ name = "click" }]\n',
        "click 8.5.1",
        head='supported-markers = ["nonsense"]\n',
    )
    assert _told(lock, "click") == []
    assert _told(lock, "click>=9") == [OUTSIDE]


def test_the_first_patch_release_is_not_every_one():
    assert applies("python_full_version > '3.12'", (3, 12)) is None
    assert applies("python_full_version >= '3.12'", (3, 12)) is True
