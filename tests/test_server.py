import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from cityguide_mcp.server import create_server

ROOT = Path(__file__).resolve().parents[1]


async def _call(mcp, name, args):
    result = await mcp.call_tool(name, args)
    structured = result[1] if isinstance(result, tuple) else result
    return structured


@pytest.mark.anyio
async def test_tools_in_process(demo):
    mcp = create_server(demo)
    names = sorted(t.name for t in await mcp.list_tools())
    assert names == ['get_guide', 'list_guides', 'search_guides']
    found = await _call(mcp, 'search_guides', {'query': 'SIN documents for temporary residents'})
    assert found['results'][0]['url'] == 'https://canaone.ca/en/kanada/sin/'
    guide = await _call(mcp, 'get_guide', {'url': '/en/kanada/sin'})
    assert guide['title'].startswith('SIN in Canada') and guide['parts'] >= 2   # long guides come in parts
    assert 'Service Canada' in guide['text']
    assert any('canada.ca' in s for s in guide['sources'])
    part2 = await _call(mcp, 'get_guide', {'url': '/en/kanada/sin/', 'part': 2})
    assert part2['part'] == 2 and part2['text'] and part2['text'] != guide['text']
    catalog = await _call(mcp, 'list_guides', {'lang': 'ru'})
    assert catalog['total'] == 6


@pytest.mark.anyio
@pytest.mark.parametrize('url', ['https://example.com/en/kanada/sin/', '//evil.example/x/', '/en/nothing-here/'])
async def test_get_guide_rejects_other_links(demo, url):
    from mcp.server.fastmcp.exceptions import ToolError
    with pytest.raises(ToolError):
        await create_server(demo).call_tool('get_guide', {'url': url})


@pytest.fixture()
def anyio_backend():
    return 'asyncio'


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def test_streamable_http_end_to_end(demo):
    """Start the real server process and run the official MCP client against it."""
    port = _free_port()
    env = dict(os.environ, CITYGUIDE_PORT=str(port), CITYGUIDE_INDEX=str(demo.index_path), PYTHONPATH=str(ROOT))
    cfg_path = demo.content_dir.parent / 'config.toml'
    proc = subprocess.Popen([sys.executable, '-m', 'cityguide_mcp.server', '--config', str(cfg_path)], env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    try:
        for _ in range(100):
            try:
                socket.create_connection(('127.0.0.1', port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        out = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'smoke_client.py'), f'http://127.0.0.1:{port}/mcp'],
                             env=env, capture_output=True, text=True, timeout=60)
        assert out.returncode == 0, out.stdout + out.stderr
        assert 'SMOKE OK' in out.stdout
    finally:
        proc.terminate()
        proc.wait(timeout=10)


@pytest.mark.anyio
async def test_stdio_end_to_end(demo):
    """The official client starts the server over stdio; anything but the protocol on stdout would break the session."""
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client
    index_path = demo.index_path.parent / 'stdio.sqlite'   # no index yet: the server builds it before serving
    env = dict(os.environ, CITYGUIDE_INDEX=str(index_path), PYTHONPATH=str(ROOT))
    cfg_path = demo.content_dir.parent / 'config.toml'
    params = StdioServerParameters(command=sys.executable, env=env,
                                   args=['-m', 'cityguide_mcp.server', '--config', str(cfg_path), '--stdio'])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            assert len((await session.list_tools()).tools) == 3
            found = await session.call_tool('search_guides', {'query': 'SIN documents for temporary residents'})
            assert found.structuredContent['results'][0]['url'] == 'https://canaone.ca/en/kanada/sin/'
    assert index_path.exists()
