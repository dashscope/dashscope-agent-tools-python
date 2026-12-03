"""Offline tests: prove every tool delegates to the official SDK client.

The SDK client is a MagicMock; response objects are real SDK models, so the
tools are exercised against the same types the SDK returns in production.
Every call must also carry the attribution headers (tracker §7.1).
"""

import json
from unittest.mock import MagicMock

import pytest
from dashscope.errors import (
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)
from dashscope.resources._jobs import Job
from dashscope.resources.audio.http_tts import HttpSynthesis
from dashscope.resources.embeddings import Embedding, EmbeddingResponse
from dashscope.resources.rerank import RerankResponse, RerankResult

from dashscope_agent_tools import tools
from dashscope_agent_tools.errors import ToolError

# One attribution header, sdk-client style: python-plugin/<version>[/<host>].
INTEG = f"python-plugin/{tools.__version__}"
HEADERS = {"x-dashscope-integration": INTEG}


@pytest.fixture(autouse=True)
def mock_client(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr(tools, "_client", client)
    monkeypatch.setenv("DASHSCOPE_API_KEY", "sk-test")
    monkeypatch.delenv("DASHSCOPE_ENTRYPOINT", raising=False)
    return client


def emb_response(vectors, request_id="rid-emb"):
    return EmbeddingResponse(
        request_id=request_id,
        embeddings=[
            Embedding(index=i, embedding=v) for i, v in enumerate(vectors)
        ],
    )


def job(status="SUCCEEDED", task_id="task-1", urls=None, message=None,
        video_url=None, results=None):
    output = {}
    if urls:
        output["results"] = [{"url": u} for u in urls]
    if video_url:
        output["video_url"] = video_url
    if results is not None:
        output["results"] = results
    if message:
        output["message"] = message
        output["code"] = "SomeFailure"
    return Job(
        request_id="rid-job", task_id=task_id, status=status, output=output
    )


# --- attribution ----------------------------------------------------------


def test_attribution_integration_only(mock_client):
    mock_client.embeddings.create.return_value = emb_response([[1.0]])
    tools.embed_text(["a"])
    kwargs = mock_client.embeddings.create.call_args.kwargs
    assert kwargs["extra_headers"] == HEADERS


def test_attribution_with_entrypoint(mock_client, monkeypatch):
    monkeypatch.setenv("DASHSCOPE_ENTRYPOINT", "claude-code")
    mock_client.embeddings.create.return_value = emb_response([[1.0]])
    tools.embed_text(["a"])
    kwargs = mock_client.embeddings.create.call_args.kwargs
    assert kwargs["extra_headers"] == {
        "x-dashscope-integration": f"{INTEG}/claude-code"
    }


# --- embeddings -----------------------------------------------------------


def test_embed_text_delegates(mock_client):
    mock_client.embeddings.create.return_value = emb_response(
        [[1.0, 0.0], [0.0, 1.0]]
    )
    out = tools.embed_text(["a", "b"], dimension=512)
    mock_client.embeddings.create.assert_called_once_with(
        model="text-embedding-v4", input=["a", "b"], dimension=512,
        extra_headers=HEADERS,
    )
    assert out["embeddings"] == [[1.0, 0.0], [0.0, 1.0]]
    assert out["request_id"] == "rid-emb"
    assert out["count"] == 2 and out["dimension"] == 2


def test_embed_text_output_file(mock_client, tmp_path):
    mock_client.embeddings.create.return_value = emb_response([[0.5, 0.5]])
    target = tmp_path / "vec.json"
    out = tools.embed_text(["a"], output_file=str(target))
    assert "embeddings" not in out
    assert out["output_file"] == str(target)
    assert json.loads(target.read_text())["embeddings"] == [[0.5, 0.5]]


def test_embed_text_empty(mock_client):
    with pytest.raises(ToolError):
        tools.embed_text([])
    mock_client.embeddings.create.assert_not_called()


def test_semantic_search_ranks(mock_client):
    mock_client.embeddings.create.return_value = emb_response(
        [[1.0, 0.0], [0.0, 1.0], [1.0, 0.0]]
    )
    out = tools.semantic_search("q", ["far", "near"], top_k=1)
    mock_client.embeddings.create.assert_called_once_with(
        model="text-embedding-v4", input=["q", "far", "near"],
        extra_headers=HEADERS,
    )
    assert len(out["results"]) == 1
    assert out["results"][0]["index"] == 1
    assert out["results"][0]["text"] == "near"
    assert out["results"][0]["score"] == pytest.approx(1.0)


# --- rerank ---------------------------------------------------------------


def test_rerank_delegates(mock_client):
    mock_client.rerank.create.return_value = RerankResponse(
        request_id="rid-rr",
        results=[
            RerankResult(index=1, relevance_score=0.9),
            RerankResult(index=0, relevance_score=0.2),
        ],
    )
    out = tools.rerank_documents("q", ["d0", "d1"], top_n=2)
    mock_client.rerank.create.assert_called_once_with(
        model="gte-rerank-v2", query="q", documents=["d0", "d1"],
        return_documents=False, top_n=2, extra_headers=HEADERS,
    )
    assert out["request_id"] == "rid-rr"
    assert out["results"][0] == {"index": 1, "relevance_score": 0.9}


def test_rerank_empty(mock_client):
    with pytest.raises(ToolError):
        tools.rerank_documents("q", [])
    mock_client.rerank.create.assert_not_called()


# --- images ---------------------------------------------------------------


def test_generate_image_delegates(mock_client):
    mock_client.images.generate.return_value = job(urls=["https://img/1.png"])
    out = tools.generate_image("a cat", size="512*512", n=2, timeout=60)
    mock_client.images.generate.assert_called_once_with(
        model="wan2.2-t2i-flash", prompt="a cat", size="512*512", n=2,
        timeout=60, extra_headers=HEADERS,
    )
    assert out["image_urls"] == ["https://img/1.png"]
    assert out["status"] == "SUCCEEDED" and out["task_id"] == "task-1"


def test_generate_image_failed_job(mock_client):
    mock_client.images.generate.return_value = job(
        status="FAILED", message="content blocked"
    )
    with pytest.raises(ToolError, match="content blocked"):
        tools.generate_image("bad prompt")


def test_submit_get_cancel_image_delegate(mock_client):
    mock_client.images.jobs.create.return_value = job(status="PENDING")
    out = tools.submit_image_task("a cat")
    mock_client.images.jobs.create.assert_called_once_with(
        model="wan2.2-t2i-flash", prompt="a cat", size="1024*1024", n=1,
        extra_headers=HEADERS,
    )
    assert out["status"] == "PENDING" and out["task_id"] == "task-1"

    mock_client.images.jobs.fetch.return_value = job(urls=["https://img/2.png"])
    out = tools.get_image_task("task-1")
    mock_client.images.jobs.fetch.assert_called_once_with(
        task_id="task-1", extra_headers=HEADERS
    )
    assert out["image_urls"] == ["https://img/2.png"]

    mock_client.images.jobs.cancel.return_value = job(status="CANCELED")
    out = tools.cancel_image_task("task-1")
    mock_client.images.jobs.cancel.assert_called_once_with(
        task_id="task-1", extra_headers=HEADERS
    )
    assert out["status"] == "CANCELED"


# --- audio: TTS -----------------------------------------------------------


def test_synthesize_speech_delegates(mock_client):
    mock_client.audio.tts.http.synthesize.return_value = HttpSynthesis(
        request_id="rid-tts",
        output={"audio": {"url": "https://aud/1.mp3", "expires_at": 1234567890}},
    )
    out = tools.synthesize_speech("hello", format="mp3")
    mock_client.audio.tts.http.synthesize.assert_called_once_with(
        text="hello", model="cosyvoice-v2", voice="longxiaochun_v2",
        timeout=60.0, format="mp3", extra_headers=HEADERS,
    )
    assert out["audio_url"] == "https://aud/1.mp3"
    assert out["expires_at"] == 1234567890
    assert out["request_id"] == "rid-tts"


def test_synthesize_speech_empty(mock_client):
    with pytest.raises(ToolError):
        tools.synthesize_speech("")
    mock_client.audio.tts.http.synthesize.assert_not_called()


def test_synthesize_speech_no_audio(mock_client):
    mock_client.audio.tts.http.synthesize.return_value = HttpSynthesis(
        request_id="rid-tts", output={}
    )
    with pytest.raises(ToolError, match="no audio"):
        tools.synthesize_speech("hello")


# --- audio: ASR -----------------------------------------------------------


def test_transcribe_audio_delegates(mock_client):
    results = [{"file_url": "https://aud/1.mp3",
                "transcription_url": "https://trans/1.json"}]
    mock_client.audio.asr.transcribe.return_value = job(results=results)
    out = tools.transcribe_audio(["https://aud/1.mp3"])
    mock_client.audio.asr.transcribe.assert_called_once_with(
        file_urls=["https://aud/1.mp3"],
        model="qwen-audio-3.1-asr-flash-filetrans",
        timeout=180.0, extra_headers=HEADERS,
    )
    assert out["status"] == "SUCCEEDED"
    assert out["results"] == results


def test_transcribe_audio_empty(mock_client):
    with pytest.raises(ToolError):
        tools.transcribe_audio([])
    mock_client.audio.asr.transcribe.assert_not_called()


def test_transcribe_audio_failed(mock_client):
    mock_client.audio.asr.transcribe.return_value = job(
        status="FAILED", message="bad audio"
    )
    with pytest.raises(ToolError, match="bad audio"):
        tools.transcribe_audio(["https://aud/1.mp3"])


# --- video ----------------------------------------------------------------


def test_generate_video_delegates(mock_client):
    mock_client.videos.generate.return_value = job(
        task_id="vtask-1", video_url="https://vid/1.mp4"
    )
    out = tools.generate_video("a cat", duration=5)
    mock_client.videos.generate.assert_called_once_with(
        model="wan2.2-t2v-plus", prompt="a cat", timeout=300.0,
        duration=5, extra_headers=HEADERS,
    )
    assert out["video_url"] == "https://vid/1.mp4"
    assert out["status"] == "SUCCEEDED"


def test_generate_video_failed(mock_client):
    mock_client.videos.generate.return_value = job(
        status="FAILED", message="render failed"
    )
    with pytest.raises(ToolError, match="render failed"):
        tools.generate_video("a cat")


def test_submit_get_cancel_video_delegate(mock_client):
    mock_client.videos.jobs.create.return_value = job(
        task_id="vtask-1", status="PENDING"
    )
    out = tools.submit_video_task("a cat")
    mock_client.videos.jobs.create.assert_called_once_with(
        model="wan2.2-t2v-plus", prompt="a cat", extra_headers=HEADERS
    )
    assert out["status"] == "PENDING" and out["task_id"] == "vtask-1"

    mock_client.videos.jobs.fetch.return_value = job(
        task_id="vtask-1", video_url="https://vid/2.mp4"
    )
    out = tools.get_video_task("vtask-1")
    mock_client.videos.jobs.fetch.assert_called_once_with(
        task_id="vtask-1", extra_headers=HEADERS
    )
    assert out["video_url"] == "https://vid/2.mp4"

    mock_client.videos.jobs.cancel.return_value = job(
        task_id="vtask-1", status="CANCELED"
    )
    out = tools.cancel_video_task("vtask-1")
    mock_client.videos.jobs.cancel.assert_called_once_with(
        task_id="vtask-1", extra_headers=HEADERS
    )
    assert out["status"] == "CANCELED"


# --- credentials and error mapping ----------------------------------------


def test_missing_key(monkeypatch):
    monkeypatch.setattr(tools, "_client", None)
    monkeypatch.delenv("DASHSCOPE_API_KEY", raising=False)
    with pytest.raises(ToolError, match="/plugin configure"):
        tools.embed_text(["a"])


def test_auth_error_mapped(mock_client):
    mock_client.embeddings.create.side_effect = AuthenticationError(
        "Invalid API key", code="InvalidApiKey", status_code=401,
        request_id="rid-err",
    )
    with pytest.raises(ToolError) as ei:
        tools.embed_text(["a"])
    msg = str(ei.value)
    assert "InvalidApiKey" in msg and "rid-err" in msg and "API key" in msg


def test_rate_limit_mapped(mock_client):
    mock_client.rerank.create.side_effect = RateLimitError(
        "Throttling", code="Throttling.RateQuota", status_code=429,
        request_id="rid-rl",
    )
    with pytest.raises(ToolError, match="throttled"):
        tools.rerank_documents("q", ["d"])


def test_timeout_error_hints_async_path(mock_client):
    mock_client.images.generate.side_effect = APITimeoutError(
        "timed out", request_id="rid-to"
    )
    with pytest.raises(ToolError, match="submit_image_task"):
        tools.generate_image("a cat")