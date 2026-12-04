"""Structural validation of the Copilot (Agent Plugins 1.0) package offline.

Neither copilot nor VS Code is installed in some environments. This checks the
invariants those hosts enforce: the root Agent Plugins manifest (closed schema,
canonical $schema, name constraints), the portable mcp.json (closed envelope,
stdio transport, uvx command, copilot attribution, no hardcoded credential), the
shared skills, marketplace discoverability, and coexistence with the Claude
format.

Run: .venv/bin/python tests/copilot_structure_check.py
"""

import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PLUGIN = os.path.join(ROOT, "plugin")
errors = []

PLUGIN_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json"
MCP_SCHEMA = "https://agent-plugins.org/schemas/1.0.0/mcp.schema.json"
ALLOWED_MANIFEST = {
    "$schema", "name", "version", "description", "author", "homepage",
    "repository", "license", "keywords", "extensions",
}


def check(cond, msg):
    print(f"[{'OK' if cond else 'FAIL'}] {msg}")
    if not cond:
        errors.append(msg)


def schema_version(url):
    m = re.search(r"/schemas/([^/]+)/", url or "")
    return m.group(1) if m else None


# 1. Agent Plugins manifest (root plugin.json) -----------------------------
pj_path = os.path.join(PLUGIN, "plugin.json")
check(os.path.isfile(pj_path), "plugin/plugin.json exists (Agent Plugins root manifest)")
pj = json.load(open(pj_path))
check(pj.get("$schema") == PLUGIN_SCHEMA, f"$schema is canonical Agent Plugins 1.0: {pj.get('$schema')}")
name = pj.get("name", "")
check(bool(name), "manifest has name")
check(1 <= len(name) <= 64, f"name length 1..64: {len(name)}")
check(
    re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]*[a-z0-9])?", name) is not None,
    f"name is lowercase ascii/digits/hyphen/period, alnum start+end: {name}",
)
check("--" not in name and ".." not in name, "name has no '--' or '..'")
check(bool(pj.get("description")), "manifest has description")
check(
    re.fullmatch(r"\d+\.\d+\.\d+", pj.get("version", "")) is not None,
    f"version is semver: {pj.get('version')}",
)
unknown = set(pj) - ALLOWED_MANIFEST
check(not unknown, f"closed manifest schema: no unknown top-level fields {sorted(unknown)}")
check(
    "displayName" not in pj and "userConfig" not in pj,
    "Claude-only fields (displayName/userConfig) not leaked into Agent Plugins manifest",
)

# 2. portable mcp.json -----------------------------------------------------
mcp_path = os.path.join(PLUGIN, "mcp.json")
check(os.path.isfile(mcp_path), "plugin/mcp.json exists (portable MCP config)")
mcp_raw = open(mcp_path, encoding="utf-8").read()
mcp = json.loads(mcp_raw)
check(mcp.get("$schema") == MCP_SCHEMA, f"mcp $schema is canonical Agent Plugins mcp 1.0: {mcp.get('$schema')}")
check(
    schema_version(mcp.get("$schema")) == schema_version(pj.get("$schema")),
    "mcp.json schema version matches plugin.json schema version",
)
check(set(mcp) == {"$schema", "mcpServers"}, f"closed mcp envelope: top-level only $schema+mcpServers {sorted(set(mcp))}")
servers = mcp.get("mcpServers", {})
check("dashscope" in servers, "mcpServers.dashscope present")
s = servers.get("dashscope", {})
check(s.get("type") == "stdio", f"transport type stdio: {s.get('type')}")
check(s.get("command") == "uvx", f"command is the bare published uvx token: {s.get('command')}")
check(s.get("args") == ["dashscope-agent-tools"], f"args run the published package: {s.get('args')}")
env = s.get("env", {})
check(env.get("DASHSCOPE_ENTRYPOINT") == "copilot", f"attribution host segment copilot: {env.get('DASHSCOPE_ENTRYPOINT')}")
check("DASHSCOPE_API_KEY" not in env, "no credential field in portable mcp.json (auth is client-managed)")
check(re.search(r"sk-[A-Za-z0-9]{16,}", mcp_raw) is None, "no hardcoded API key literal in mcp.json")

# 3. shared skills (Agent Skills format) -----------------------------------
skills_dir = os.path.join(PLUGIN, "skills")
skills = sorted(
    d for d in os.listdir(skills_dir)
    if os.path.isdir(os.path.join(skills_dir, d))
)
check(len(skills) == 6, f"6 shared skills present: {skills}")
for sk in skills:
    path = os.path.join(skills_dir, sk, "SKILL.md")
    check(os.path.isfile(path), f"{sk}/SKILL.md exists")
    if not os.path.isfile(path):
        continue
    text = open(path, encoding="utf-8").read()
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    check(m is not None, f"{sk} has YAML frontmatter")
    if m:
        dm = re.search(r"^description:\s*(.+)$", m.group(1), re.M)
        check(
            dm is not None and len(dm.group(1).strip()) > 0,
            f"{sk} frontmatter has non-empty description",
        )

# 4. marketplace discoverable by Copilot CLI -------------------------------
# Copilot CLI checks .claude-plugin/marketplace.json among other locations.
mj_path = os.path.join(ROOT, ".claude-plugin", "marketplace.json")
check(os.path.isfile(mj_path), ".claude-plugin/marketplace.json exists (Copilot CLI reads this location)")
mj = json.load(open(mj_path))
check(bool(mj.get("name")), "marketplace has name")
check(bool(mj.get("owner", {}).get("name")), "marketplace has owner.name")
entries = mj.get("plugins", [])
check(len(entries) >= 1, "marketplace lists at least one plugin")
for p in entries:
    src = os.path.normpath(os.path.join(ROOT, p.get("source", "")))
    check(
        os.path.isfile(os.path.join(src, "plugin.json")),
        f"source resolves to a dir with a root Agent Plugins manifest: {p.get('source')} -> {src}",
    )
    check(p.get("name") == name, "marketplace plugin name matches manifest name")

# 5. coexistence with the Claude format ------------------------------------
check(
    os.path.isfile(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")),
    "Claude-format manifest still present (dual-format coexistence)",
)
claude_mcp = json.load(open(os.path.join(PLUGIN, ".mcp.json")))
cs = claude_mcp.get("mcpServers", {}).get("dashscope", {})
check(
    cs.get("env", {}).get("DASHSCOPE_ENTRYPOINT") == "claude-code",
    "Claude .mcp.json keeps its own claude-code attribution (unchanged)",
)

print()
if errors:
    print(f"COPILOT_STRUCTURE: FAIL ({len(errors)} issues)")
    sys.exit(1)
print("COPILOT_STRUCTURE: PASS")