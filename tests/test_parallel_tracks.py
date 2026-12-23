from datetime import date

import pytest
import yaml

from kb import presenter
from kb.learning import load_sessions, project_learning, record_session
from kb.learning_site import render_learning_home, render_track_navigation
from kb.loader import load_repository
from kb.validator import validate_repository


@pytest.fixture
def repo(tmp_path):
    (tmp_path / 'collections').mkdir()
    for course, lesson_ids in [('floor', ['math', 'python', 'algebra']), ('build', ['models', 'services'])]:
        data = dict(id=course, title=course.title(), description='Study mechanisms.', items=[], lessons=[
            dict(id=lesson, title=lesson.title(), objective='Explain the result.') for lesson in lesson_ids
        ])
        (tmp_path / f'collections/{course}.yaml').write_text(yaml.safe_dump(data))
    school = dict(id='ai', title='AI Engineering', purpose='Learn in parallel.', paths=[
        dict(title='Roadmap', outcome='Build and understand.', courses=[
            dict(id='floor', code='AI01'), dict(id='build', code='AI02'),
        ]),
    ], tracks=[
        dict(id='models', title='Models <core>', description='Understand models.',
             lessons=['floor/math', 'floor/algebra', 'build/models']),
        dict(id='engineering', title='Engineering', description='Build systems.',
             lessons=['floor/python', 'build/services']),
    ])
    (tmp_path / 'curriculum.yaml').write_text(yaml.safe_dump(dict(schools=[school]), sort_keys=False))
    return load_repository(tmp_path)


def state(repo):
    sessions, diagnostics = load_sessions(repo)
    assert not diagnostics
    return project_learning(repo, sessions, today=date(2026, 12, 24))


def log(repo, key, phase='done'):
    record_session(repo, key, phase=phase, outcome='PRIVATE_OUTCOME', next_action='Check <next>.')


def test_independent_progress_completion_and_reopening(repo):
    assert not validate_repository(repo)
    initial = state(repo)
    models, engineering = initial['schools'][0]['tracks']
    assert models['next']['lesson_id'] == 'math'
    assert engineering['next']['lesson_id'] == 'python'
    assert initial['queue'] == ['floor/math', 'floor/python', 'floor/algebra', 'build/services', 'build/models']
    log(repo, 'floor/math')
    log(repo, 'floor/python', 'working')
    models, engineering = state(repo)['schools'][0]['tracks']
    assert models['next']['lesson_id'] == 'algebra' and models['done'] == 1
    assert engineering['next']['lesson_id'] == 'python' and engineering['done'] == 0
    log(repo, 'floor/algebra')
    log(repo, 'build/models')
    models, engineering = state(repo)['schools'][0]['tracks']
    assert models['next'] is None and models['done'] == models['total'] == 3
    assert engineering['next']['lesson_id'] == 'python'
    log(repo, 'floor/math', 'review')
    models = state(repo)['schools'][0]['tracks'][0]
    assert models['next']['lesson_id'] == 'math' and models['done'] == 2


def test_home_curriculum_and_navigation_share_canonical_lessons(repo):
    progress = state(repo)
    home = render_learning_home(progress)
    assert home.count('data-track=') == 2
    assert 'curriculum/floor/lesson-math.html' in home
    assert 'curriculum/floor/lesson-python.html' in home
    assert 'Models &lt;core&gt;' in home
    curriculum = presenter._curriculum_index_qmd(repo, {}, {}, progress)
    assert 'kb-track-columns' in curriculum
    assert 'Full sequential roadmap &amp; optional electives' in curriculum
    assert 'href="floor/lesson-python.html"' in curriculum
    nav = render_track_navigation(progress, 'floor', 'algebra')
    assert '../floor/lesson-math.html' in nav
    assert '../build/lesson-models.html' in nav
    assert 'lesson-python.html' not in nav
    final = render_track_navigation(progress, 'build', 'services')
    assert 'Return to track overview' in final
    page = presenter._lesson_page_qmd(repo.collections[1], 2, repo, [], [],
                                      course_code='AI01', has_bib=False, learning_state=progress)
    assert 'aria-label="Track sequence"' in page
    assert '../build/lesson-models.html' in page
    log(repo, 'floor/python', 'working')
    home = render_learning_home(state(repo))
    assert 'Check &lt;next&gt;.' in home and 'PRIVATE_OUTCOME' not in home


@pytest.mark.parametrize('change,code', [
    ('unknown', 'broken-track-lesson'), ('duplicate', 'duplicate-track-lesson'),
    ('id', 'duplicate-track'), ('empty', 'invalid-learning-field'),
    ('nonstring', 'invalid-learning-field'),
])
def test_invalid_track_configuration_is_rejected(repo, change, code):
    path = repo.paths.root / 'curriculum.yaml'
    data = yaml.safe_load(path.read_text())
    tracks = data['schools'][0]['tracks']
    if change == 'unknown':
        tracks[0]['lessons'].append('missing/lesson')
    elif change == 'duplicate':
        tracks[1]['lessons'].append('floor/math')
    elif change == 'id':
        tracks[1]['id'] = tracks[0]['id']
    elif change == 'empty':
        tracks[0]['lessons'] = []
    else:
        tracks[0]['lessons'] = [False]
    path.write_text(yaml.safe_dump(data))
    assert code in {diag.code for diag in validate_repository(load_repository(repo.paths.root))}
