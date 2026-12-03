"""Stdio MCP server entry: exposes the tools to any MCP-capable host."""

from mcp.server.fastmcp import FastMCP

from . import tools

mcp = FastMCP("dashscope-agent-tools")

for _fn in (
    tools.embed_text,
    tools.semantic_search,
    tools.rerank_documents,
    tools.generate_image,
    tools.submit_image_task,
    tools.get_image_task,
    tools.cancel_image_task,
    tools.synthesize_speech,
    tools.transcribe_audio,
    tools.generate_video,
    tools.submit_video_task,
    tools.get_video_task,
    tools.cancel_video_task,
):
    mcp.tool()(_fn)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()