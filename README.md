# dashscope-agent-tools

DashScope / 阿里云百炼 capabilities as **MCP tools** for agent hosts (Claude Code,
OpenCode, GitHub Copilot, Codex, and any MCP-capable harness). Every tool is a thin
delegation to the **official [dashscope](https://github.com/aliyun/dashscope-sdk-python)
Python SDK** — HTTP, signing, retries, and async-task polling all live in the SDK.

> Status: published on PyPI as
> [`dashscope-agent-tools`](https://pypi.org/project/dashscope-agent-tools/)
> (0.1.0). Ships a Claude Code plugin, an OpenCode MCP config, and an
> [Agent Plugins 1.0](https://agent-plugins.org/) package for GitHub Copilot.

## v1 capabilities

| Capability | Tools | SDK entry |
| :- | :- | :- |
| Embeddings | `embed_text`, `semantic_search` | `client.embeddings.create` |
| Rerank | `rerank_documents` | `client.rerank.create` |
| Image generation | `generate_image`, `submit_image_task`, `get_image_task`, `cancel_image_task` | `client.images.generate` / `client.images.jobs.*` |
| Speech synthesis (TTS) | `synthesize_speech` | `client.audio.tts.http.synthesize` |
| Speech recognition (ASR) | `transcribe_audio` | `client.audio.asr.transcribe` |
| Video generation | `generate_video`, `submit_video_task`, `get_video_task`, `cancel_video_task` | `client.videos.generate` / `client.videos.jobs.*` |

Default models: `text-embedding-v4`, `gte-rerank-v2`, `wan2.2-t2i-flash`,
`cosyvoice-v2` (voice `longxiaochun_v2`), `qwen-audio-3.1-asr-flash-filetrans`,
`wan2.2-t2v-plus`.

Image URLs are valid for 24 hours; TTS `audio_url` and video `video_url` are
temporary (see `expires_at`) — download them to keep the media. ASR returns a
per-file `transcription_url` (a JSON document); fetch it for the recognized text.

## Credentials

The server reads `DASHSCOPE_API_KEY` from its environment. Get a key at the
[Bailian console](https://bailian.console.aliyun.com/) (API-KEY page).

## Install in Claude Code

Two commands, then enter your API key in the install dialog (stored masked in
secure storage, injected into the MCP server env):

```bash
claude plugin marketplace add dashscope/dashscope-agent-tools-python
claude plugin install dashscope@dashscope-agent-tools
```

The plugin (`plugin/`) ships Skills that tell Claude when to use each tool
(image generation, semantic search, reranking, text-to-speech, transcription,
video generation) plus the MCP server config.

## Install in OpenCode

OpenCode reuses the same published package via an MCP config (not a native
plugin). Merge `mcp.servers.dashscope` from
[`hosts/opencode/opencode.jsonc`](hosts/opencode/opencode.jsonc) into your project
or global `~/.config/opencode/opencode.jsonc`:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "dashscope": {
        "type": "local",
        "command": ["uvx", "dashscope-agent-tools"],
        "environment": {
          "DASHSCOPE_API_KEY": "{env:DASHSCOPE_API_KEY}",
          "DASHSCOPE_ENTRYPOINT": "opencode"
        },
        "protocol": "legacy"
      }
    }
  }
}
```

`export DASHSCOPE_API_KEY=...` in your shell — `{env:...}` pulls it in (OpenCode
does not expand `$NAME`). `protocol: "legacy"` skips the `2026-07-28` probe for
our mcp 1.x server. Verify with `opencode mcp list`; tools appear as
`dashscope_<tool>`. The six host-agnostic skills in `plugin/skills/` can be added
via the config `skills` array or copied into `.opencode/skills/`. See
[`hosts/opencode/README.md`](hosts/opencode/README.md) for details.

## Install in GitHub Copilot (VS Code + CLI)

The `plugin/` directory is also an **[Agent Plugins 1.0](https://agent-plugins.org/)**
package (root `plugin.json` + `mcp.json` + the same `skills/`), the portable
standard Copilot in VS Code, Copilot CLI, and the Copilot app all read. It
coexists with the Claude format — Copilot loads `mcp.json` (`uvx
dashscope-agent-tools`, `DASHSCOPE_ENTRYPOINT=copilot`), Claude Code keeps
`.claude-plugin/` + `.mcp.json`.

Copilot CLI (the `.claude-plugin/marketplace.json` catalog is discovered here too):

```bash
copilot plugin marketplace add dashscope/dashscope-agent-tools-python
copilot plugin install dashscope@dashscope-agent-tools
# or directly: copilot plugin install dashscope/dashscope-agent-tools-python:plugin
```

VS Code: enable `chat.plugins.enabled`, add the marketplace to
`chat.plugins.marketplaces`, then install `dashscope` from **Customizations →
Plugins**; or register a local checkout via `chat.pluginLocations`.

Agent Plugins 1.0 has no portable credential field, so `export DASHSCOPE_API_KEY`
in the shell that launches Copilot — the bundled server inherits it (auth is
client-managed). See [`hosts/copilot/README.md`](hosts/copilot/README.md).

## Other MCP hosts

The package is a plain stdio MCP server — no Claude-specific code. Generic
config (Claude Desktop, Cursor, Cline, OpenClaw, ...):

```json
{
  "mcpServers": {
    "dashscope": {
      "command": "uvx",
      "args": ["dashscope-agent-tools"],
      "env": { "DASHSCOPE_API_KEY": "sk-..." }
    }
  }
}
```

Codex (`~/.codex/config.toml`):

```toml
[mcp_servers.dashscope]
command = "uvx"
args = ["dashscope-agent-tools"]
```

Without `uv`, use `pip install dashscope-agent-tools` and set
`command` to `dashscope-agent-tools` (or `python -m dashscope_agent_tools`).

## Development

```bash
uv venv --python 3.12 .venv
uv pip install -p .venv/bin/python -e ".[dev]"
.venv/bin/pytest tests/ -q          # offline tests, mocked SDK
.venv/bin/python tests/smoke_real.py  # real API smoke (needs DASHSCOPE_API_KEY)
# video render is billed and opt-in: DASHSCOPE_SMOKE_VIDEO=1 .venv/bin/python tests/smoke_real.py
.venv/bin/python tests/plugin_structure_check.py  # plugin structure (no claude CLI needed)
.venv/bin/python tests/opencode_structure_check.py  # OpenCode config (no opencode CLI needed)
.venv/bin/python tests/copilot_structure_check.py   # Agent Plugins package (no copilot CLI needed)
.venv/bin/python tests/mcp_stdio_check.py           # drive the server over MCP stdio
# prove the published uvx command form with a host's attribution, e.g.:
DAT_MCP_SERVER=uvx DAT_MCP_ARGS=dashscope-agent-tools DASHSCOPE_ENTRYPOINT=opencode \
  .venv/bin/python tests/mcp_stdio_check.py
claude plugin validate ./plugin
claude --plugin-dir ./plugin        # load the plugin for one session
```

For local plugin runs before PyPI publish, point `plugin/.mcp.json` at the
repo venv binary (`.venv/bin/dashscope-agent-tools`) instead of `uvx`.

## Layout

```
src/dashscope_agent_tools/   # tools.py (SDK delegation), server.py (MCP), errors.py
plugin/                      # dual-format: Claude (.claude-plugin/, .mcp.json)
                             #   + Agent Plugins 1.0 (plugin.json, mcp.json); shared skills/
hosts/opencode/              # OpenCode MCP config + README (reuses plugin/skills)
hosts/copilot/               # Copilot VS Code/CLI install guide (Agent Plugins package)
.claude-plugin/marketplace.json
tests/                       # offline mock tests + real-API smoke + structure checks
```