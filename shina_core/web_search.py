"""Pencarian web baca-saja untuk bahan dunia harian Shina."""

from datetime import datetime
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from .config import DATA_DIR


CACHE_FILE = DATA_DIR / "web_search_cache.json"


class _SearchParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[dict[str, str]] = []
        self._title = ""
        self._url = ""
        self._snippet = ""
        self._capture: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()

        if tag == "a" and "result__a" in classes:
            self._title = ""
            self._url = attrs.get("href") or ""
            self._capture = "title"
        elif "result__snippet" in classes:
            self._snippet = ""
            self._capture = "snippet"

    def handle_data(self, data: str) -> None:
        if self._capture == "title":
            self._title += data
        elif self._capture == "snippet":
            self._snippet += data

    def handle_endtag(self, tag: str) -> None:
        if self._capture == "title" and tag == "a":
            self._capture = None
        elif self._capture == "snippet":
            self._capture = None
            if self._title.strip() and self._url.strip():
                self.results.append({
                    "title": self._title.strip(),
                    "url": self._url.strip(),
                    "snippet": self._snippet.strip(),
                })
                self._title = ""
                self._url = ""
                self._snippet = ""


def _load_cache() -> dict:
    try:
        return json.loads(CACHE_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def search_web(query: str) -> str:
    query = " ".join(query.split())[:160]
    if not query:
        return ""

    day = datetime.now().strftime("%Y-%m-%d")
    cache_key = f"{day}:{query.lower()}"
    cache = _load_cache()
    if cache_key in cache:
        return cache[cache_key]

    url = "https://html.duckduckgo.com/html/?" + urlencode({"q": query})
    request = Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 ShinaCompanion/1.0"},
    )

    try:
        with urlopen(request, timeout=8) as response:
            html = response.read().decode("utf-8", errors="replace")
        parser = _SearchParser()
        parser.feed(html)
        results = parser.results[:3]

        if not results:
            return ""

        lines = [
            f"- {item['title']}: {item['snippet']} (Sumber: {item['url']})"
            for item in results
        ]
        result_text = "\n".join(lines)

        cache[cache_key] = result_text
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        CACHE_FILE.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return result_text
    except Exception:
        return ""