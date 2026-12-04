"""Structural validation of the OpenCode MCP config without the opencode CLI.

opencode is unavailable in some environments. This checks the same invariants
the host would enforce: opencode.jsonc parses (string-aware comment stripping so
`//` inside https:// URLs is not a comment), mcp.servers.dashscope shape, the
{env:...} key substitution, attribution host segment, legacy protocol, and that
the skills array resolves to the shared host-agnostic skills.

Run: .venv/bin/python tests/opencode_structure_check.py
"""

import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
CONFIG = os.path.join(ROOT, "hosts", "opencode", "opencode.jsonc")
errors = []


def check(cond, msg):
    print(f"[{'OK' if cond else 'FAIL'}] {msg}")
    if not cond:
        errors.append(msg)


def strip_jsonc(text):
    """Remove // and /* */ comments and trailing commas, but never inside strings."""
    out = []
    i, n = 0, len(text)
    in_str = False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i = min(i + 2, n)
            continue
        if c == ",":
            j = i + 1
            while j < n and text[j] in " \t\r\n":
                j += 1
            if j < n and text[j] in "}]":
                i += 1
                continue
        out.append(c)
        i += 1
    return "".join(out)


# 1. config parses ---------------------------------------------------------
check(os.path.isfile(CONFIG), "hosts/opencode/opencode.jsonc exists")
raw = open(CONFIG, encoding="utf-8").read()
cfg = json.loads(strip_jsonc(raw))
check(isinstance(cfg, dict), "opencode.jsonc parses to an object")

# 2. schema ----------------------------------------------------------------
check(
    cfg.get("$schema") == "https://opencode.ai/config.json",
    f"$schema is the OpenCode config schema: {cfg.get('$schema')}",
)

# 3. mcp.servers.dashscope -------------------------------------------------
servers = cfg.get("mcp", {}).get("servers", {})
check("dashscope" in servers, "mcp.servers.dashscope present (V2 nesting)")
s = servers.get("dashscope", {})
check(s.get("type") == "local", f"server type is local: {s.get('type')}")
check(
    s.get("command") == ["uvx", "dashscope-agent-tools"],
    f"command is the published uvx form: {s.get('command')}",
)
env = s.get("environment", {})
check(
    env.get("DASHSCOPE_API_KEY") == "{env:DASHSCOPE_API_KEY}",
    "API key uses {env:...} substitution (not a hardcoded key, not $NAME)",
)
check(
    env.get("DASHSCOPE_ENTRYPOINT") == "opencode",
    f"attribution host segment is opencode: {env.get('DASHSCOPE_ENTRYPOINT')}",
)
check(
    s.get("protocol") == "legacy",
    f"protocol legacy (mcp 1.x skips the 2026-07-28 probe): {s.get('protocol')}",
)
check(
    "DASHSCOPE_API_KEY" not in raw or "{env:DASHSCOPE_API_KEY}" in raw,
    "no literal API key value committed in the config",
)

# 4. skills resolve to the shared host-agnostic skills ---------------------
skills = cfg.get("skills", [])
check(isinstance(skills, list) and len(skills) >= 1, "skills array present")
for entry in skills:
    # OpenCode resolves relative skill paths from the working directory (repo
    # root when run from the repo), not from the config file's location.
    resolved = os.path.normpath(os.path.join(ROOT, entry))
    check(os.path.isdir(resolved), f"skills path resolves to a dir: {entry} -> {resolved}")
    if not os.path.isdir(resolved):
        continue
    subs = sorted(
        d for d in os.listdir(resolved)
        if os.path.isdir(os.path.join(resolved, d))
    )
    check(len(subs) == 6, f"6 shared skills found: {subs}")
    for sk in subs:
        path = os.path.join(resolved, sk, "SKILL.md")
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
                f"{sk} frontmatter has non-empty description (OpenCode discovery)",
            )
        check(
            re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", sk) is not None,
            f"{sk} is a valid kebab-case skill id",
        )

print()
if errors:
    print(f"OPENCODE_STRUCTURE: FAIL ({len(errors)} issues)")
    sys.exit(1)
print("OPENCODE_STRUCTURE: PASS")