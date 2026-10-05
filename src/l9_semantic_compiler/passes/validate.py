from __future__ import annotations
from typing import Any
from ..engine.errors import InvalidSpec, InvalidProfile, UnsatisfiedPrecondition

SEED_SCHEMAS={'l9.product-topology/v1','l9.repository-semantics/v1','l9.workflow-spec/v1'}

def validate_seed(document: dict) -> None:
    schema=document.get('schema')
    if schema=='l9.product-topology/v1':
        for k in ('product','identity','purpose','boundary','requirements','capabilities','consumption','deployment','contracts','architecture','relationships','admission','lifecycle','conformance','provenance','unknowns'):
            if k not in document: raise InvalidSpec(f"ProductTopology missing {k}")
        if 'requires' not in document['capabilities']: raise InvalidSpec('ProductTopology capabilities.requires missing')
        if 'products' not in document['relationships']: raise InvalidSpec('ProductTopology relationships.products missing')
    elif schema=='l9.repository-semantics/v1':
        for k in ('repository','product_binding','ownership','authority_order','repository_structure','projection_compilation'):
            if k not in document: raise InvalidSpec(f"RepositorySpec missing {k}")
    elif schema=='l9.workflow-spec/v1':
        for k in ('workflow','inputs','preconditions','passes','outputs','receipts'):
            if k not in document: raise InvalidSpec(f"WorkflowSpec missing {k}")
        ordinals=[p['ordinal'] for p in document['passes']]
        if ordinals != sorted(ordinals): raise InvalidSpec('workflow pass order is not monotonic')
    elif schema=='l9.semantic-spec/v1':
        if not document.get('id'): raise InvalidSpec('SemanticSpec.id required')
        if not document.get('revision'): raise InvalidSpec('SemanticSpec.revision required')
    else:
        raise InvalidSpec(f"unsupported semantic spec schema: {schema}")

def validate_profile(profile: dict) -> None:
    for k in ('ref','revision','digest'):
        if not profile.get(k):
            raise InvalidProfile(f"compilation profile missing {k}")


def check_preconditions(request: dict) -> None:
    if not request.get('authorized',False): raise UnsatisfiedPrecondition('invocation_authorized')
    if not request.get('outputs'): raise UnsatisfiedPrecondition('requested_outputs_declared')
    for out in request['outputs']:
        if not out.get('id'):
            raise UnsatisfiedPrecondition('requested_output_identity')
        if not out.get('path'):
            raise UnsatisfiedPrecondition('requested_output_path')
        if not out.get('target_ir_contract'):
            raise UnsatisfiedPrecondition('target_ir_contract_declared_for_every_output')
        if not out.get('binding_chain'):
            raise UnsatisfiedPrecondition('explicit_binding_chain_declared_for_every_lowered_output')
