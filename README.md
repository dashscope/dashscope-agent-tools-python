# dashscope-agent-tools

DashScope / 阿里云百炼 capabilities as **MCP tools** for agent hosts (Claude Code,
Codex, and any MCP-capable harness). Every tool is a thin delegation to the
**official [dashscope](https://github.com/aliyun/dashscope-sdk-python) Python
SDK** — HTTP, signing, retries, and async-task polling all live in the SDK.

> Status: local development, **not yet published** to PyPI or any marketplace.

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

## Install in Claude Code (after publish)

Two commands, then enter your API key in the install dialog (stored masked in
secure storage, injected into the MCP server env):

```bash
claude plugin marketplace add <owner>/dashscope-agent-tools-python
claude plugin install dashscope@dashscope-agent-tools
```

The plugin (`plugin/`) ships Skills that tell Claude when to use each tool
(image generation, semantic search, reranking, text-to-speech, transcription,
video generation) plus the MCP server config.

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
claude plugin validate ./plugin
claude --plugin-dir ./plugin        # load the plugin for one session
```

For local plugin runs before PyPI publish, point `plugin/.mcp.json` at the
repo venv binary (`.venv/bin/dashscope-agent-tools`) instead of `uvx`.

## Layout

```
src/dashscope_agent_tools/   # tools.py (SDK delegation), server.py (MCP), errors.py
plugin/                      # Claude Code plugin: manifest, skills, .mcp.json
.claude-plugin/marketplace.json
tests/                       # offline mock tests + real-API smoke
```