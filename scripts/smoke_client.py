#!/usr/bin/env python3
"""Call a running server with the official MCP Python client: list tools, search, open a guide.

    python scripts/smoke_client.py [URL]      # default http://127.0.0.1:8000/mcp
Exit code 0 when every call works.
"""
import asyncio
import json
import sys

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

URL = sys.argv[1] if len(sys.argv) > 1 else 'http://127.0.0.1:8000/mcp'


async def main() -> int:
    async with streamablehttp_client(URL) as (read, write, _):
        async with ClientSession(read, write) as s:
            init = await s.initialize()
            print('server:', init.serverInfo.name)
            tools = sorted(t.name for t in (await s.list_tools()).tools)
            print('tools:', ', '.join(tools))
            assert tools == ['get_guide', 'list_guides', 'search_guides'], tools
            r = await s.call_tool('search_guides', {'query': 'How do I get a SIN as a temporary resident?'})
            found = r.structuredContent
            print('search_guides:', json.dumps(found, ensure_ascii=False)[:300])
            assert not r.isError and found['total'] >= 1, found
            g = await s.call_tool('get_guide', {'url': found['results'][0]['url']})
            print('get_guide:', g.structuredContent['title'], '|', g.structuredContent['url'])
            assert not g.isError
            bad = await s.call_tool('get_guide', {'url': 'https://example.com/elsewhere/'})
            print('get_guide (foreign link) isError:', bad.isError)
            assert bad.isError
    print('SMOKE OK')
    return 0


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
