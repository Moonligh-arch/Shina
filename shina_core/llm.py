"""Satu-satunya pintu komunikasi Yumina Shina ke Ollama lokal."""

import json
import re
import threading
import urllib.error
import urllib.request
from typing import Any, Dict, Generator, List, Optional

from .config import CHAT_OPTIONS, DEFAULT_MODEL, JSON_OPTIONS, OLLAMA_CHAT_URL


class CancelToken:
    """Token pembatalan lintas-thread yang menutup koneksi HTTP Ollama seketika."""

    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._resp: Any = None

    def is_set(self) -> bool:
        return self._event.is_set()

    def wait(self, timeout: float) -> bool:
        return self._event.wait(timeout)

    def attach(self, resp: Any) -> None:
        should_close = False
        with self._lock:
            if self._event.is_set():
                should_close = True
            else:
                self._resp = resp
        if should_close:
            try:
                resp.close()
            except Exception:
                pass

    def detach(self, resp: Any) -> None:
        with self._lock:
            if self._resp is resp:
                self._resp = None

    def cancel(self) -> None:
        with self._lock:
            self._event.set()
            resp = self._resp
            self._resp = None
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass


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
        messages: List[Dict[str, Any]],
        options: Optional[Dict[str, Any]] = None,
        cancel_token: Optional[CancelToken] = None,
    ) -> Generator[str, None, None]:
        """Streaming token demi token untuk obrolan, mendukung pembatalan seketika."""
        if cancel_token and cancel_token.is_set():
            return
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "think": False,
            "keep_alive": "10m",
            "options": {**CHAT_OPTIONS, **(options or {})},
        }
        try:
            resp = urllib.request.urlopen(
                self._request(payload), timeout=self.timeout
            )
            if cancel_token:
                cancel_token.attach(resp)
            try:
                for raw_line in resp:
                    if cancel_token and cancel_token.is_set():
                        return
                    line = raw_line.decode("utf-8", errors="replace").strip()
                    if not line:
                        continue
                    try:
                        chunk = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    token = chunk.get("message", {}).get("content", "")
                    if token:
                        if cancel_token and cancel_token.is_set():
                            return
                        yield token
            finally:
                if cancel_token:
                    cancel_token.detach(resp)
                try:
                    resp.close()
                except Exception:
                    pass
        except (urllib.error.URLError, OSError, ValueError) as e:
            if cancel_token and cancel_token.is_set():
                return
            raise ConnectionError(
                f"Gagal konek ke Ollama ({self.base_url}): {e}"
            ) from e

    def chat_json(
        self,
        messages: List[Dict[str, Any]],
        options: Optional[Dict[str, Any]] = None,
        cancel_token: Optional[CancelToken] = None,
        timeout: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Panggilan non-streaming yang wajib mengembalikan JSON (untuk state/analisis)."""
        if cancel_token and cancel_token.is_set():
            return None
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
            resp = urllib.request.urlopen(
                self._request(payload),
                timeout=timeout if timeout is not None else 120,
            )
            if cancel_token:
                cancel_token.attach(resp)
            try:
                raw_bytes = resp.read()
            finally:
                if cancel_token:
                    cancel_token.detach(resp)
                try:
                    resp.close()
                except Exception:
                    pass
            if cancel_token and cancel_token.is_set():
                return None
            body = json.loads(raw_bytes.decode("utf-8", errors="replace"))
            content = body.get("message", {}).get("content", "").strip()
            if not content:
                return None
            if content.startswith("```"):
                content = re.sub(
                    r"^```(?:json)?\s*", "", content, flags=re.IGNORECASE
                )
                content = re.sub(r"\s*```$", "", content)
            parsed = json.loads(content)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None
