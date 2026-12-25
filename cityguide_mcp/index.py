"""Build the search index (SQLite FTS5) from the content directory.

    python -m cityguide_mcp.index --config examples/canada-one/config.toml

The server also builds the index on start when it is missing or older than the content.

The index is written to a temporary file and moved into place atomically, so a running server
never reads a half-written index.
"""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

from . import config as config_mod
from .content import load_guides

SCHEMA = """
create table docs(id integer primary key, url text unique not null, lang text not null, title text not null,
                  description text not null, updated text not null, cities text not null, section text not null,
                  sources text not null, body text not null);
create virtual table fts using fts5(title, description, body, content='docs', content_rowid='id',
                                    tokenize='unicode61 remove_diacritics 2');
create table meta(key text primary key, value text);
"""


def build(cfg) -> int:
    guides = load_guides(cfg)
    cfg.index_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.index-', suffix='.sqlite', dir=cfg.index_path.parent)
    os.close(fd)
    try:
        con = sqlite3.connect(tmp)
        con.executescript(SCHEMA)
        for g in guides:
            cur = con.execute('insert into docs(url,lang,title,description,updated,cities,section,sources,body) values(?,?,?,?,?,?,?,?,?)',
                              (g.url, g.lang, g.title, g.description, g.updated, ','.join(g.cities), g.section,
                               json.dumps(g.sources, ensure_ascii=False), g.body))
            con.execute('insert into fts(rowid,title,description,body) values(?,?,?,?)', (cur.lastrowid, g.title, g.description, g.body))
        con.execute("insert into meta values('guides', ?)", (str(len(guides)),))
        con.commit()
        con.close()
        os.chmod(tmp, 0o644)
        os.replace(tmp, cfg.index_path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise
    return len(guides)


def is_stale(cfg, config_file=None) -> bool:
    """True when the index is missing or older than any guide file (or the config file)."""
    if not cfg.index_path.exists():
        return True
    built = cfg.index_path.stat().st_mtime
    files = [f for f in cfg.content_dir.rglob('*') if f.is_file()] if cfg.content_dir.is_dir() else []
    if config_file:
        files.append(Path(config_file))
    return any(f.stat().st_mtime > built for f in files)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description='Build the guide search index')
    ap.add_argument('--config', default=config_mod.default_path())
    args = ap.parse_args(argv)
    try:
        cfg = config_mod.load(args.config)
        n = build(cfg)
    except (OSError, ValueError) as e:
        print(f'error: {e}', file=sys.stderr)
        return 1
    print(f'indexed {n} guides -> {cfg.index_path}')
    return 0 if n else 1


if __name__ == '__main__':
    sys.exit(main())
