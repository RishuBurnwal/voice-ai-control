"""Transcribe a stored call recording with Deepgram. Empty list when STT is unavailable."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import requests

logger = logging.getLogger(__name__)


def transcribe_file(path: Path, api_key: str, model: str = "nova-3") -> list[dict[str, Any]]:
    if not api_key or not path.is_file() or path.stat().st_size < 200:
        return []
    suffix = path.suffix.lower()
    content_type = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".webm": "audio/webm"}.get(suffix, "application/octet-stream")
    try:
        response = requests.post(
            "https://api.deepgram.com/v1/listen",
            headers={"Authorization": f"Token {api_key}", "Content-Type": content_type},
            params={
                "model": model,
                "smart_format": "true",
                "punctuate": "true",
                "utterances": "true",
                "diarize": "true",
            },
            data=path.read_bytes(),
            timeout=(10, 120),
            allow_redirects=False,
        )
    except requests.RequestException:
        logger.exception("Deepgram listen failed")
        return []
    if response.status_code != 200:
        logger.warning("Deepgram listen HTTP %s", response.status_code)
        return []
    body = response.json()
    utterances = (
        body.get("results", {}).get("utterances")
        if isinstance(body, dict)
        else None
    )
    turns: list[dict[str, Any]] = []
    if isinstance(utterances, list) and utterances:
        for item in utterances:
            if not isinstance(item, dict):
                continue
            text = str(item.get("transcript") or "").strip()
            if not text:
                continue
            speaker = "you" if int(item.get("speaker") or 0) == 0 else "them"
            turns.append({"speaker": speaker, "text": text, "start": float(item.get("start") or 0)})
        return turns
    try:
        text = str(body["results"]["channels"][0]["alternatives"][0]["transcript"]).strip()
    except (KeyError, IndexError, TypeError):
        return []
    if not text:
        return []
    return [{"speaker": "them", "text": text, "start": 0.0}]
