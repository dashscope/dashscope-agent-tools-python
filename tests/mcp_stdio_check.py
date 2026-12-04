"""Host-side proof: drive the MCP server over stdio like an agent host would.

Proves the full chain host -> MCP protocol -> server -> official SDK -> API,
without needing the claude CLI. Reads the key at runtime; never writes it.

Run: .venv/bin/python tests/mcp_stdio_check.py
Prove the published uvx command form (OpenCode/Copilot hosts) with:
  DAT_MCP_SERVER=uvx DAT_MCP_ARGS=dashscope-agent-tools \
  DASHSCOPE_ENTRYPOINT=opencode .venv/bin/python tests/mcp_stdio_check.py
"""

import asyncio
import os
import shlex
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

SERVER = os.environ.get("DAT_MCP_SERVER") or os.path.abspath(
    os.path.join(
        os.path.dirname(__file__), "..", ".venv", "bin", "dashscope-agent-tools"
    )
)
ARGS = shlex.split(os.environ.get("DAT_MCP_ARGS", ""))
EXPECTED = {
    "embed_text", "semantic_search", "rerank_documents", "generate_image",
    "submit_image_task", "get_image_task", "cancel_image_task",
    "synthesize_speech", "transcribe_audio",
    "generate_video", "submit_video_task", "get_video_task", "cancel_video_task",
}


def get_key():
    k = os.environ.get("DASHSCOPE_API_KEY")
    if k:
        return k.strip()
    p = os.path.expanduser("~/.dashscope_smoke_key")
    if os.path.exists(p):
        return open(p).read().strip()
    sys.exit("NO API KEY")


async def check(with_key: bool):
    env = dict(os.environ)
    env.pop("DASHSCOPE_API_KEY", None)
    if with_key:
        env["DASHSCOPE_API_KEY"] = get_key()
    params = StdioServerParameters(command=SERVER, args=ARGS, env=env)
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as session:
            await session.initialize()
            listed = await session.list_tools()
            names = {t.name for t in listed.tools}
            assert names == EXPECTED, f"tool mismatch: {names ^ EXPECTED}"
            print(f"[OK] list_tools: {len(names)} tools {sorted(names)}")

            res = await session.call_tool(
                "embed_text", {"texts": ["hello world"], "dimension": 512}
            )
            text = res.content[0].text if res.content else ""
            if with_key:
                assert not res.isError, f"expected success, got: {text}"
                assert "request_id" in text, text
                print(f"[OK] call_tool embed_text (real API): {text[:120]}")
            else:
                assert res.isError, "expected isError when key missing"
                assert "/plugin configure" in text, text
                print(f"[OK] missing-key error path: {text[:120]}")


async def main():
    await check(with_key=True)
    await check(with_key=False)
    print("MCP_STDIO_CHECK: PASS")


asyncio.run(main())