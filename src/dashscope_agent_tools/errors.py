"""Error mapping: SDK exceptions -> clean tool errors with actionable hints."""

from dashscope.errors import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    ContentFilterError,
    DashScopeError,
    PermissionDeniedError,
    RateLimitError,
)


class ToolError(ValueError):
    """Raised to the MCP host as an isError tool result."""


def missing_key_error() -> ToolError:
    return ToolError(
        "DASHSCOPE_API_KEY is not set. In Claude Code, run "
        "/plugin configure dashscope and enter your API key; otherwise "
        "export DASHSCOPE_API_KEY before starting the host. "
        "Get a key at https://bailian.console.aliyun.com/ (API-KEY page)."
    )


def map_sdk_error(exc: DashScopeError) -> ToolError:
    detail = (
        f"{exc.message} (code={exc.code}, status={exc.status_code}, "
        f"request_id={exc.request_id})"
    )
    if isinstance(exc, (AuthenticationError, PermissionDeniedError)):
        hint = (
            "The API key was rejected. Check DASHSCOPE_API_KEY "
            "(/plugin configure dashscope in Claude Code) and that the key "
            "has access to this model."
        )
    elif isinstance(exc, RateLimitError):
        hint = "Requests are throttled. Wait a moment and retry."
    elif isinstance(exc, (APITimeoutError, APIConnectionError)):
        hint = (
            "Network error or timeout. For long image tasks, use "
            "submit_image_task then poll get_image_task instead of "
            "generate_image, or raise the timeout."
        )
    elif isinstance(exc, ContentFilterError):
        hint = "The prompt or result was blocked by content moderation. Rephrase it."
    else:
        hint = "See the DashScope error code reference for details."
    return ToolError(f"DashScope API error: {detail}. {hint}")


def job_failure_error(job) -> ToolError:
    output = job.output or {}
    message = job.message or output.get("message") or "task failed"
    code = job.code or output.get("code")
    return ToolError(
        f"Image task {job.task_id} ended with status={job.status}: "
        f"{message} (code={code}, request_id={job.request_id})"
    )