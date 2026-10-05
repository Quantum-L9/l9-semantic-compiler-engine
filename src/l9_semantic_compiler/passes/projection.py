from __future__ import annotations

from copy import deepcopy
from typing import Any

from ..engine.canonical import digest
from ..engine.errors import InvalidProfile, UnresolvedReference
from ..engine.models import SemanticIR
from ..engine.selectors import select


def _profile_version(ref: str) -> str:
    return ref.rsplit('@', 1)[1] if '@' in ref else 'unversioned'


def _eval_shape(value: Any, sources: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        if set(value) == {'$literal'}:
            return deepcopy(value['$literal'])
        if set(value) == {'$select'}:
            spec = value['$select']
            if not isinstance(spec, dict) or not spec.get('source') or not spec.get('selector'):
                raise InvalidProfile('projection $select requires source and selector')
            source_ref = str(spec['source'])
            if source_ref not in sources:
                raise UnresolvedReference(f'projection source missing: {source_ref}')
            return select(sources[source_ref], str(spec['selector']))
        return {str(k): _eval_shape(v, sources) for k, v in value.items()}
    if isinstance(value, list):
        return [_eval_shape(v, sources) for v in value]
    return deepcopy(value)


def project_for_binding(
    semantic_ir: SemanticIR,
    binding: dict[str, Any],
    *,
    sources: dict[str, Any],
    compiler_version: str,
    source_digest: str | None = None,
) -> Any:
    projection = binding.get('projection')
    if not projection:
        return semantic_ir.payload
    shape = projection.get('shape')
    if shape is None:
        raise InvalidProfile(f"binding {binding.get('id')} projection.shape required")
    payload = _eval_shape(shape, sources)
    if not isinstance(payload, dict):
        raise InvalidProfile(f"binding {binding.get('id')} projection must produce mapping payload")
    material_digest = digest(payload)
    metadata = {
        'source_semantic_digest': source_digest or digest(semantic_ir.payload),
        'semantic_input_digests': {c.ref: c.digest for c in semantic_ir.source_coordinates},
        'compiler_version': compiler_version,
        'projection_profile_ref': binding.get('id'),
        'projection_profile_version': _profile_version(str(binding.get('id', ''))),
        'generated_digest': material_digest,
    }
    payload = deepcopy(payload)
    if binding.get('target') == 'markdown-regions':
        regions = payload.setdefault('regions', {})
        if not isinstance(regions, dict):
            raise InvalidProfile('markdown-regions projection requires mapping regions')
        payload['_l9_projection_metadata'] = metadata
    else:
        payload['_l9_projection_metadata'] = metadata
    return payload
