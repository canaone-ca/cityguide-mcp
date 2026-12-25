"""Load and validate the guide configuration (TOML)."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class City:
    key: str
    names: dict[str, str]
    aliases: list[str] = field(default_factory=list)


@dataclass
class Section:
    key: str
    names: dict[str, str]


@dataclass
class Config:
    name: str
    base_url: str
    description: str
    languages: list[str]
    default_language: str
    cities: list[City]
    sections: list[Section]
    content_dir: Path
    index_path: Path
    synonyms: dict[str, list[str]]
    stopwords: set[str]
    host: str
    port: int
    path: str
    allowed_hosts: list[str]
    max_text_chars: int

    def city(self, key: str | None) -> City | None:
        return next((c for c in self.cities if c.key == key), None)

    def section(self, key: str | None) -> Section | None:
        return next((s for s in self.sections if s.key == key), None)


def _keyed(items, kind):
    keys = [i['key'] for i in items]
    if len(keys) != len(set(keys)):
        raise ValueError(f'duplicate {kind} keys in config')
    return items


EXAMPLE = Path(__file__).resolve().parents[1] / 'examples' / 'canada-one' / 'config.toml'


def default_path() -> str:
    """CITYGUIDE_CONFIG, else ./config.toml, else the bundled example (so a fresh clone runs as is)."""
    env = os.environ.get('CITYGUIDE_CONFIG')
    if env:
        return env
    if Path('config.toml').is_file() or not EXAMPLE.is_file():
        return 'config.toml'
    return str(EXAMPLE)


def load(path: str | os.PathLike) -> Config:
    path = Path(path).resolve()
    with open(path, 'rb') as f:
        raw = tomllib.load(f)
    site = raw.get('site', {})
    for req in ('name', 'base_url'):
        if not site.get(req):
            raise ValueError(f'[site] {req} is required in {path}')
    langs = raw.get('languages', {})
    available = langs.get('available') or ['en']
    default = langs.get('default') or available[0]
    if default not in available:
        raise ValueError('[languages] default must be one of available')
    base = path.parent
    paths = raw.get('paths', {})
    server = raw.get('server', {})
    search = raw.get('search', {})
    env_hosts = os.environ.get('CITYGUIDE_ALLOWED_HOSTS')
    return Config(
        name=site['name'],
        base_url=site['base_url'].rstrip('/'),
        description=site.get('description', ''),
        languages=available,
        default_language=default,
        cities=[City(c['key'], c.get('names', {}), [a.lower() for a in c.get('aliases', [])])
                for c in _keyed(raw.get('cities', []), 'city')],
        sections=[Section(s['key'], s.get('names', {})) for s in _keyed(raw.get('sections', []), 'section')],
        content_dir=(base / paths.get('content', 'content')).resolve(),
        index_path=Path(os.environ.get('CITYGUIDE_INDEX') or (base / paths.get('index', 'build/index.sqlite'))).resolve(),
        synonyms={k.lower(): [v.lower() for v in vs] for k, vs in search.get('synonyms', {}).items()},
        stopwords={w.lower() for w in search.get('stopwords', [])},
        host=os.environ.get('CITYGUIDE_HOST') or server.get('host', '127.0.0.1'),
        port=int(os.environ.get('CITYGUIDE_PORT') or server.get('port', 8000)),
        path=server.get('path', '/mcp'),
        allowed_hosts=[h for h in (env_hosts.split(',') if env_hosts else server.get('allowed_hosts', ['127.0.0.1:*', 'localhost:*'])) if h],
        max_text_chars=int(server.get('max_text_chars', 12000)),
    )
