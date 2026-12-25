import pytest

from cityguide_mcp import config as config_mod
from cityguide_mcp.content import load_guides, parse_markdown, plain_text


def test_demo_loads(demo):
    guides = load_guides(demo)
    assert len(guides) == 12
    assert {g.lang for g in guides} == {'en', 'ru'}
    assert all(g.url.startswith('/') and g.url.endswith('/') for g in guides)
    sin = next(g for g in guides if g.url == '/en/kanada/sin/')
    assert len(sin.sources) > 5 and all(s.strip() for s in sin.sources)   # list items keep their commas
    assert any(', ' in s for s in sin.sources)


def test_front_matter_and_plain_text():
    meta, body = parse_markdown('---\ntitle: A\nurl: /a/\n---\n## Head\nSee [the office](https://x.example) **now**.')
    assert meta == {'title': 'A', 'url': '/a/'}
    meta, _ = parse_markdown('---\ntitle: A: b\nsources:\n  - One, 2026.\n  - Two\n---\nx')
    assert meta == {'title': 'A: b', 'sources': ['One, 2026.', 'Two']}
    assert plain_text(body) == 'Head\nSee the office now.'


def _write(cfg, name, text):
    p = cfg.content_dir / 'en' / name
    p.write_text(text, encoding='utf-8')
    return p


@pytest.mark.parametrize('front, error', [
    ('title: X\n', 'title and url are required'),
    ('title: X\nurl: x/\n', 'url must be a path'),
    ('title: X\nurl: /x/\ncities: atlantis\n', 'unknown city'),
    ('title: X\nurl: /x/\n  - stray\n', 'list item'),
    ('title: X\nurl: /x/\nsection: sports\n', 'unknown section'),
    ('title: X\nurl: /x/\nupdated: 25.12.2026\n', 'YYYY-MM-DD'),
    ('title: X\nurl: /en/kanada/sin/\n', 'duplicate url'),
])
def test_bad_guides_are_rejected(demo, front, error):
    _write(demo, 'zz-bad.md', f'---\n{front}---\nText')
    with pytest.raises(ValueError, match=error):
        load_guides(demo)


def test_config_requires_site(tmp_path):
    p = tmp_path / 'c.toml'
    p.write_text('[site]\nname = "X"\n', encoding='utf-8')
    with pytest.raises(ValueError, match='base_url'):
        config_mod.load(p)
