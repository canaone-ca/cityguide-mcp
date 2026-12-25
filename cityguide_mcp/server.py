"""Read-only MCP server for a city guide (Streamable HTTP).

    python -m cityguide_mcp.server                      # serves the bundled example
    python -m cityguide_mcp.server --config my-city/config.toml

Tools: search_guides, get_guide, list_guides. The server reads only the index file built by
`python -m cityguide_mcp.index`; it never calls your website or its database. It does not log query text.
"""

import argparse
import json
import logging
import os
import sqlite3
import sys
import threading
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field

from . import config as config_mod
from . import index
from . import search as search_mod

log = logging.getLogger('cityguide_mcp')
READ_ONLY = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)


class Hit(BaseModel):
    title: str
    url: str = Field(description='Link to the guide on the website')
    lang: str
    updated: str = Field(description='Last update date, YYYY-MM-DD (may be empty)')
    snippet: str


class SearchResult(BaseModel):
    query: str
    total: int = Field(description='Number of matching guides returned; 0 means the guide has nothing on this topic')
    results: list[Hit]
    note: str = ''


class Guide(BaseModel):
    title: str
    url: str
    lang: str
    updated: str
    description: str
    cities: list[str]
    section: str
    text: str = Field(description='Guide text (one part); request part+1 for the next part')
    part: int
    parts: int
    truncated: bool
    sources: list[str]


class GuideRef(BaseModel):
    title: str
    url: str
    lang: str
    updated: str


class Catalog(BaseModel):
    total: int
    cities: list[dict] = Field(description='Cities in the guide with the number of guides for each')
    sections: list[dict] = Field(description='Sections with the number of guides for each')
    guides: list[GuideRef]


def create_server(cfg: config_mod.Config) -> FastMCP:
    local = threading.local()

    def db() -> sqlite3.Connection:
        # The index is replaced atomically on rebuild: a new inode means reopen.
        ino = os.stat(cfg.index_path).st_ino
        con = getattr(local, 'con', None)
        if con is None or getattr(local, 'ino', None) != ino:
            if con is not None:
                con.close()
            con = sqlite3.connect(f'file:{cfg.index_path}?mode=ro', uri=True, check_same_thread=False)
            con.row_factory = sqlite3.Row
            local.con, local.ino = con, ino
        return con

    def full_url(path: str) -> str:
        return cfg.base_url + path

    langs = '/'.join(cfg.languages)
    city_keys = ', '.join(c.key for c in cfg.cities) or 'none'
    section_keys = ', '.join(s.key for s in cfg.sections) or 'none'
    mcp = FastMCP(
        cfg.name,
        instructions=(f'{cfg.name}: {cfg.description} Answer only from the guide text returned by the tools and always give '
                      f'the user the guide link. If search_guides returns no results, say that the guide has nothing on this topic.'),
        host=cfg.host, port=cfg.port, streamable_http_path=cfg.path, stateless_http=True, json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=True, allowed_hosts=cfg.allowed_hosts,
                                                     allowed_origins=[]),
    )

    @mcp.tool(name='search_guides', title=f'Search {cfg.name}', annotations=READ_ONLY, structured_output=True,
              description=(f'Search the published guides of {cfg.name} ({cfg.base_url}). {cfg.description} '
                           f'Returns titles, links, update dates and short snippets. Languages: {langs}. '
                           f'Cities: {city_keys}. Sections: {section_keys}. A city named in the query ranks its guides first. '
                           'Returns no results when there is no guide on the topic.'))
    def search_guides(
        query: Annotated[str, Field(description='Question or keywords', min_length=2, max_length=200)],
        lang: Annotated[str | None, Field(description=f'Optional language code: {langs}')] = None,
        city: Annotated[str | None, Field(description=f'Optional city key: {city_keys}')] = None,
        section: Annotated[str | None, Field(description=f'Optional section key: {section_keys}')] = None,
        limit: Annotated[int, Field(ge=1, le=10)] = 5,
    ) -> SearchResult:
        if lang and lang not in cfg.languages:
            raise ValueError(f'Unknown language {lang!r}; use one of: {langs}')
        if city and not cfg.city(city):
            raise ValueError(f'Unknown city {city!r}; use one of: {city_keys}')
        if section and not cfg.section(section):
            raise ValueError(f'Unknown section {section!r}; use one of: {section_keys}')
        rows, pq = search_mod.search(db(), cfg, query, lang, city, section, limit)
        if not pq.groups and not pq.cities and not city:
            raise ValueError('The query has no searchable words')
        log.info('tool=search_guides results=%d', len(rows))
        return SearchResult(query=query, total=len(rows),
                            note='' if rows else f'{cfg.name} has no guide on this topic.',
                            results=[Hit(title=r['title'], url=full_url(r['url']), lang=r['lang'], updated=r['updated'],
                                         snippet=r['snippet']) for r in rows])

    @mcp.tool(name='get_guide', title=f'Open a {cfg.name} guide', annotations=READ_ONLY, structured_output=True,
              description=(f'Open one guide by its link (from search_guides or list_guides) and return its text, update date '
                           f'and sources. Long guides come in parts. Only links on {cfg.base_url} are accepted.'))
    def get_guide(
        url: Annotated[str, Field(description=f'Guide link on {cfg.base_url}, or its path', max_length=500)],
        part: Annotated[int, Field(ge=1, le=50)] = 1,
    ) -> Guide:
        u = url.strip().split('#')[0].split('?')[0]
        if u.startswith(cfg.base_url + '/'):
            u = u[len(cfg.base_url):]
        if not u.startswith('/') or u.startswith('//'):
            raise ValueError(f'Only {cfg.base_url} guide links are accepted')
        if not u.endswith('/'):
            u += '/'
        r = db().execute('select * from docs where url = ?', (u,)).fetchone()
        if r is None:
            raise ValueError('No guide at this address; use search_guides to find one')
        size = cfg.max_text_chars
        parts = max(1, -(-len(r['body']) // size))
        if part > parts:
            raise ValueError(f'This guide has {parts} part(s)')
        log.info('tool=get_guide part=%d/%d', part, parts)
        return Guide(title=r['title'], url=full_url(r['url']), lang=r['lang'], updated=r['updated'], description=r['description'],
                     cities=[c for c in r['cities'].split(',') if c], section=r['section'],
                     text=r['body'][(part - 1) * size: part * size], part=part, parts=parts, truncated=part < parts,
                     sources=json.loads(r['sources']))

    @mcp.tool(name='list_guides', title=f'List {cfg.name} guides', annotations=READ_ONLY, structured_output=True,
              description='List guides with links, optionally filtered by language, city or section. Use to browse topics.')
    def list_guides(
        lang: Annotated[str | None, Field(description=f'Optional language code: {langs}')] = None,
        city: Annotated[str | None, Field(description=f'Optional city key: {city_keys}')] = None,
        section: Annotated[str | None, Field(description=f'Optional section key: {section_keys}')] = None,
        offset: Annotated[int, Field(ge=0)] = 0,
        limit: Annotated[int, Field(ge=1, le=100)] = 50,
    ) -> Catalog:
        where, args = [], []
        if lang:
            where.append('lang = ?'); args.append(lang)
        if city:
            where.append("(','||cities||',') like ?"); args.append(f'%,{city},%')
        if section:
            where.append('section = ?'); args.append(section)
        sql = ' from docs' + (' where ' + ' and '.join(where) if where else '')
        con = db()
        total = con.execute('select count(*)' + sql, args).fetchone()[0]
        rows = con.execute('select title, url, lang, updated' + sql + ' order by lang, title limit ? offset ?', args + [limit, offset]).fetchall()
        all_rows = con.execute('select cities, section, lang from docs').fetchall()
        name_lang = lang or cfg.default_language
        cities = [{'key': c.key, 'name': c.names.get(name_lang, c.key),
                   'guides': sum(c.key in r['cities'].split(',') for r in all_rows)} for c in cfg.cities]
        sections = [{'key': s.key, 'name': s.names.get(name_lang, s.key),
                     'guides': sum(r['section'] == s.key for r in all_rows)} for s in cfg.sections]
        log.info('tool=list_guides')
        return Catalog(total=total, cities=cities, sections=sections,
                       guides=[GuideRef(title=r['title'], url=full_url(r['url']), lang=r['lang'], updated=r['updated']) for r in rows])

    return mcp


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='Run the city guide MCP server (Streamable HTTP by default)')
    ap.add_argument('--config', default=config_mod.default_path())
    ap.add_argument('--stdio', action='store_true', help='talk over stdin/stdout instead of HTTP, for local MCP clients')
    args = ap.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(message)s')
    for noisy in ('mcp', 'mcp.server', 'mcp.server.lowlevel.server', 'uvicorn.access', 'httpx'):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    try:
        cfg = config_mod.load(args.config)
    except (OSError, ValueError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1
    if index.is_stale(cfg, args.config):
        try:
            n = index.build(cfg)
        except (OSError, ValueError) as e:
            print(f'cannot build the index: {e}', file=sys.stderr)
            return 1
        log.info('indexed %d guides -> %s', n, cfg.index_path)
    mcp = create_server(cfg)
    if args.stdio:
        log.info('serving %s over stdio', cfg.name)   # logs go to stderr; stdout carries the protocol
        mcp.run(transport='stdio')
        return 0
    log.info('serving %s on http://%s:%d%s', cfg.name, cfg.host, cfg.port, cfg.path)
    mcp.run(transport='streamable-http')
    return 0


if __name__ == '__main__':
    sys.exit(main())
