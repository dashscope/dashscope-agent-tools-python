"""Tool implementations: thin delegation to the official dashscope SDK.

Every capability here is a few lines around ``client.embeddings`` /
``client.rerank`` / ``client.images``; HTTP, signing, retries, async-task
polling and error parsing all live in the SDK.
"""

import json
import math
import os
from typing import Any, Dict, List, Optional

import dashscope
from dashscope.errors import DashScopeError

from . import __version__
from .errors import ToolError, job_failure_error, map_sdk_error, missing_key_error

DEFAULT_EMBED_MODEL = "text-embedding-v4"
DEFAULT_RERANK_MODEL = "gte-rerank-v2"
DEFAULT_IMAGE_MODEL = "wan2.2-t2i-flash"
DEFAULT_IMAGE_SIZE = "1024*1024"
DEFAULT_TTS_MODEL = "cosyvoice-v2"
DEFAULT_TTS_VOICE = "longxiaochun_v2"
DEFAULT_ASR_MODEL = "qwen-audio-3.1-asr-flash-filetrans"
DEFAULT_VIDEO_MODEL = "wan2.2-t2v-plus"

# Request attribution (tracker §7.1): integration self-report + host entrypoint.
# The entrypoint comes only from launch config (plugin .mcp.json env), never
# guessed from model name or user input.
INTEGRATION = "python-plugin"

_client = None


def get_client():
    global _client
    if _client is None:
        key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
        if not key:
            raise missing_key_error()
        _client = dashscope.Client(
            api_key=key,
            user_agent_suffix=f"dashscope-agent-tools/{__version__}",
        )
    return _client


def _attribution_headers() -> Dict[str, str]:
    # tracker §7.1: the SDK's own x-dashscope-sdk-client (python-sdk/version/
    # module2) stays untouched. One new header carries this layer's identity,
    # mirroring sdk-client's client/version/module form:
    # python-plugin/<version>/<host>. The host segment comes only from launch
    # config (plugin .mcp.json env), never guessed; omitted when unknown.
    host = os.environ.get("DASHSCOPE_ENTRYPOINT", "").strip()
    value = f"{INTEGRATION}/{__version__}"
    if host:
        value = f"{value}/{host}"
    return {"x-dashscope-integration": value}


def _call(fn, **kwargs):
    headers = _attribution_headers()
    caller = kwargs.get("extra_headers")
    if caller:
        headers.update(caller)
    kwargs["extra_headers"] = headers
    try:
        return fn(**kwargs)
    except DashScopeError as exc:
        raise map_sdk_error(exc) from exc


def _job_dict(job) -> Dict[str, Any]:
    data: Dict[str, Any] = {
        "request_id": job.request_id,
        "task_id": job.task_id,
        "status": job.status,
    }
    if job.succeeded:
        if job.image_urls:
            data["image_urls"] = job.image_urls
        if job.video_url:
            data["video_url"] = job.video_url
    elif job.finished:
        output = job.output or {}
        data["message"] = job.message or output.get("message")
        data["code"] = job.code or output.get("code")
    return data


def embed_text(
    texts: List[str],
    model: str = DEFAULT_EMBED_MODEL,
    dimension: Optional[int] = None,
    output_file: Optional[str] = None,
) -> Dict[str, Any]:
    """Embed texts into vectors with a DashScope embedding model.

    For more than a couple of texts, pass output_file to write the vectors
    to a JSON file instead of returning them inline (they are large).
    """
    if not texts:
        raise ToolError("texts must be a non-empty list of strings.")
    kwargs: Dict[str, Any] = {"model": model, "input": texts}
    if dimension is not None:
        kwargs["dimension"] = dimension
    resp = _call(get_client().embeddings.create, **kwargs)
    vectors = [e.embedding for e in resp.embeddings]
    result: Dict[str, Any] = {
        "request_id": resp.request_id,
        "model": model,
        "count": len(vectors),
        "dimension": len(vectors[0]) if vectors else 0,
    }
    if output_file:
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(
                {"model": model, "embeddings": vectors}, f, ensure_ascii=False
            )
        result["output_file"] = output_file
    else:
        result["embeddings"] = vectors
    return result


def semantic_search(
    query: str,
    documents: List[str],
    top_k: int = 5,
    model: str = DEFAULT_EMBED_MODEL,
) -> Dict[str, Any]:
    """Rank documents by meaning-similarity to a query (DashScope embeddings).

    Embeds the query and all documents in one API call, then ranks by cosine
    similarity locally. Returns the top_k matches with scores, no vectors.
    """
    if not documents:
        raise ToolError("documents must be a non-empty list of strings.")
    resp = _call(
        get_client().embeddings.create,
        model=model,
        input=[query] + list(documents),
    )
    vectors = [e.embedding for e in resp.embeddings]
    q, docs = vectors[0], vectors[1:]

    def cosine(a: List[float], b: List[float]) -> float:
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(x * x for x in b))
        return dot / (na * nb) if na and nb else 0.0

    ranked = sorted(
        (
            {"index": i, "score": round(cosine(q, d), 6), "text": documents[i]}
            for i, d in enumerate(docs)
        ),
        key=lambda r: r["score"],
        reverse=True,
    )
    return {
        "request_id": resp.request_id,
        "model": model,
        "results": ranked[: max(1, top_k)],
    }


def rerank_documents(
    query: str,
    documents: List[str],
    top_n: Optional[int] = None,
    model: str = DEFAULT_RERANK_MODEL,
    return_documents: bool = False,
) -> Dict[str, Any]:
    """Rerank candidate documents by relevance to a query (DashScope rerank).

    More accurate than embedding similarity for search-result ordering.
    Returns each match's original index and relevance_score.
    """
    if not documents:
        raise ToolError("documents must be a non-empty list of strings.")
    kwargs: Dict[str, Any] = {
        "model": model,
        "query": query,
        "documents": documents,
        "return_documents": return_documents,
    }
    if top_n is not None:
        kwargs["top_n"] = top_n
    resp = _call(get_client().rerank.create, **kwargs)
    results = []
    for r in resp.results:
        item: Dict[str, Any] = {
            "index": r.index,
            "relevance_score": r.relevance_score,
        }
        if return_documents and r.document is not None:
            item["document"] = r.document.text
        results.append(item)
    return {
        "request_id": resp.request_id,
        "model": model,
        "results": results,
    }


def generate_image(
    prompt: str,
    model: str = DEFAULT_IMAGE_MODEL,
    size: str = DEFAULT_IMAGE_SIZE,
    n: int = 1,
    timeout: float = 120.0,
) -> Dict[str, Any]:
    """Generate image(s) from a text prompt and wait for the result.

    Blocks until the task finishes or timeout (seconds) elapses. Returns
    image URLs valid for 24 hours. If the host tool call may time out, use
    submit_image_task + get_image_task instead.
    """
    job = _call(
        get_client().images.generate,
        model=model,
        prompt=prompt,
        size=size,
        n=n,
        timeout=timeout,
    )
    if not job.succeeded:
        raise job_failure_error(job)
    data = _job_dict(job)
    data["model"] = model
    return data


def submit_image_task(
    prompt: str,
    model: str = DEFAULT_IMAGE_MODEL,
    size: str = DEFAULT_IMAGE_SIZE,
    n: int = 1,
) -> Dict[str, Any]:
    """Submit an image-generation task without waiting; returns task_id.

    Poll with get_image_task, or cancel with cancel_image_task.
    """
    job = _call(
        get_client().images.jobs.create,
        model=model,
        prompt=prompt,
        size=size,
        n=n,
    )
    data = _job_dict(job)
    data["model"] = model
    return data


def get_image_task(task_id: str) -> Dict[str, Any]:
    """Fetch one image task's status; includes image_urls once SUCCEEDED."""
    job = _call(get_client().images.jobs.fetch, task_id=task_id)
    return _job_dict(job)


def cancel_image_task(task_id: str) -> Dict[str, Any]:
    """Cancel a pending/running image task."""
    job = _call(get_client().images.jobs.cancel, task_id=task_id)
    return _job_dict(job)


def synthesize_speech(
    text: str,
    model: str = DEFAULT_TTS_MODEL,
    voice: str = DEFAULT_TTS_VOICE,
    format: Optional[str] = None,
    sample_rate: Optional[int] = None,
    timeout: float = 60.0,
) -> Dict[str, Any]:
    """Synthesize speech from text (DashScope TTS); returns a temporary audio URL.

    Single synchronous request. The audio_url expires (see expires_at);
    download it to keep the audio.
    """
    if not text:
        raise ToolError("text must be a non-empty string.")
    kwargs: Dict[str, Any] = {
        "text": text,
        "model": model,
        "voice": voice,
        "timeout": timeout,
    }
    if format is not None:
        kwargs["format"] = format
    if sample_rate is not None:
        kwargs["sample_rate"] = sample_rate
    resp = _call(get_client().audio.tts.http.synthesize, **kwargs)
    if not resp.audio_url:
        raise ToolError(
            f"TTS returned no audio (request_id={resp.request_id}, "
            f"code={resp.code}, message={resp.message})."
        )
    return {
        "request_id": resp.request_id,
        "model": model,
        "voice": voice,
        "audio_url": resp.audio_url,
        "expires_at": resp.expires_at,
    }


def transcribe_audio(
    file_urls: List[str],
    model: str = DEFAULT_ASR_MODEL,
    timeout: float = 180.0,
) -> Dict[str, Any]:
    """Transcribe audio file(s) to text (DashScope ASR); async submit + wait.

    file_urls must be publicly reachable audio URLs. Returns per-file results
    carrying transcription_url (the transcript JSON); fetch those for the text.
    """
    if not file_urls:
        raise ToolError("file_urls must be a non-empty list of audio URLs.")
    job = _call(
        get_client().audio.asr.transcribe,
        file_urls=file_urls,
        model=model,
        timeout=timeout,
    )
    if not job.succeeded:
        raise job_failure_error(job)
    data = _job_dict(job)
    data["model"] = model
    data["results"] = (job.output or {}).get("results", [])
    return data


def generate_video(
    prompt: str,
    model: str = DEFAULT_VIDEO_MODEL,
    size: Optional[str] = None,
    duration: Optional[int] = None,
    resolution: Optional[str] = None,
    ratio: Optional[str] = None,
    image_url: Optional[str] = None,
    timeout: float = 300.0,
) -> Dict[str, Any]:
    """Generate a video from a text prompt (optional first-frame image_url).

    Blocks until the task finishes or timeout (seconds). Returns video_url.
    Video rendering is slow; if the host may time out, use submit_video_task
    + get_video_task instead.
    """
    kwargs: Dict[str, Any] = {"model": model, "prompt": prompt, "timeout": timeout}
    if size is not None:
        kwargs["size"] = size
    if duration is not None:
        kwargs["duration"] = duration
    if resolution is not None:
        kwargs["resolution"] = resolution
    if ratio is not None:
        kwargs["ratio"] = ratio
    if image_url is not None:
        kwargs["image_url"] = image_url
    job = _call(get_client().videos.generate, **kwargs)
    if not job.succeeded:
        raise job_failure_error(job)
    data = _job_dict(job)
    data["model"] = model
    return data


def submit_video_task(
    prompt: str,
    model: str = DEFAULT_VIDEO_MODEL,
    size: Optional[str] = None,
    duration: Optional[int] = None,
    resolution: Optional[str] = None,
    ratio: Optional[str] = None,
    image_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Submit a video-generation task without waiting; returns task_id.

    Poll with get_video_task, or cancel with cancel_video_task.
    """
    kwargs: Dict[str, Any] = {"model": model, "prompt": prompt}
    if size is not None:
        kwargs["size"] = size
    if duration is not None:
        kwargs["duration"] = duration
    if resolution is not None:
        kwargs["resolution"] = resolution
    if ratio is not None:
        kwargs["ratio"] = ratio
    if image_url is not None:
        kwargs["image_url"] = image_url
    job = _call(get_client().videos.jobs.create, **kwargs)
    data = _job_dict(job)
    data["model"] = model
    return data


def get_video_task(task_id: str) -> Dict[str, Any]:
    """Fetch one video task's status; includes video_url once SUCCEEDED."""
    job = _call(get_client().videos.jobs.fetch, task_id=task_id)
    return _job_dict(job)


def cancel_video_task(task_id: str) -> Dict[str, Any]:
    """Cancel a pending/running video task."""
    job = _call(get_client().videos.jobs.cancel, task_id=task_id)
    return _job_dict(job)