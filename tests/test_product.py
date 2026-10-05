from pathlib import Path
import yaml
from l9_semantic_compiler.product.compiler import compile_product, write_product_build


def test_product_build_consumes_all_three_contracts(tmp_path):
    b = compile_product()
    paths = write_product_build(b, tmp_path)
    assert len(paths) == 4
    assert b.product_manifest['provenance']['product_topology_digest']
    assert b.product_manifest['provenance']['repository_spec_digest']
    assert b.product_manifest['provenance']['workflow_spec_digest']


def test_product_manifest_gate_is_fully_resolved():
    b = compile_product()
    assert b.resolved is True
    assert b.unresolved == ()
    assert all(b.product_manifest['resolved_manifest_gate'].values())
    assert b.product_manifest['unresolved'] == []
    assert b.product_manifest['conformance']['resolved_profile_binding']['semantic_ref'] == 'l9.semantic-compiler.conformance/compiler-core@1'
    assert b.product_manifest['state']['state_semantic_refs']
    assert b.product_manifest['repository_runtime']['compiler_domain_ledgers']['root'] == '.l9/compiler/'


def test_tampered_conformance_profile_reopens_manifest_gate(tmp_path):
    original = Path('authority/admitted/l9-assurance/semantic-compiler-core.profile.yaml')
    tampered = tmp_path / 'profile.yaml'
    doc = yaml.safe_load(original.read_text())
    doc['title'] = 'tampered'
    tampered.write_text(yaml.safe_dump(doc, sort_keys=False))

    lock = yaml.safe_load(Path('semantics.lock.yaml').read_text())
    lock['resolved_product_closure']['conformance_profile']['path'] = str(tampered)
    lock_path = tmp_path / 'lock.yaml'
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))

    b = compile_product(authority_lock_path=lock_path)
    assert b.resolved is False
    assert b.product_manifest['resolved_manifest_gate']['conformance_profile_artifact_current'] is False


def test_product_manifest_is_dependency_core_and_contract_catalog_is_real():
    b = compile_product()
    assert b.product_manifest['product']['kind'] == 'dependency'
    assert b.product_manifest['product']['archetype_ref'] == 'l9.dependency-archetype/semantic-subsystem@1'
    gate = b.product_manifest['resolved_manifest_gate']
    assert gate['local_contract_catalog_valid'] is True
    assert gate['local_composition_boundary_resolved'] is True
    assert gate['repository_structure_realized'] is True
    assert b.product_manifest['compiler_contracts']['declared_refs'] == b.product_manifest['compiler_contracts']['resolved_refs']


def test_missing_required_core_contract_reopens_manifest_gate(tmp_path):
    source = yaml.safe_load(Path('contracts/compiler-core.yaml').read_text())
    source['contracts'] = [item for item in source['contracts'] if item['id'] != 'l9.semantic-compiler.contract/compile@1']
    broken = tmp_path / 'contracts.yaml'
    broken.write_text(yaml.safe_dump(source, sort_keys=False))
    b = compile_product(contract_catalog_path=broken)
    assert b.resolved is False
    assert b.product_manifest['resolved_manifest_gate']['local_contract_catalog_valid'] is False
    assert any('local_contract_catalog_valid' in x for x in b.unresolved)


def test_node_body_claims_are_not_in_core_manifest():
    b = compile_product()
    topo = b.product_topology_ir['payload']
    assert topo['runtime']['participation_model'] == 'consumer_bound_dependency'
    assert topo['communication']['constellation_boundary_required'] is False
    assert topo['adapters']['inbound'] == []
    assert 'l9.pattern/runnable-node@1' not in topo['architecture']['required_pattern_refs']


def _product_fixture(tmp_path):
    import shutil
    for name in ('product-topology.yaml', 'repository-spec.yaml', 'workflow-spec.yaml', 'semantics.lock.yaml'):
        shutil.copy(name, tmp_path / name)
    (tmp_path / 'contracts').mkdir()
    shutil.copy('contracts/compiler-core.yaml', tmp_path / 'contracts/compiler-core.yaml')
    schema_dir = tmp_path / 'authority/admitted/.github'
    schema_dir.mkdir(parents=True)
    shutil.copy('authority/admitted/.github/product_topology.schema.yaml', schema_dir / 'product_topology.schema.yaml')
    return {
        'topology_path': tmp_path / 'product-topology.yaml',
        'repository_path': tmp_path / 'repository-spec.yaml',
        'workflow_path': tmp_path / 'workflow-spec.yaml',
        'authority_lock_path': tmp_path / 'semantics.lock.yaml',
        'contract_catalog_path': tmp_path / 'contracts/compiler-core.yaml',
    }


def test_stale_repository_topology_binding_reopens_manifest_gate(tmp_path):
    args = _product_fixture(tmp_path)
    topology = yaml.safe_load(Path(args['topology_path']).read_text())
    topology['purpose']['statement'] += ' changed'
    Path(args['topology_path']).write_text(yaml.safe_dump(topology, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert build.product_manifest['resolved_manifest_gate']['product_topology_exact_binding_current'] is False
    assert build.product_manifest['resolved_manifest_gate']['source_product_topology_valid'] is False


def test_schema_invalid_product_topology_reopens_manifest_even_with_current_digest(tmp_path):
    import hashlib
    args = _product_fixture(tmp_path)
    topology_path = Path(args['topology_path'])
    topology = yaml.safe_load(topology_path.read_text())
    del topology['identity']['semantic_scope']
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    current_digest = 'sha256:' + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    repo_path = Path(args['repository_path'])
    repo = yaml.safe_load(repo_path.read_text())
    repo['product_binding']['topology']['digest'] = current_digest
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert build.product_manifest['resolved_manifest_gate']['product_topology_exact_binding_current'] is True
    assert build.product_manifest['resolved_manifest_gate']['product_topology_schema_valid'] is False
    assert build.product_manifest['resolved_manifest_gate']['source_product_topology_valid'] is False


def test_core_contract_catalog_is_machine_consumable_for_body_builder():
    catalog = yaml.safe_load(Path('contracts/compiler-core.yaml').read_text())
    assert catalog['schema'] == 'l9.semantic-compiler-core-contracts/v2'
    for contract in catalog['contracts']:
        assert contract['purpose']
        assert contract['inputs']
        assert contract['requires']
        assert contract['guarantees']
    assert catalog['semantic_algebra']['primitive_operators']
    assert catalog['domain_calculi'][0]['admitted_operators']


def test_runtime_metrics_and_budget_deadline_policy_are_downstream_owned():
    topology = yaml.safe_load(Path('product-topology.yaml').read_text())
    workflow = yaml.safe_load(Path('workflow-spec.yaml').read_text())
    catalog = yaml.safe_load(Path('contracts/compiler-core.yaml').read_text())
    assert topology['observability']['capability_metrics'] == []
    assert 'downstream_node_body_owns_operational_metrics' in topology['observability']['audit_requirement_refs']
    assert catalog['boundary']['budget_deadline_owner'] == 'downstream_node_body_or_caller'
    assert workflow['failure_semantics']['runtime_limit_boundary']['core_enforcement'] == 'none'
    transitions = workflow['transitions']['global']
    assert all(item.get('when') not in {'budget_exhausted', 'deadline_exceeded'} for item in transitions)
    assert 'budget_exhaustion' not in workflow['failure_semantics']['block_on']


def test_product_topology_full_schema_rejects_wrong_field_type_even_with_current_binding(tmp_path):
    import hashlib
    args = _product_fixture(tmp_path)
    topology_path = Path(args['topology_path'])
    topology = yaml.safe_load(topology_path.read_text())
    topology['purpose']['capability_refs'] = 'NOT_A_LIST'
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    repo_path = Path(args['repository_path'])
    repo = yaml.safe_load(repo_path.read_text())
    repo['product_binding']['topology']['digest'] = 'sha256:' + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert build.product_manifest['resolved_manifest_gate']['product_topology_schema_valid'] is False


def test_missing_current_root_revision_reopens_manifest_gate(tmp_path):
    import hashlib
    args = _product_fixture(tmp_path)
    topology_path = Path(args['topology_path'])
    topology = yaml.safe_load(topology_path.read_text())
    topology['provenance'].pop('current_revision', None)
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    repo_path = Path(args['repository_path'])
    repo = yaml.safe_load(repo_path.read_text())
    repo['product_binding']['topology']['revision_ref'] = None
    repo['product_binding']['topology']['digest'] = 'sha256:' + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert build.product_manifest['resolved_manifest_gate']['self_host_current_root_revisions_resolved'] is False
    assert build.product_manifest['resolved_manifest_gate']['product_topology_exact_binding_current'] is False


def test_compile_contract_requires_outputs_and_errors(tmp_path):
    source = yaml.safe_load(Path('contracts/compiler-core.yaml').read_text())
    contract = next(item for item in source['contracts'] if item['id'] == 'l9.semantic-compiler.contract/compile@1')
    contract.pop('outputs', None)
    contract.pop('errors', None)
    broken = tmp_path / 'contracts.yaml'
    broken.write_text(yaml.safe_dump(source, sort_keys=False))
    build = compile_product(contract_catalog_path=broken)
    assert build.resolved is False
    assert build.product_manifest['resolved_manifest_gate']['local_contract_catalog_valid'] is False


def _rebind_topology_digest(args):
    import hashlib
    topology_path = Path(args['topology_path'])
    repo_path = Path(args['repository_path'])
    repo = yaml.safe_load(repo_path.read_text())
    repo['product_binding']['topology']['digest'] = 'sha256:' + hashlib.sha256(topology_path.read_bytes()).hexdigest()
    repo_path.write_text(yaml.safe_dump(repo, sort_keys=False))


def test_product_topology_symbolic_list_members_are_validated(tmp_path):
    args = _product_fixture(tmp_path)
    topology_path = Path(args['topology_path'])
    topology = yaml.safe_load(topology_path.read_text())
    topology['purpose']['objectives'] = [123]
    topology_path.write_text(yaml.safe_dump(topology, sort_keys=False))
    _rebind_topology_digest(args)
    build = compile_product(**args)
    assert build.resolved is False
    assert build.product_manifest['resolved_manifest_gate']['product_topology_schema_valid'] is False


def test_product_topology_schema_digest_is_independently_pinned(tmp_path):
    args = _product_fixture(tmp_path)
    schema_path = tmp_path / 'authority/admitted/.github/product_topology.schema.yaml'
    schema = yaml.safe_load(schema_path.read_text())
    schema['purpose'] = 'tampered local schema'
    schema_path.write_text(yaml.safe_dump(schema, sort_keys=False))
    from l9_semantic_compiler.engine.loader import load_document
    lock_path = Path(args['authority_lock_path'])
    lock = yaml.safe_load(lock_path.read_text())
    lock['authority']['current_global_sources']['product_topology.schema.yaml']['semantic_digest'] = load_document(schema_path).digest
    lock_path.write_text(yaml.safe_dump(lock, sort_keys=False))
    build = compile_product(**args)
    assert build.resolved is False
    assert build.product_manifest['resolved_manifest_gate']['product_topology_schema_valid'] is False


def test_compile_contract_rejects_non_string_machine_contract_entries(tmp_path):
    source = yaml.safe_load(Path('contracts/compiler-core.yaml').read_text())
    contract = next(item for item in source['contracts'] if item['id'] == 'l9.semantic-compiler.contract/compile@1')
    contract['outputs'] = [123]
    contract['errors'] = [{}]
    contract['requires'] = [None]
    contract['guarantees'] = [False]
    broken = tmp_path / 'contracts.yaml'
    broken.write_text(yaml.safe_dump(source, sort_keys=False))
    build = compile_product(contract_catalog_path=broken)
    assert build.resolved is False
    assert build.product_manifest['resolved_manifest_gate']['local_contract_catalog_valid'] is False
