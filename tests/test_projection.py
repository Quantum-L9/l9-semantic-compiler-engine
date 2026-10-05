from pathlib import Path
import shutil
import yaml

from l9_semantic_compiler.selfhost.reconcile import reconcile


def _repo_copy(tmp_path):
    for n in ('product-topology.yaml','repository-spec.yaml','workflow-spec.yaml','README.md','semantics.lock.yaml'):
        shutil.copy(n,tmp_path/n)
    shutil.copytree('profiles',tmp_path/'profiles')
    shutil.copytree('authority',tmp_path/'authority')
    shutil.copytree('contracts',tmp_path/'contracts')
    shutil.copytree('src',tmp_path/'src')
    shutil.copytree('tests',tmp_path/'tests')


def test_repository_projections_are_generic_compiler_outputs(tmp_path):
    _repo_copy(tmp_path)
    reconcile(tmp_path)
    architecture=yaml.safe_load((tmp_path/'.l9/architecture.yaml').read_text())
    ownership=yaml.safe_load((tmp_path/'.l9/ownership.yaml').read_text())
    assert architecture['schema']=='l9.generated-architecture-projection/v1'
    assert architecture['product']['id']=='l9.semantic-compiler'
    assert architecture['_l9_projection_metadata']['projection_profile_ref']=='l9.binding/repository-architecture@1'
    assert ownership['semantic_owner']=='Quantum-L9/l9-semantic-compiler'
    assert ownership['_l9_projection_metadata']['projection_profile_ref']=='l9.binding/repository-ownership@1'


def test_readme_unowned_bytes_survive_owned_region_recompile(tmp_path):
    _repo_copy(tmp_path)
    reconcile(tmp_path)
    p=tmp_path/'README.md'
    text=p.read_text()
    marker='## Repository layout'
    assert marker in text
    tail=text[text.index(marker):]
    p.write_text(text.replace(tail, tail+'\nLOCAL HUMAN NOTE\n'))
    result=reconcile(tmp_path)
    assert 'LOCAL HUMAN NOTE' in p.read_text()
    assert 'README.md' not in result.changed
