"""A retained sibling recovers freshness when its input is reverted."""

from rtlviz.frontend import FrontendError, file_hash
from rtlviz.generate import failed_design


def test_reverted_module_recovers_successful_revision(tmp_path):
    child, sibling = tmp_path / 'child.v', tmp_path / 'sibling.v'
    child.write_text('original child\n')
    sibling.write_text('changed sibling\n')
    request = {'files': [str(child), str(sibling)], 'stubs': []}
    previous = {
        'top': 'top', 'scope': 'full', 'based_on_revision': 'old',
        'semantic_request': request,
        'input_manifest': {str(child): file_hash(child), str(sibling): 'old hash'},
        'modules': {
            'child': dict(based_on_revision='old', status='stale', error='previous failure',
                          elaboration_inputs=[str(child)], instances=[]),
            'sibling': dict(based_on_revision='old', status='fresh',
                            elaboration_inputs=[str(sibling)], instances=[]),
            'top': dict(based_on_revision='old', status='stale', elaboration_inputs=[],
                        instances=[{'module': 'child'}, {'module': 'sibling'}]),
        },
    }
    result = failed_design(previous, top='top', request=request, error=FrontendError('new failure'))
    assert result['modules']['child']['status'] == 'fresh'
    assert result['modules']['child']['current_revision'] == 'old'
    assert result['modules']['child']['error'] is None
    assert result['modules']['sibling']['status'] == result['modules']['top']['status'] == 'stale'
