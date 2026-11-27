"""Satu-satunya pintu komunikasi Shina ke Ollama lokal."""

import json
import re
import urllib.error
import urllib.request
from typing import Any, Dict, Generator, List, Optional

from .config import CHAT_OPTIONS, DEFAULT_MODEL, JSON_OPTIONS, OLLAMA_CHAT_URL


class OllamaClient:
    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        base_url: str = OLLAMA_CHAT_URL,
        timeout: int = 180,
    ):
        self.model = model
        self.base_url = base_url
        self.timeout = timeout

    def _request(self, payload: Dict[str, Any]) -> urllib.request.Request:
        return urllib.request.Request(
            self.base_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

    def chat_stream(
        self,
        messages: List[Dict[str, str]],
        options: Optional[Dict[str, Any]] = None,
    ) -> Generator[str, None, None]:
        """Streaming token demi token untuk obrolan."""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "think": False,
            "keep_alive": "10m",
            "options": {**CHAT_OPTIONS, **(options or {})},
        }
        try:
            with urllib.request.urlopen(self._request(payload), timeout=self.timeout) as resp:
                for raw_line in resp:
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        yield token
        except urllib.error.URLError as e:
            raise ConnectionError(f"Gagal konek ke Ollama ({self.base_url}): {e}") from e

    def chat_json(
        self,
        messages: List[Dict[str, str]],
        options: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Panggilan non-streaming yang wajib mengembalikan JSON (untuk state/analisis)."""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,
            "format": "json",
            "keep_alive": "10m",
            "options": {**JSON_OPTIONS, **(options or {})},
        }
        try:
            with urllib.request.urlopen(self._request(payload), timeout=120) as resp:
                body = json.loads(resp.read().decode("utf-8", errors="replace"))
            content = body.get("message", {}).get("content", "").strip()
            if not content:
                return None
            if content.startswith("```"):
                content = re.sub(r"^```(?:json)?\s*", "", content, flags=re.IGNORECASE)
                content = re.sub(r"\s*```$", "", content)
            parsed = json.loads(content)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None
