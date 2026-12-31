"""Suite-wide interpreter settings: no test run writes bytecode, and each YAML text is parsed once.

Some tests import Python from a directory that another test compares file by file: a
carried fixture directory, or a generated node whose manifest attests every entry. An
import there would leave a ``__pycache__`` behind and fail the comparison, so the result
would depend on whether the caller's environment sets PYTHONDONTWRITEBYTECODE. Core's
release engine does not set it. Set here, before collection imports any test module, for
this process and for the interpreters the tests start.

The shared parse is in ``shared_yaml.py``, with what it leaves to the parser.
"""

import os
import sys

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

import shared_yaml  # noqa: E402
import yaml  # noqa: E402

if os.environ.get("L9_TEST_SHARED_YAML", "1") != "0":
    yaml.safe_load = shared_yaml.shared_safe_load
