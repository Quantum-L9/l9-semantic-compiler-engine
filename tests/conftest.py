"""Suite-wide interpreter setting: no test run writes bytecode.

Some tests import Python from a directory that another test compares file by file: a
carried fixture directory, or a generated node whose manifest attests every entry. An
import there would leave a ``__pycache__`` behind and fail the comparison, so the result
would depend on whether the caller's environment sets PYTHONDONTWRITEBYTECODE. Core's
release engine does not set it. Set here, before collection imports any test module, for
this process and for the interpreters the tests start.
"""

import os
import sys

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
