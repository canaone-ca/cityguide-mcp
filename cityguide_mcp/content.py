"""Read guides from Markdown (with a small front-matter block) or JSON files.

Markdown file:

    ---
    title: Getting a library card
    description: Who can get a card, what to bring, and what it costs.
    url: /en/library-card/
    updated: 2026-11-30
    cities: toronto
    section: services
    sources:
      - City library. Library cards. example.org, 2026.
      - City library. Fees and fines. example.org, 2026.
    ---
    Text of the guide in Markdown...

JSON file: one object or a list of objects with the same keys plus "body".
The language comes from the "lang" field, or from the first folder under the content directory (content/en/...).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from .config import Config

DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


@dataclass
class Guide:
    title: str
    url: str
    lang: str
    body: str
    description: str = ''
    updated: str = ''
    cities: list[str] = field(default_factory=list)
    section: str = ''
    sources: list[str] = field(default_factory=list)
    source_file: str = ''


def _split_list(v) -> list[str]:
    if v is None:
        return []
    if isinstance(v, list):
        return [str(x).strip() for x in v if str(x).strip()]
    return [x.strip() for x in str(v).split(',') if x.strip()]


def parse_markdown(text: str) -> tuple[dict, str]:
    """Front matter (simple `key: value` lines between --- markers) and the body."""
    meta: dict = {}
    if text.startswith('---'):
        end = text.find('\n---', 3)
        if end == -1:
            raise ValueError('front matter is not closed with ---')
        key = None
        for line in text[3:end].strip().splitlines():
            if not line.strip() or line.lstrip().startswith('#'):
                continue
            if line[:1] in ' \t' and line.lstrip().startswith('- '):   # "  - item" under "key:" makes a list
                if key is not None and meta.get(key) == '':
                    meta[key] = []
                if key is None or not isinstance(meta.get(key), list):
                    raise ValueError(f'list item without a "key:" line above: {line!r}')
                meta[key].append(line.lstrip()[2:].strip())
                continue
            k, sep, value = line.partition(':')
            if not sep:
                raise ValueError(f'bad front matter line: {line!r}')
            key = k.strip().lower()
            meta[key] = value.strip()
        text = text[end + 4:]
    return meta, text.strip()


def plain_text(markdown: str) -> str:
    """Markdown → readable plain text (links keep their text, formatting marks removed)."""
    t = re.sub(r'```.*?```', ' ', markdown, flags=re.S)
    t = re.sub(r'!\[[^\]]*\]\([^)]*\)', ' ', t)
    t = re.sub(r'\[([^\]]+)\]\([^)]*\)', r'\1', t)
    t = re.sub(r'^\s{0,3}#{1,6}\s*', '', t, flags=re.M)
    t = re.sub(r'(\*\*|__|\*|_|`)', '', t)
    t = re.sub(r'^\s*[-*+]\s+', '• ', t, flags=re.M)
    t = re.sub(r'[ \t]+', ' ', t)
    return re.sub(r'\n{3,}', '\n\n', t).strip()


def _make(meta: dict, body: str, lang_hint: str, cfg: Config, where: str) -> Guide:
    title = str(meta.get('title', '')).strip()
    url = str(meta.get('url', '')).strip()
    if not title or not url:
        raise ValueError(f'{where}: title and url are required')
    if not url.startswith('/'):
        raise ValueError(f'{where}: url must be a path starting with / (got {url!r})')
    if not url.endswith('/'):
        url += '/'
    lang = str(meta.get('lang') or lang_hint).strip()
    if lang not in cfg.languages:
        raise ValueError(f'{where}: language {lang!r} is not in [languages] available')
    updated = str(meta.get('updated', '')).strip()
    if updated and not DATE.match(updated):
        raise ValueError(f'{where}: updated must be YYYY-MM-DD')
    cities = _split_list(meta.get('cities'))
    unknown = [c for c in cities if not cfg.city(c)]
    if unknown:
        raise ValueError(f'{where}: unknown city keys {unknown}')
    section = str(meta.get('section', '')).strip()
    if section and not cfg.section(section):
        raise ValueError(f'{where}: unknown section {section!r}')
    return Guide(title=title, url=url, lang=lang, body=plain_text(body), description=str(meta.get('description', '')).strip(),
                 updated=updated, cities=cities, section=section, sources=_split_list(meta.get('sources')), source_file=where)


def load_guides(cfg: Config) -> list[Guide]:
    root = cfg.content_dir
    if not root.is_dir():
        raise FileNotFoundError(f'content directory not found: {root}')
    guides: list[Guide] = []
    for f in sorted(root.rglob('*')):
        if not f.is_file() or f.suffix.lower() not in ('.md', '.json'):
            continue
        rel = f.relative_to(root)
        lang_hint = rel.parts[0] if len(rel.parts) > 1 else cfg.default_language
        text = f.read_text(encoding='utf-8')
        if f.suffix.lower() == '.md':
            meta, body = parse_markdown(text)
            guides.append(_make(meta, body, lang_hint, cfg, str(rel)))
        else:
            data = json.loads(text)
            for i, item in enumerate(data if isinstance(data, list) else [data]):
                item = {k.lower(): v for k, v in item.items()}
                guides.append(_make(item, str(item.get('body', '')), lang_hint, cfg, f'{rel}[{i}]'))
    seen: dict[str, str] = {}
    for g in guides:
        if g.url in seen:
            raise ValueError(f'duplicate url {g.url} in {seen[g.url]} and {g.source_file}')
        seen[g.url] = g.source_file
    return guides
