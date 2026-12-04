# DashScope Agent Tools for GitHub Copilot (VS Code + CLI)

Copilot integration reusing the **same published package** as the Claude Code
plugin and OpenCode config (`dashscope-agent-tools` on PyPI). The `plugin/`
directory is packaged as **[Agent Plugins 1.0](https://agent-plugins.org/)** — the
vendor-neutral standard that GitHub Copilot in VS Code, Copilot CLI, and the
Copilot app all read.

`plugin/` is dual-format and both formats coexist:

| Client | Manifest it reads | MCP config | Attribution host |
| :- | :- | :- | :- |
| Claude Code | `.claude-plugin/plugin.json` | `.mcp.json` | `claude-code` |
| Copilot VS Code / CLI / app | `plugin.json` (Agent Plugins `$schema`) | `mcp.json` | `copilot` |

A root `plugin.json` declaring the Agent Plugins `$schema` takes precedence over
`.claude-plugin/plugin.json` for Copilot, so Copilot loads `mcp.json` + `skills/`
while Claude Code keeps using its own format. The six skills in `plugin/skills/`
are shared by both.

## Prerequisites

- [uv](https://docs.astral.sh/uv/) with `uvx` on PATH.
- `export DASHSCOPE_API_KEY=...` in the shell that launches Copilot (see
  [Credentials](#credentials)).

## Install — Copilot CLI

Via the marketplace (the catalog at `.claude-plugin/marketplace.json` is
discovered by Copilot CLI too):

```bash
copilot plugin marketplace add dashscope/dashscope-agent-tools-python
copilot plugin install dashscope@dashscope-agent-tools
```

Or install directly from the repo subdirectory / a local checkout:

```bash
copilot plugin install dashscope/dashscope-agent-tools-python:plugin
# or, from a local clone:
copilot plugin install ./plugin
```

Manage with `copilot plugin list | enable | disable | update | uninstall`.
Installed plugins live under `~/.copilot/installed-plugins/`; VS Code
auto-discovers them.

## Install — VS Code

Enable `chat.plugins.enabled`, then either:

- **Marketplace**: add `dashscope/dashscope-agent-tools-python` to
  `chat.plugins.marketplaces`, open **Chat: Open Customizations → Plugins →
  Browse**, and install `dashscope`; or
- **One-click deep link**:
  `vscode://chat-plugin/install?source=dashscope%2Fdashscope-agent-tools-python&plugin=dashscope`; or
- **Local dev**: register the plugin directory with `chat.pluginLocations`
  (`{ "/abs/path/to/repo/plugin": true }`), or **Chat: Install Plugin from
  Source** with the local `plugin/` folder.

Use the **Copilot** harness. Verify under **Customizations → Plugins** that
`dashscope` is listed and enabled, and its MCP server appears under
**MCP Servers**.

## Credentials

Agent Plugins 1.0 defines **no portable credential field** — authentication is
client-managed, so `mcp.json` deliberately does not contain the key. Make
`DASHSCOPE_API_KEY` available to the host process (export it in the shell before
launching `copilot` / VS Code) so the bundled `uvx dashscope-agent-tools` server
inherits it. If your host does not propagate shell env to plugin MCP servers, set
`DASHSCOPE_API_KEY` in the host's MCP server environment settings. Never hardcode
the key in `mcp.json`.

## Attribution

`mcp.json` sets `DASHSCOPE_ENTRYPOINT=copilot`, so each request carries
`x-dashscope-integration: python-plugin/<version>/copilot`.

## Skills and tools

The six host-agnostic skills (`generate-image`, `semantic-search`, `rerank`,
`text-to-speech`, `transcribe-audio`, `generate-video`) load from `skills/`
automatically and appear in **Configure Skills** / the `/` menu. The `dashscope`
MCP server exposes the 13 tools (`embed_text`, `generate_image`, ...).

## Validation status

- Package shape: `tests/copilot_structure_check.py` (offline) — Agent Plugins
  manifest + `mcp.json` + shared skills + marketplace compatibility.
- The exact `uvx dashscope-agent-tools` command in `mcp.json` is proven over MCP
  stdio (13 tools + real `embed_text` + missing-key path) with
  `DASHSCOPE_ENTRYPOINT=copilot`.
- **Live Copilot host verification is pending** — neither `copilot` nor VS Code
  is installed in the build environment. On a real install, confirm separately
  for each end: plugin install, server startup, **key propagation into the
  plugin subprocess**, and a tool call. Do not extrapolate one end to the other.
  The Agent Plugins mechanism is new; if it changes, degrade rather than block.