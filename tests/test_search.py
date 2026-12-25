import sqlite3

import pytest

from cityguide_mcp.search import search

# The example questions shown in the README. Each must open the expected guide first.
README_QUESTIONS = [
    ('How do I get from Calgary airport to downtown by bus?', '/en/kanada/aeroporty/kalgari/'),
    ('How do I get a SIN as a temporary resident?', '/en/kanada/sin/'),
    ('What is the fine for parking on a snow route in Winnipeg?', '/en/kanada/gorod/sneg-i-parkovka-zimoy/'),
]


def _con(cfg):
    con = sqlite3.connect(cfg.index_path)
    con.row_factory = sqlite3.Row
    return con


def _urls(rows):
    return [r['url'] for r in rows]


@pytest.mark.parametrize('question, url', README_QUESTIONS)
def test_readme_questions(demo, question, url):
    rows, _ = search(_con(demo), demo, question)
    assert _urls(rows)[0] == url


def test_prefix_and_synonym(demo):
    rows, _ = search(_con(demo), demo, 'pharmacists prescribe')      # prefix/stem
    assert _urls(rows)[0] == '/en/kanada/zdorove/811-apteki-stomatologiya/'
    rows, _ = search(_con(demo), demo, 'hydro account moving')       # synonym hydro -> electricity
    assert _urls(rows)[0] == '/en/kanada/zhile/kommunalnye-uslugi/'


def test_city_in_query_is_detected(demo):
    rows, pq = search(_con(demo), demo, 'airport bus Calgary')
    assert pq.cities == ['calgary']
    assert _urls(rows)[0] == '/en/kanada/aeroporty/kalgari/'


def test_language_filter(demo):
    rows, _ = search(_con(demo), demo, 'как получить SIN', lang='ru')
    assert _urls(rows)[0] == '/kanada/sin/'
    assert all(not u.startswith('/en/') for u in _urls(rows))


def test_unrelated_query_returns_nothing(demo):
    rows, _ = search(_con(demo), demo, 'quantum chromodynamics lecture')
    assert rows == []


def test_section_filter(demo):
    rows, _ = search(_con(demo), demo, 'airport', section='airports', lang='en')
    assert sorted(_urls(rows)) == ['/en/kanada/aeroporty/kalgari/', '/en/kanada/aeroporty/toronto-pirson/']
