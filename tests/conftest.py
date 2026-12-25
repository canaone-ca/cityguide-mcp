import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from cityguide_mcp import config as config_mod  # noqa: E402
from cityguide_mcp import index  # noqa: E402

DEMO = ROOT / 'examples' / 'canada-one'


@pytest.fixture()
def demo(tmp_path, monkeypatch):
    """A copy of the demo guide with its own index in a temporary folder."""
    dst = tmp_path / 'canada-one'
    shutil.copytree(DEMO, dst, ignore=shutil.ignore_patterns('build'))
    monkeypatch.delenv('CITYGUIDE_INDEX', raising=False)
    cfg = config_mod.load(dst / 'config.toml')
    index.build(cfg)
    return cfg
