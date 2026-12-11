"""Pencarian web & baca halaman baca-saja untuk rasa ingin tahu Shina."""

from datetime import datetime
from html.parser import HTMLParser
import ipaddress
import json
import re
from typing import Any
from urllib.parse import parse_qs, unquote, urlencode, urlparse
from urllib.request import Request, urlopen

from .config import DATA_DIR


CACHE_FILE = DATA_DIR / "web_search_cache.json"
MAX_FETCH_BYTES = 262_144
MAX_CACHE_ENTRIES = 50
_URL_RE = re.compile(r"https?://[^\s<>\]\"')]+", re.IGNORECASE)


class _SearchParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[dict[str, str]] = []
        self._title = ""
        self._url = ""
        self._snippet = ""
        self._capture: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]):
        attrs_map = dict(attrs)
        classes = (attrs_map.get("class") or "").split()

        if tag == "a" and "result__a" in classes:
            self._title = ""
            self._url = attrs_map.get("href") or ""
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
                    "title": " ".join(self._title.split()),
                    "url": self._url.strip(),
                    "snippet": " ".join(self._snippet.split()),
                })
                self._title = ""
                self._url = ""
                self._snippet = ""


class _PageTextParser(HTMLParser):
    """Ekstrak paragraf inti dari halaman web tanpa tag navigasi/skrip."""

    _SKIP_TAGS = {
        "script", "style", "noscript", "svg", "nav", "header", "footer", "aside"
    }

    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_p = False
        self._in_title = False
        self._buf: list[str] = []
        self._title_buf: list[str] = []
        self.title: str = ""
        self.paragraphs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth == 0 and t == "title":
            self._in_title = True
            self._title_buf = []
        elif self._skip_depth == 0 and t == "p":
            self._in_p = True
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth != 0:
            return
        if self._in_title:
            self._title_buf.append(data)
        elif self._in_p:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in self._SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if t == "title" and self._in_title:
            self._in_title = False
            if not self.title:
                self.title = " ".join("".join(self._title_buf).split())[:120]
            self._title_buf = []
        elif t == "p" and self._in_p:
            self._in_p = False
            text = " ".join("".join(self._buf).split())
            if len(text) >= 45:
                self.paragraphs.append(text)
            self._buf = []


def _is_safe_public_url(url: str) -> bool:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    host = (parsed.hostname or "").strip().lower()
    if not host or host in {"localhost", "127.0.0.1", "0.0.0.0", "::1"}:
        return False
    if host.endswith(".local"):
        return False
    try:
        ip = ipaddress.ip_address(host)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            return False
    except ValueError:
        pass
    return True


def extract_urls(text: str, limit: int = 2) -> list[str]:
    found: list[str] = []
    for m in _URL_RE.findall(text):
        clean = m.rstrip(".,;:!?")
        if _is_safe_public_url(clean) and clean not in found:
            found.append(clean)
        if len(found) >= limit:
            break
    return found


def _unwrap_result_url(raw_url: str) -> str:
    u = raw_url.strip()
    if not u:
        return ""
    if u.startswith("//"):
        u = "https:" + u
    parsed = urlparse(u)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        uddg = parse_qs(parsed.query).get("uddg", [])
        if uddg:
            u = unquote(uddg[0]).strip()
    elif u.startswith("/l/?"):
        uddg = parse_qs(
            urlparse("https://duckduckgo.com" + u).query
        ).get("uddg", [])
        if uddg:
            u = unquote(uddg[0]).strip()
    if not _is_safe_public_url(u):
        return ""
    if "duckduckgo.com" in urlparse(u).netloc:
        return ""
    return u


def _summarize_paragraphs(
    paragraphs: list[str], fallback: str, max_chars: int = 380
) -> str:
    clean_parts: list[str] = []
    total = 0
    for p in paragraphs[:6]:
        p_clean = re.sub(r"\[\d+\]", "", p).strip()
        if len(p_clean) < 45:
            continue
        clean_parts.append(p_clean)
        total += len(p_clean) + 1
        if total >= max_chars:
            break
    joined = " ".join(clean_parts).strip()
    if len(joined) < 60:
        return " ".join(fallback.split())[:max_chars]
    if len(joined) <= max_chars:
        return joined
    cut = joined[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return cut + "…"


def _fetch_page_detail(
    url: str, fallback_snippet: str = "", max_chars: int = 380
) -> tuple[str, str]:
    if not _is_safe_public_url(url):
        return "", " ".join(fallback_snippet.split())[:max_chars]
    request = Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 ShinaCompanion/1.0"},
    )
    try:
        with urlopen(request, timeout=6) as response:
            ctype = (response.headers.get("Content-Type") or "").lower()
            if ctype and "html" not in ctype and "text/plain" not in ctype:
                return "", " ".join(fallback_snippet.split())[:max_chars]
            raw = response.read(MAX_FETCH_BYTES)
        html = raw.decode("utf-8", errors="replace")
        parser = _PageTextParser()
        parser.feed(html)
        summary = _summarize_paragraphs(
            parser.paragraphs, fallback_snippet, max_chars=max_chars
        )
        return parser.title, summary
    except Exception:
        return "", " ".join(fallback_snippet.split())[:max_chars]


def _fetch_page_summary(url: str, fallback_snippet: str) -> str:
    _title, summary = _fetch_page_detail(url, fallback_snippet)
    return summary


def fetch_url_summary(url: str) -> dict[str, Any] | None:
    if not _is_safe_public_url(url):
        return None
    day = datetime.now().strftime("%Y-%m-%d")
    cache_key = f"{day}:url:{url}"
    cache = _load_cache()
    if cache_key in cache and isinstance(cache[cache_key], dict):
        return cache[cache_key]

    title, summary = _fetch_page_detail(url, fallback_snippet="", max_chars=460)
    if not summary:
        return None
    label = title or urlparse(url).netloc
    entry: dict[str, Any] = {
        "query": url,
        "title": label,
        "url": url,
        "summary": summary,
        "fetched_at": datetime.now().isoformat(timespec="seconds"),
        "text": f"- {label}: {summary} (Sumber: {url})",
    }
    cache[cache_key] = entry
    _save_cache(cache)
    return entry


def _load_cache() -> dict[str, Any]:
    try:
        data = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_cache(cache: dict[str, Any]) -> None:
    if len(cache) > MAX_CACHE_ENTRIES:
        keys = list(cache.keys())[-MAX_CACHE_ENTRIES:]
        cache = {k: cache[k] for k in keys}
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = CACHE_FILE.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(cache, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    tmp.replace(CACHE_FILE)


def search_web_entry(query: str, max_results: int = 2) -> dict[str, Any] | None:
    query = " ".join(query.split())[:160]
    if not query:
        return None

    day = datetime.now().strftime("%Y-%m-%d")
    cache_key = f"{day}:{query.lower()}"
    cache = _load_cache()
    if cache_key in cache:
        cached = cache[cache_key]
        if isinstance(cached, dict) and cached.get("text"):
            return cached
        if isinstance(cached, str) and cached.strip():
            return {"query": query, "text": cached.strip()}

    url = "https://html.duckduckgo.com/html/?" + urlencode({"q": query})
    request = Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 ShinaCompanion/1.0"},
    )

    try:
        with urlopen(request, timeout=8) as response:
            html = response.read(MAX_FETCH_BYTES).decode("utf-8", errors="replace")
        parser = _SearchParser()
        parser.feed(html)

        picks: list[dict[str, str]] = []
        seen_urls: set[str] = set()
        for item in parser.results[:8]:
            clean_url = _unwrap_result_url(item["url"])
            if clean_url and clean_url not in seen_urls:
                seen_urls.add(clean_url)
                picks.append({
                    "title": item["title"],
                    "url": clean_url,
                    "snippet": item["snippet"],
                })
            if len(picks) >= max(1, min(3, int(max_results))):
                break

        if not picks:
            return None

        lines: list[str] = []
        summaries: list[str] = []
        for idx, sel in enumerate(picks):
            cap = 360 if idx == 0 else 220
            _t, summ = _fetch_page_detail(
                sel["url"], fallback_snippet=sel["snippet"], max_chars=cap
            )
            summ = summ or sel["snippet"]
            if summ:
                summaries.append(summ)
            lines.append(f"- {sel['title']}: {summ} (Sumber: {sel['url']})")

        primary = picks[0]
        entry: dict[str, Any] = {
            "query": query,
            "title": primary["title"],
            "url": primary["url"],
            "summary": " | ".join(summaries)[:620],
            "fetched_at": datetime.now().isoformat(timespec="seconds"),
            "text": "\n".join(lines),
        }
        cache[cache_key] = entry
        _save_cache(cache)
        return entry
    except Exception:
        return None


def search_web(query: str) -> str:
    entry = search_web_entry(query)
    return str(entry.get("text", "")) if entry else ""
