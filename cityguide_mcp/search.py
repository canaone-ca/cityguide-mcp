"""Full-text search over the index: query parsing, city detection, ranking.

Deliberately simple and language-agnostic:
- every query word matches as a prefix ("permit" finds "permits"); long words also match a shorter stem;
- synonyms come from the config ([search] synonyms);
- a city named in the query (by key, name or alias) ranks guides about that city first;
- a guide must contain all query words, or at least two thirds of them when the query has three or more words;
  when nothing qualifies the result is empty, so the client can say "no guide on this topic" instead of guessing.
"""
from __future__ import annotations

import math
import re
import sqlite3
from dataclasses import dataclass

from .config import Config

WORD = re.compile(r'\w+', re.UNICODE)


@dataclass
class ParsedQuery:
    groups: list[list[str]]      # each group: FTS alternatives for one query word
    cities: list[str]            # city keys named in the query


def _quote(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


def _alternatives(word: str, cfg: Config) -> list[str]:
    alts = [_quote(word) + '*']
    if len(word) >= 6 and not word.isdigit():
        alts.append(_quote(word[:-2]) + '*')
    for key, values in cfg.synonyms.items():
        if word == key or (len(key) >= 4 and word.startswith(key)):
            alts += [_quote(v) + ('*' if ' ' not in v else '') for v in values]
    return list(dict.fromkeys(alts))


def _city_of(word: str, cfg: Config) -> str | None:
    for c in cfg.cities:
        names = {c.key.lower(), *(n.lower() for n in c.names.values()), *c.aliases}
        if any(word == n or (len(n) >= 5 and word.startswith(n)) for n in names):
            return c.key
    return None


def parse(query: str, cfg: Config) -> ParsedQuery:
    groups, cities = [], []
    text = ' ' + ' '.join(WORD.findall(query.lower())) + ' '
    for c in cfg.cities:   # multi-word city names ("Pine Hollow", "pine-hollow") are matched as phrases first
        for n in sorted({c.key.lower(), *(n.lower() for n in c.names.values()), *c.aliases}, key=len, reverse=True):
            phrase = ' ' + ' '.join(WORD.findall(n)) + ' '
            if phrase.count(' ') > 2 and phrase in text:
                text = text.replace(phrase, ' ')
                if c.key not in cities:
                    cities.append(c.key)
    for w in text.split():
        city = _city_of(w, cfg)
        if city:
            if city not in cities:
                cities.append(city)
            continue
        if w in cfg.stopwords or len(w) < 2:
            continue
        groups.append(_alternatives(w, cfg))
    return ParsedQuery(groups=groups[:8], cities=cities)


def _ids(con: sqlite3.Connection, expr: str) -> set[int]:
    return {r[0] for r in con.execute('select rowid from fts where fts match ?', (expr,))}


def search(con: sqlite3.Connection, cfg: Config, query: str, lang: str | None = None, city: str | None = None,
           section: str | None = None, limit: int = 5) -> tuple[list[dict], ParsedQuery]:
    pq = parse(query, cfg)
    cities = list(pq.cities)
    if city and city not in cities:
        cities.insert(0, city)
    where, args = [], []
    if lang:
        where.append('d.lang = ?'); args.append(lang)
    if section:
        where.append('d.section = ?'); args.append(section)
    filt = (' and ' + ' and '.join(where)) if where else ''

    if not pq.groups:
        if not cities:
            return [], pq
        like = ' or '.join("(','||d.cities||',') like ?" for _ in cities)
        rows = con.execute(f'select d.* from docs d where ({like}){filt} order by d.title',
                           [f'%,{c},%' for c in cities] + args).fetchall()
        return [dict(r, snippet=r['description']) for r in rows[:limit]], pq

    exprs = ['(' + ' OR '.join(g) + ')' for g in pq.groups]
    cand = con.execute(f'select d.*, bm25(fts, 10.0, 4.0, 1.0) as rank from fts join docs d on d.id = fts.rowid '
                       f'where fts match ?{filt} order by rank limit 100', [' OR '.join(exprs)] + args).fetchall()
    n = len(exprs)
    need = n if n <= 2 else math.ceil(2 * n / 3)
    covers = [_ids(con, e) for e in exprs]
    in_title = [_ids(con, '{title description} : ' + e) for e in exprs]
    scored = []
    for pos, r in enumerate(cand):
        cov = sum(r['id'] in s for s in covers)
        if cov < need:
            continue
        tcov = sum(r['id'] in s for s in in_title)
        score = 3 * cov / n + 2 * tcov / n + (1 - pos / len(cand))
        doc_cities = [c for c in r['cities'].split(',') if c]
        if cities:
            if any(c in doc_cities for c in cities):
                score += 2
            elif doc_cities:
                score -= 1
        scored.append((score, r))
    scored.sort(key=lambda x: -x[0])
    out = []
    any_expr = ' OR '.join(exprs)
    for _, r in scored[:limit]:
        sn = con.execute("select snippet(fts, 2, '', '', ' … ', 24) from fts where fts match ? and rowid = ?",
                         (any_expr, r['id'])).fetchone()
        out.append(dict(r, snippet=re.sub(r'\s+', ' ', (sn[0] if sn and sn[0] else r['description'])).strip()))
    return out, pq
