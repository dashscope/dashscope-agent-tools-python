# DashScope MCP server for OpenCode

OpenCode integration reusing the **same published package** as the Claude Code
plugin (`dashscope-agent-tools` on PyPI). This is an **MCP config integration**,
not a native OpenCode plugin.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) with `uvx` on PATH.
- A DashScope API key exported in your shell: `export DASHSCOPE_API_KEY=...`.

## Setup

Merge the `mcp.servers.dashscope` block from [`opencode.jsonc`](./opencode.jsonc)
into your project `opencode.jsonc`, or the global
`~/.config/opencode/opencode.jsonc`. The server entry is:

```jsonc
"dashscope": {
  "type": "local",
  "command": ["uvx", "dashscope-agent-tools"],
  "environment": {
    "DASHSCOPE_API_KEY": "{env:DASHSCOPE_API_KEY}",
    "DASHSCOPE_ENTRYPOINT": "opencode"
  },
  "protocol": "legacy"
}
```

- `{env:DASHSCOPE_API_KEY}` pulls the key from your shell env (OpenCode's
  substitution syntax — `$NAME` is **not** expanded). Never hardcode the key.
- `protocol: "legacy"` skips OpenCode's `2026-07-28` probe; our server speaks
  classic MCP `initialize` (mcp 1.x), so legacy avoids startup overhead.

Verify: `opencode mcp list` should show `dashscope` connected. Inside OpenCode,
`/mcps` lists it and tools appear as `dashscope_<tool>` (e.g.
`dashscope_embed_text`, `dashscope_generate_image`).

## Skills (optional)

The six host-agnostic skills in [`plugin/skills/`](../../plugin/skills) guide when
to use each tool. Either:

- add the repo's `plugin/skills` to the `skills` array in your `opencode.jsonc`
  (relative paths resolve from the OpenCode working directory), or
- copy `plugin/skills/*` into your project's `.opencode/skills/`.

OpenCode also auto-discovers `.claude/skills` and `.agents/skills`. Skill IDs are
the directory names (`generate-image`, `semantic-search`, `rerank`,
`text-to-speech`, `transcribe-audio`, `generate-video`).

## Attribution

`DASHSCOPE_ENTRYPOINT=opencode` makes the server send
`x-dashscope-integration: python-plugin/<version>/opencode` on each request.

## Validation status

- Config shape: `tests/opencode_structure_check.py` (offline).
- The exact `uvx dashscope-agent-tools` command is proven over MCP stdio
  (13 tools + real `embed_text` + missing-key path) with
  `DASHSCOPE_ENTRYPOINT=opencode`.
- **Live OpenCode host verification is pending** — OpenCode is not installed in
  the build environment. Run `opencode mcp list` on your machine to confirm.