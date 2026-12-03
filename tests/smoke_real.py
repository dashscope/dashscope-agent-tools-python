"""Real-API smoke for dashscope-agent-tools v1.

Covers embeddings + rerank + images + audio (TTS/ASR). Video submit/cancel/
fetch is opt-in (DASHSCOPE_SMOKE_VIDEO=1) because a real render is billed.
Reads the key at runtime from DASHSCOPE_API_KEY or ~/.dashscope_smoke_key.
The key is never written to disk, logs, or results. Proves each capability
reaches the live API through the official SDK and records request_ids.

Run: .venv/bin/python tests/smoke_real.py
"""

import json
import os
import sys
import time
import traceback

import dashscope

from dashscope_agent_tools import tools


def get_key():
    k = os.environ.get("DASHSCOPE_API_KEY")
    if k:
        return k.strip()
    p = os.path.expanduser("~/.dashscope_smoke_key")
    if os.path.exists(p):
        return open(p).read().strip()
    sys.exit("NO API KEY: set DASHSCOPE_API_KEY or ~/.dashscope_smoke_key")


os.environ["DASHSCOPE_API_KEY"] = get_key()
print("dashscope:", dashscope.__version__, dashscope.__file__)

results = []


def record(name, fn):
    for attempt in range(5):
        try:
            info = fn()
            results.append({"test": name, "ok": True, **info})
            print(f"[OK] {name}: {info}")
            return
        except Exception as e:  # noqa: BLE001 - smoke harness
            msg = f"{type(e).__name__}: {e}"
            if attempt < 4 and (
                "429" in msg or "Throttling" in msg or "throttled" in msg
            ):
                print(f"[RETRY] {name}: throttled, sleep 30s")
                time.sleep(30)
                continue
            traceback.print_exc()
            results.append({"test": name, "ok": False, "error": msg})
            print(f"[FAIL] {name}: {msg}")
            return


def embed():
    out = tools.embed_text(["你好世界", "hello world"], dimension=512)
    assert out["count"] == 2 and out["dimension"] == 512
    return {"request_id": out["request_id"], "count": out["count"]}


def search():
    docs = ["the cat sat on the mat", "quarterly revenue report", "a dog barks"]
    out = tools.semantic_search("a feline resting", docs, top_k=1)
    top = out["results"][0]
    assert top["index"] == 0, f"expected doc0, got {top}"
    return {"request_id": out["request_id"], "top_index": top["index"]}


def rerank():
    docs = ["the cat sat on the mat", "quarterly revenue report", "a dog barks"]
    out = tools.rerank_documents("a feline resting", docs, top_n=2)
    assert out["results"][0]["index"] == 0, out["results"]
    return {"request_id": out["request_id"], "top_index": out["results"][0]["index"]}


def image_async():
    # Real async lifecycle: submit -> poll fetch -> SUCCEEDED with URLs.
    sub = tools.submit_image_task(
        "a simple red circle on white background", size="512*512", n=1
    )
    tid = sub["task_id"]
    assert tid, sub
    last = sub
    for _ in range(60):
        last = tools.get_image_task(tid)
        if last["status"] in ("SUCCEEDED", "FAILED", "CANCELED", "UNKNOWN"):
            break
        time.sleep(3)
    assert last["status"] == "SUCCEEDED", last
    assert last.get("image_urls"), last
    return {
        "submit_request_id": sub["request_id"],
        "task_id": tid,
        "status": last["status"],
        "n_urls": len(last["image_urls"]),
    }


_tts = {}


def tts():
    out = tools.synthesize_speech("你好世界，这是一段语音合成测试。", format="mp3")
    assert out.get("audio_url"), out
    _tts["url"] = out["audio_url"]
    return {"request_id": out["request_id"], "has_audio_url": True}


def asr():
    # Closed loop: transcribe the audio TTS just produced (no external URL).
    url = _tts.get("url")
    if not url:
        raise RuntimeError("TTS produced no audio_url; cannot run ASR loop")
    out = tools.transcribe_audio([url])
    assert out["status"] == "SUCCEEDED", out
    assert out.get("results"), out
    return {
        "request_id": out["request_id"],
        "status": out["status"],
        "n_results": len(out["results"]),
    }


def video_lifecycle():
    # Bounded + cost-conscious: submit, then immediately try to cancel while
    # the task is still PENDING (cancel only works pre-render), then fetch to
    # confirm the wiring. We never wait for a full render here (slow/paid);
    # the offline mock covers the SUCCEEDED path.
    sub = tools.submit_video_task("a red circle slowly rotating on white background")
    tid = sub["task_id"]
    assert tid, sub
    assert sub["status"] in ("PENDING", "RUNNING", "SUCCEEDED"), sub
    cancel = "not-attempted"
    try:
        cancel = tools.cancel_video_task(tid)["status"]
    except Exception as e:  # noqa: BLE001 - cancel is best-effort
        cancel = f"skipped:{type(e).__name__}"
    snap = tools.get_video_task(tid)
    return {
        "submit_request_id": sub["request_id"],
        "task_id": tid,
        "submit_status": sub["status"],
        "cancel": cancel,
        "fetch_status": snap["status"],
    }


record("embed_text", embed)
record("semantic_search", search)
record("rerank_documents", rerank)
record("image_async (submit+fetch)", image_async)
record("synthesize_speech (TTS)", tts)
record("transcribe_audio (TTS->ASR)", asr)
# A real video render is slow and billed; opt in explicitly. The submit/fetch/
# cancel wiring is also covered by the offline mock and the MCP stdio check.
if os.environ.get("DASHSCOPE_SMOKE_VIDEO") == "1":
    record("video (submit+cancel+fetch)", video_lifecycle)
else:
    print("[SKIP] video real render (set DASHSCOPE_SMOKE_VIDEO=1 to enable; billed)")

print("RESULT_JSON:" + json.dumps(results, ensure_ascii=False, default=str))
sys.exit(0 if all(r["ok"] for r in results) else 1)