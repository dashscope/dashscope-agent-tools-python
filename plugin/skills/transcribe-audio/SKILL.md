---
description: Transcribe audio to text using DashScope/Bailian (Qwen ASR file transcription). Use when the user asks to transcribe, convert speech to text, or pull subtitles/captions from an audio or video file URL (ASR).
---

# Transcribe audio (DashScope)

Use the `transcribe_audio` MCP tool from the dashscope server to turn audio
file(s) into text.

## How

1. Call `transcribe_audio` with:
   - `file_urls`: a list of **publicly reachable** audio URLs. Local file
     paths do not work — the service downloads from the URL. If the user has
     a local file, they must host/upload it first and give you the URL.
   - `model` (optional): default `qwen-audio-3.1-asr-flash-filetrans`.
   - `timeout` (optional): wait budget in seconds, default 180.
2. The tool submits the task and waits for it to finish, then returns
   `results` — one entry per file, each carrying a `transcription_url`.
3. **The transcript text lives at `transcription_url`** (a JSON file), not
   inline. Fetch that URL to read the actual recognized text, then summarize
   or quote it for the user.

## Errors

- Missing/rejected key: ensure `DASHSCOPE_API_KEY` is set in the MCP server
  environment (Claude Code: `/plugin configure dashscope`).
- Task `FAILED`: the URL may be unreachable or the audio format unsupported;
  ask the user to confirm the URL is public and the file is valid audio.
- Throttling: wait briefly and retry.