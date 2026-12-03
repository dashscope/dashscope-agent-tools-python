"""Structural validation of the Claude Code plugin without the claude CLI.

The claude binary is unavailable in some environments (sandbox SIGKILL). This
checks the same invariants `claude plugin validate` would: manifest required
fields + name format, marketplace source resolution, .mcp.json command path
after ${CLAUDE_PLUGIN_ROOT} substitution, and Skill frontmatter.

Run: .venv/bin/python tests/plugin_structure_check.py
"""

import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
PLUGIN = os.path.join(ROOT, "plugin")
errors = []


def check(cond, msg):
    print(f"[{'OK' if cond else 'FAIL'}] {msg}")
    if not cond:
        errors.append(msg)


# 1. plugin manifest -------------------------------------------------------
pj = json.load(open(os.path.join(PLUGIN, ".claude-plugin", "plugin.json")))
check(bool(pj.get("name")), "plugin.json has name")
check(
    re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", pj.get("name", "")) is not None,
    f"name is kebab-case: {pj.get('name')}",
)
check(
    re.fullmatch(r"\d+\.\d+\.\d+", pj.get("version", "")) is not None,
    f"version is semver: {pj.get('version')}",
)
check(bool(pj.get("description")), "plugin.json has description")
uc = pj.get("userConfig", {})
check(
    "api_key" in uc and uc["api_key"].get("sensitive") is True,
    "userConfig.api_key present and sensitive",
)

# 2. marketplace -----------------------------------------------------------
mj = json.load(open(os.path.join(ROOT, ".claude-plugin", "marketplace.json")))
check(bool(mj.get("name")), "marketplace has name")
check(bool(mj.get("owner", {}).get("name")), "marketplace has owner.name")
plugins = mj.get("plugins", [])
check(len(plugins) >= 1, "marketplace lists at least one plugin")
for p in plugins:
    check(
        bool(p.get("name")) and bool(p.get("source")) and bool(p.get("description")),
        f"plugin entry complete: {p.get('name')}",
    )
    src = os.path.normpath(os.path.join(ROOT, p.get("source", "")))
    check(
        os.path.isfile(os.path.join(src, ".claude-plugin", "plugin.json")),
        f"source resolves to a plugin manifest: {p.get('source')} -> {src}",
    )
    check(
        p.get("name") == pj.get("name"),
        "marketplace plugin name matches plugin.json name",
    )

# 3. MCP server config -----------------------------------------------------
mcp = json.load(open(os.path.join(PLUGIN, ".mcp.json")))
servers = mcp.get("mcpServers", {})
check(bool(servers), ".mcp.json has mcpServers")
for sname, s in servers.items():
    cmd = s.get("command", "")
    check(bool(cmd), f"server '{sname}' has command")
    resolved = cmd.replace("${CLAUDE_PLUGIN_ROOT}", PLUGIN)
    # Local-dev form is a path; publish form (uvx) is a bare command on PATH.
    if resolved.startswith(("/", ".")):
        check(
            os.path.isfile(resolved) and os.access(resolved, os.X_OK),
            f"command path exists and is executable: {resolved}",
        )
    env = s.get("env", {})
    for k, v in env.items():
        m = re.fullmatch(r"\$\{user_config\.(\w+)\}", str(v))
        if m:
            check(
                m.group(1) in uc,
                f"env {k} references a valid userConfig key: {m.group(1)}",
            )
    check(
        bool(env.get("DASHSCOPE_ENTRYPOINT")),
        f"server '{sname}' sets DASHSCOPE_ENTRYPOINT (attribution host segment)",
    )

# 4. skills ----------------------------------------------------------------
skills_dir = os.path.join(PLUGIN, "skills")
skills = sorted(
    d for d in os.listdir(skills_dir)
    if os.path.isdir(os.path.join(skills_dir, d))
)
check(len(skills) == 6, f"6 skills present: {skills}")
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
        check(len(text[m.end():].strip()) > 0, f"{sk} has a body")

print()
if errors:
    print(f"PLUGIN_STRUCTURE: FAIL ({len(errors)} issues)")
    sys.exit(1)
print("PLUGIN_STRUCTURE: PASS")