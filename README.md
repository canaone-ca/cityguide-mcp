![cityguide-mcp](assets/banner.png)

# cityguide-mcp

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-canaone-ca-cityguide-mcp-f5e72b06/badge.svg)](https://www.tensorblock.co/mcp/servers/github-canaone-ca-cityguide-mcp-f5e72b06)

Let ChatGPT and Claude search your city guides and link readers to the page that answers their question.

**[Run the live demo locally](#run-it-one-command)** · [See sample results](docs/example.png) · [Browse example guides](examples/canada-one/content/)

[![Code MIT](https://img.shields.io/badge/Code-MIT-156457)](LICENSE) [![Examples CC BY 4.0](https://img.shields.io/badge/Examples-CC%20BY%204.0-156457)](examples/canada-one/LICENSE) [![Release v1.1.0](https://img.shields.io/badge/Release-v1.1.0-0E3B3B)](https://github.com/canaone-ca/cityguide-mcp/releases/tag/v1.1.0)

![Search results from the bundled city guides](assets/demo.png)

## Run it (one command)

You need Python 3.11 or newer.

```bash
git clone https://github.com/canaone-ca/cityguide-mcp.git && cd cityguide-mcp && ./run.sh
```

`run.sh` creates a virtual environment on the first run, installs the requirements, builds the search index and serves the example at `http://127.0.0.1:8000/mcp`. Nothing else is needed: no database, no API keys, no connection to any website.

In a second terminal, open the repository folder and run the bundled demo. The client searches for a guide, opens the result and prints its link.

```bash
.venv/bin/python scripts/smoke_client.py http://127.0.0.1:8000/mcp
# ... SMOKE OK
```

Or open it in the [MCP Inspector](https://modelcontextprotocol.io/docs/tools/inspector) (Node.js required):

```bash
npx @modelcontextprotocol/inspector --server-url http://127.0.0.1:8000/mcp --transport http
```

### What you can ask

cityguide-mcp is a small, read-only [MCP](https://modelcontextprotocol.io/) server. Point it at a folder of Markdown or JSON guides and an AI assistant can search them, open them and quote them with a link to the page on your site. If your guides have nothing on a topic, the search returns nothing, so the assistant can say so instead of guessing.

Questions it answers from the bundled example:

- *How do I get from Calgary airport to downtown by bus?*
- *How do I get a SIN as a temporary resident?*
- *What is the fine for parking on a snow route in Winnipeg?*

[Canada One](https://canaone.ca/) publishes Russian and English guides for newcomers to Canada. Six of them ship here as the example, in both languages.

### With Docker

```bash
docker build -t cityguide-mcp . && docker run --rm -p 127.0.0.1:8000:8000 cityguide-mcp
```

To serve your own city, mount your folder and point `CITYGUIDE_CONFIG` at it:

```bash
docker run --rm -p 127.0.0.1:8000:8000 -v "$PWD/my-city:/guide" -e CITYGUIDE_CONFIG=/guide/config.toml cityguide-mcp
```

## What the assistant gets

- `search_guides`: find guides by question, with optional language, city and section filters;
- `get_guide`: open one guide with its text, update date, sources and link (long guides come in parts);
- `list_guides`: browse all guides by city and section.

## Add your city

1. Copy `examples/canada-one` to a new folder, for example `my-city/`, and delete its `content` and `LICENSE`.
2. Edit `my-city/config.toml`:
   - `[site]`: the name, your website address (`base_url`) and a one-line description;
   - `[languages]`: the language codes you publish;
   - `[[cities]]` and `[[sections]]`: the keys you use in your guides, and their display names;
   - `[search]`: optional synonyms and stop words for your languages.
3. Put guides into `my-city/content/<lang>/`, one Markdown file per guide:

   ```markdown
   ---
   title: Getting a library card
   description: Who can get a card, what to bring, and what it costs.
   url: /en/services/library-card/
   updated: 2026-11-30
   cities: my-city
   section: services
   sources:
     - City library. Library cards. example.org, 2026.
     - City library. Fees and fines. example.org, 2026.
   ---
   The text of the guide in Markdown.
   ```

   `url` is the path of the same guide on your website; the server joins it with `base_url`. You can also keep guides in JSON files (one object or a list) with the same fields plus `body`: the Russian guides in `examples/canada-one/content/ru/guides.json` are stored that way.
4. Run it:

   ```bash
   ./run.sh --config my-city/config.toml
   ```

The server builds the index when it starts, if the index is missing or older than your content. You can also build it yourself with `python -m cityguide_mcp.index --config my-city/config.toml`; a running server picks up a rebuilt index without a restart. The build checks every guide: a missing title or url, an unknown city or section, a bad date or a duplicate url stops it with the file name.

## Connect an AI assistant

ChatGPT and the Claude apps connect to your server from the internet, so it needs a **public HTTPS address**, for example `https://guide.example.org/mcp` behind your web server or a tunnel. Add that host name to `allowed_hosts` in the config, or set it in `CITYGUIDE_ALLOWED_HOSTS`, for example `guide.example.org`. The server rejects requests with an unknown `Host` header to protect against DNS rebinding.

### ChatGPT

From the OpenAI guide [Add custom MCP server](https://developers.openai.com/api/docs/guides/developer-mode):

1. Open [ChatGPT Plugins](https://chatgpt.com/plugins).
2. Select the plus button, then **Add custom MCP server**.
3. Enter a name. Under **Connection**, enter your **Server URL** with the `/mcp` path.
4. For authentication, choose **No authentication**.
5. Review the risk warning and select **I understand and want to continue**, then **Create as a plugin**.
6. Install the plugin, then type `@` in a chat and pick it.

Workspace permissions apply. See also [Connect and test your plugin](https://developers.openai.com/apps-sdk/deploy/connect-chatgpt).

### Claude (claude.ai and Claude Desktop)

From [Get started with custom connectors using remote MCP](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp):

1. Open [claude.ai/customize/connectors](https://claude.ai/customize/connectors).
2. Click **+ Add**, then **Add custom connector**.
3. Enter the server URL, including `/mcp`, and click **Continue**.
4. Under **Sign-in method**, choose **No sign-in**, then click **Add**.
5. In a chat, use **+** → **Connectors** to turn it on.

Claude connects from Anthropic's cloud, so the address must be public and served on the standard HTTPS port 443. On Team and Enterprise plans, an owner adds the connector under **Organization settings → Connectors**.

### Claude Code

From the [Claude Code MCP docs](https://code.claude.com/docs/en/mcp). This also works with a local address:

```bash
claude mcp add --transport http cityguide http://127.0.0.1:8000/mcp
```

### Local clients over stdio

With `--stdio` the client starts the server itself and talks to it over standard input and output. No port is opened. Run `./run.sh` once first so that the virtual environment exists, then use the full path in your client's settings:

```json
{
  "mcpServers": {
    "cityguide": { "command": "/path/to/cityguide-mcp/run.sh", "args": ["--stdio"] }
  }
}
```

The same with Docker:

```json
{
  "mcpServers": {
    "cityguide": { "command": "docker", "args": ["run", "-i", "--rm", "cityguide-mcp", "python", "-m", "cityguide_mcp.server", "--stdio"] }
  }
}
```

## Tests

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
```

The tests cover content validation, search ranking (including the three questions above), all three tools in process, and full Streamable HTTP and stdio round trips with the official MCP client.

## What this server does not do

- It does not write anything and has no accounts or sign-in.
- It does not call your website or database. It reads only its own index file.
- It does not log the text of queries. It logs only the tool name and the number of results.
- It has no built-in rate limiting. Put it behind your usual reverse proxy if you expose it publicly.

## Security

Report vulnerabilities by email: see [SECURITY.md](SECURITY.md).

## License

- Code: MIT, see [LICENSE](LICENSE).
- Example guides in `examples/canada-one/content`: © Canada One, [CC BY 4.0](examples/canada-one/LICENSE). You may reuse them with attribution: name Canada One and link to the original page (each guide's `url` on https://canaone.ca).
