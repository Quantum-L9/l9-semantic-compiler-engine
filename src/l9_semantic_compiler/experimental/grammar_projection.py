"""Compatibility imports for candidate-only grammar projection.

The implementation lives in ``engine.schema_grammar_projection``. The legacy
``select_records`` attribute remains available for callers that imported it;
patch the implementation module's attribute to intercept its selector calls.
"""

from ..engine.schema_grammar_projection import project_selected_grammar
from ..engine.selectors import select_records as select_records

__all__ = ["project_selected_grammar", "select_records"]
