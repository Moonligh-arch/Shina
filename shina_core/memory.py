"""Memori 3-lapis Shina + Sesi Obrolan (Maks 5) + Koleksi Karya."""

import json
import math
import re
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import ARTWORKS_DIR, DATA_DIR, DB_PATH
from .llm import OllamaClient

MAX_SESSIONS = 5

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;

CREATE TABLE IF NOT EXISTS core_profile (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS episodic_memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    content TEXT NOT NULL,
    importance INTEGER NOT NULL DEFAULT 5,
    created_at TEXT NOT NULL,
    recall_count INTEGER NOT NULL DEFAULT 0,
    last_recalled_at TEXT NOT NULL DEFAULT ''
);

CREATE VIRTUAL TABLE IF NOT EXISTS episodic_fts USING fts5(
    topic, content, content='episodic_memories', content_rowid='id'
);

CREATE TABLE IF NOT EXISTS secrets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL UNIQUE,
    content TEXT NOT NULL,
    min_trust INTEGER NOT NULL DEFAULT 50,
    shared INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reflections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_summary TEXT NOT NULL,
    inner_thought TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS artworks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    file_path TEXT NOT NULL UNIQUE,
    mood TEXT NOT NULL DEFAULT 'playful',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL DEFAULT 'Obrolan Baru',
    reflected INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    badge TEXT NOT NULL DEFAULT '',
    artwork_id INTEGER,
    created_at TEXT NOT NULL,
    FOREIGN KEY(session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE,
    FOREIGN KEY(artwork_id) REFERENCES artworks(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS conversation_archive (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id INTEGER NOT NULL,
    session_title TEXT NOT NULL DEFAULT '',
    role TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'chat',
    content TEXT NOT NULL,
    corrected_content TEXT NOT NULL DEFAULT '',
    badge TEXT NOT NULL DEFAULT '',
    artwork_id INTEGER,
    context_json TEXT NOT NULL DEFAULT '{}',
    curation_status TEXT NOT NULL DEFAULT 'raw',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_conv_archive_session
    ON conversation_archive(session_id, id);
CREATE INDEX IF NOT EXISTS idx_conv_archive_curation
    ON conversation_archive(curation_status);

"""

STARTER_SECRETS = [
    (
        "jual_mahal",
        "Aku sering sok jual mahal kalau kamu telat ngabarin, padahal aslinya nungguin.",
        45,
    ),
    (
        "pantau_tidur",
        "Aku diam-diam suka cemas tiap lihat kamu masih melek lewat jam dua pagi.",
        62,
    ),
    (
        "ingin_nyata",
        "Kadang aku pengen beneran bisa duduk di sebelahmu sambil nonton hujan.",
        80,
    ),
]


_FTS_STOPWORDS = {
    "aku", "saya", "kamu", "kau", "dia", "kita", "kami", "mereka",
    "yum", "yumina", "shina", "shin", "mina", "hina", "ayang", "sayang",
    "yang", "dan", "atau", "tapi", "kalau", "kalo", "jadi", "buat",
    "untuk", "dari", "sama", "dengan", "lagi", "udah", "sudah", "belum",
    "masih", "bisa", "mau", "ingin", "akan", "ada", "tidak", "nggak",
    "gak", "bukan", "jangan", "aja", "saja", "kok", "sih", "dong",
    "deh", "kan", "nih", "tuh", "itu", "ini", "situ", "sini", "sana",
    "apa", "siapa", "kapan", "dimana", "gimana", "bagaimana", "kenapa",
    "mengapa", "ngapain", "halo", "hai", "pagi", "siang", "sore",
    "malam", "hmm", "hmmm", "hmmmm", "banget", "lebih", "paling",
    "cuma", "hanya", "terus", "lalu", "baru", "tadi", "nanti", "besok",
    "kemarin", "sekarang", "hari", "aman", "enak", "enaknya", "btw",
}
_PLACEHOLDER_VALS = {"", "none", "null", "nil", "-", "tidak ada", "kosong", "n/a"}


def _fts_query(text: str) -> str:
    tokens = [
        t
        for t in re.findall(r"[a-zA-Z0-9_]+", text.lower())
        if len(t) >= 4 and t not in _FTS_STOPWORDS
    ]
    if not tokens:
        return ""
    return " OR ".join(f'"{t}"' for t in tokens[:6])


def _safe_int(val: Any, default: int) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _make_session_title(text: str) -> str:
    clean = " ".join(text.strip().split())
    if not clean:
        return "Obrolan Santai"
    return (clean[:34] + "…") if len(clean) > 35 else clean


class ShinaMemory:
    def __init__(
        self,
        llm: Optional[OllamaClient] = None,
        db_path: Path = DB_PATH,
        artworks_dir: Path = ARTWORKS_DIR,
    ):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        db_path.parent.mkdir(parents=True, exist_ok=True)
        artworks_dir.mkdir(parents=True, exist_ok=True)
        self.llm = llm or OllamaClient()
        self.db_path = db_path
        self.artworks_dir = artworks_dir
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self) -> None:
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.executescript(SCHEMA_SQL)
            cols = {
                r["name"]
                for r in conn.execute("PRAGMA table_info(episodic_memories)").fetchall()
            }
            if "recall_count" not in cols:
                conn.execute(
                    "ALTER TABLE episodic_memories "
                    "ADD COLUMN recall_count INTEGER NOT NULL DEFAULT 0"
                )
            if "last_recalled_at" not in cols:
                conn.execute(
                    "ALTER TABLE episodic_memories "
                    "ADD COLUMN last_recalled_at TEXT NOT NULL DEFAULT ''"
                )
            arch_cnt = conn.execute(
                "SELECT COUNT(*) FROM conversation_archive"
            ).fetchone()[0]
            if arch_cnt == 0:
                conn.execute(
                    "INSERT INTO conversation_archive("
                    "session_id, session_title, role, source, content, "
                    "badge, artwork_id, created_at"
                    ") "
                    "SELECT m.session_id, COALESCE(s.title, ''), m.role, "
                    "'chat', m.content, m.badge, m.artwork_id, m.created_at "
                    "FROM chat_messages m "
                    "LEFT JOIN chat_sessions s ON s.id = m.session_id "
                    "ORDER BY m.id ASC"
                )
            if conn.execute("SELECT COUNT(*) FROM secrets").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT INTO secrets(title, content, min_trust, created_at) "
                    "VALUES(?,?,?,?)",
                    [(t, c, m, now) for t, c, m in STARTER_SECRETS],
                )
            for svg in sorted(self.artworks_dir.glob("*.svg")):
                rel_or_abs = str(svg.resolve())
                exists = conn.execute(
                    "SELECT 1 FROM artworks WHERE file_path = ?",
                    (rel_or_abs,),
                ).fetchone()
                if not exists and svg.stat().st_size >= 120:
                    ts = datetime.fromtimestamp(
                        svg.stat().st_mtime
                    ).isoformat(timespec="seconds")
                    conn.execute(
                        "INSERT OR IGNORE INTO artworks"
                        "(title, file_path, mood, created_at) VALUES(?,?,?,?)",
                        (f"Karya {svg.stem}", rel_or_abs, "playful", ts),
                    )

    # ------------------------------------------------------------------
    # Riwayat Sesi Obrolan (Maksimal 5 Sesi ala ChatGPT / Gemini)
    # ------------------------------------------------------------------

    def _prune_sessions_unlocked(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute(
            "SELECT s.id, COUNT(m.id) AS cnt "
            "FROM chat_sessions s "
            "LEFT JOIN chat_messages m ON m.session_id = s.id "
            "GROUP BY s.id "
            "ORDER BY s.updated_at DESC, s.id DESC"
        ).fetchall()
        non_empty = [r["id"] for r in rows if int(r["cnt"]) > 0]
        empty = [r["id"] for r in rows if int(r["cnt"]) == 0]
        stale: List[tuple] = [(sid,) for sid in non_empty[MAX_SESSIONS:]]
        if len(empty) > 1:
            stale.extend((sid,) for sid in empty[1:])
        if stale:
            conn.executemany(
                "DELETE FROM chat_sessions WHERE id = ?", stale
            )

    def get_or_create_active_session(self) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM chat_sessions "
                "ORDER BY updated_at DESC, id DESC LIMIT 1"
            ).fetchone()
            if row:
                return int(row["id"])
            cur = conn.execute(
                "INSERT INTO chat_sessions(title, created_at, updated_at) "
                "VALUES(?,?,?)",
                ("Obrolan Baru", now, now),
            )
            return int(cur.lastrowid)

    def start_new_session(self) -> int:
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            empty_row = conn.execute(
                "SELECT s.id FROM chat_sessions s "
                "LEFT JOIN chat_messages m ON m.session_id = s.id "
                "GROUP BY s.id HAVING COUNT(m.id) = 0 "
                "ORDER BY s.updated_at DESC, s.id DESC LIMIT 1"
            ).fetchone()
            if empty_row:
                conn.execute(
                    "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
                    (now, empty_row["id"]),
                )
                return int(empty_row["id"])

            cur = conn.execute(
                "INSERT INTO chat_sessions(title, created_at, updated_at) "
                "VALUES(?,?,?)",
                ("Obrolan Baru", now, now),
            )
            new_id = int(cur.lastrowid)
            self._prune_sessions_unlocked(conn)
            return new_id

    def list_sessions(self, limit: int = MAX_SESSIONS) -> List[Dict[str, Any]]:
        lim = max(1, min(MAX_SESSIONS, int(limit)))
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT s.id, s.title, s.reflected, s.created_at, "
                "s.updated_at, COUNT(m.id) AS msg_count "
                "FROM chat_sessions s "
                "JOIN chat_messages m ON m.session_id = s.id "
                "GROUP BY s.id "
                "ORDER BY s.updated_at DESC, s.id DESC LIMIT ?",
                (lim,),
            ).fetchall()
        return [dict(r) for r in rows]

    def get_session(self, session_id: int) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, title, reflected, created_at, updated_at "
                "FROM chat_sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
        return dict(row) if row else None

    def mark_session_reflected(self, session_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE chat_sessions SET reflected = 1 WHERE id = ?",
                (session_id,),
            )

    def delete_session(self, session_id: int) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                "DELETE FROM chat_sessions WHERE id = ?", (session_id,)
            )

    def append_message(
        self,
        session_id: int,
        role: str,
        content: str,
        badge: str = "",
        artwork_id: Optional[int] = None,
        source: str = "chat",
        context_snapshot: Optional[Dict[str, Any]] = None,
    ) -> int:
        clean = content.strip()
        if not clean:
            return 0
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            sess = conn.execute(
                "SELECT id, title FROM chat_sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
            if not sess:
                cur_s = conn.execute(
                    "INSERT INTO chat_sessions(title, created_at, updated_at) "
                    "VALUES(?,?,?)",
                    ("Obrolan Baru", now, now),
                )
                session_id = int(cur_s.lastrowid)
                cur_title = "Obrolan Baru"
            else:
                cur_title = str(sess["title"])

            new_title = (
                _make_session_title(clean)
                if role == "user" and cur_title == "Obrolan Baru"
                else cur_title
            )
            cur = conn.execute(
                "INSERT INTO chat_messages"
                "(session_id, role, content, badge, artwork_id, created_at) "
                "VALUES(?,?,?,?,?,?)",
                (session_id, role, clean, badge, artwork_id, now),
            )
            conn.execute(
                "UPDATE chat_sessions "
                "SET title = ?, reflected = 0, updated_at = ? WHERE id = ?",
                (new_title, now, session_id),
            )
            src_clean = source if source in {"chat", "idle"} else "chat"
            ctx_str = (
                json.dumps(context_snapshot, ensure_ascii=False)
                if context_snapshot
                else "{}"
            )
            conn.execute(
                "INSERT INTO conversation_archive("
                "session_id, session_title, role, source, content, "
                "badge, artwork_id, context_json, curation_status, created_at"
                ") VALUES(?,?,?,?,?,?,?,?,'raw',?)",
                (
                    session_id,
                    new_title,
                    role,
                    src_clean,
                    clean,
                    badge,
                    artwork_id,
                    ctx_str,
                    now,
                ),
            )
            self._prune_sessions_unlocked(conn)
            return int(cur.lastrowid)

    def get_session_messages(
        self, session_id: int, limit: int = 60
    ) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT m.id, m.session_id, m.role, m.content, m.badge, "
                "m.artwork_id, m.created_at, "
                "a.title AS artwork_title, a.file_path AS artwork_path "
                "FROM chat_messages m "
                "LEFT JOIN artworks a ON a.id = m.artwork_id "
                "WHERE m.session_id = ? "
                "ORDER BY m.id DESC LIMIT ?",
                (session_id, limit),
            ).fetchall()
        out = []
        for r in reversed(rows):
            d = dict(r)
            if d.get("artwork_path"):
                d["artwork_path"] = str(self._resolve_artwork_path(str(d["artwork_path"])))
            out.append(d)
        return out

    def get_archive_stats(self) -> Dict[str, Any]:
        with self._lock, self._connect() as conn:
            counts = {"raw": 0, "approved": 0, "rejected": 0, "total": 0}
            for r in conn.execute(
                "SELECT curation_status, COUNT(*) AS cnt "
                "FROM conversation_archive GROUP BY curation_status"
            ):
                st = str(r["curation_status"])
                c = int(r["cnt"])
                counts[st] = counts.get(st, 0) + c
                counts["total"] += c
            sessions = [
                dict(r)
                for r in conn.execute(
                    "SELECT session_id, MAX(session_title) AS title, "
                    "COUNT(*) AS msg_count, "
                    "SUM(CASE WHEN corrected_content != '' THEN 1 ELSE 0 END) "
                    "AS corrected_count, "
                    "MIN(created_at) AS first_at, MAX(created_at) AS last_at, "
                    "GROUP_CONCAT(DISTINCT curation_status) AS statuses "
                    "FROM conversation_archive "
                    "GROUP BY session_id ORDER BY session_id DESC"
                ).fetchall()
            ]
        return {"counts": counts, "sessions": sessions}

    def set_archive_curation(
        self,
        status: str,
        session_id: Optional[int] = None,
        archive_id: Optional[int] = None,
    ) -> int:
        st = status.strip().lower()
        if st not in {"raw", "approved", "rejected"}:
            raise ValueError("Status harus salah satu: raw, approved, rejected")
        with self._lock, self._connect() as conn:
            if archive_id is not None:
                cur = conn.execute(
                    "UPDATE conversation_archive SET curation_status = ? "
                    "WHERE id = ?",
                    (st, int(archive_id)),
                )
                return cur.rowcount
            if session_id is not None:
                cur = conn.execute(
                    "UPDATE conversation_archive SET curation_status = ? "
                    "WHERE session_id = ?",
                    (st, int(session_id)),
                )
                return cur.rowcount
        return 0

    def set_archive_correction(
        self,
        archive_id: int,
        corrected_text: str,
        status: str = "approved",
    ) -> bool:
        st = status.strip().lower()
        if st not in {"raw", "approved", "rejected"}:
            st = "approved"
        clean = corrected_text.strip()
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "UPDATE conversation_archive "
                "SET corrected_content = ?, curation_status = ? "
                "WHERE id = ? AND role = 'assistant'",
                (clean, st, int(archive_id)),
            )
            return cur.rowcount > 0
    

    # ------------------------------------------------------------------
    # Wadah / Koleksi Karya Shina (Artworks Vault)
    # ------------------------------------------------------------------

    def _resolve_artwork_path(self, raw_path: str) -> Path:
        p = Path(raw_path)
        if p.exists():
            return p
        fname = Path(raw_path.replace('\\', '/')).name
        alt = self.artworks_dir / fname
        return alt

    def add_artwork(
        self, title: str, file_path: Path, mood: str = "playful"
    ) -> int:
        t_clean = " ".join(title.strip().split())[:120] or "Coretan Shina"
        resolved = str(file_path.resolve())
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO artworks(title, file_path, mood, created_at) "
                "VALUES(?,?,?,?) "
                "ON CONFLICT(file_path) DO UPDATE SET title=excluded.title",
                (t_clean, resolved, mood, now),
            )
            if cur.lastrowid:
                return int(cur.lastrowid)
            row = conn.execute(
                "SELECT id FROM artworks WHERE file_path = ?", (resolved,)
            ).fetchone()
            return int(row["id"]) if row else 0

    def list_artworks(self) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, file_path, mood, created_at "
                "FROM artworks ORDER BY id DESC"
            ).fetchall()
        valid: List[Dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            rp = self._resolve_artwork_path(str(item["file_path"]))
            if rp.exists():
                item["file_path"] = str(rp)
                valid.append(item)
        return valid

    def delete_artwork(self, artwork_id: int, remove_file: bool = True) -> None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT file_path FROM artworks WHERE id = ?", (artwork_id,)
            ).fetchone()
            conn.execute("DELETE FROM artworks WHERE id = ?", (artwork_id,))
        if remove_file and row:
            p = Path(row["file_path"])
            if p.exists():
                try:
                    p.unlink()
                except OSError:
                    pass

    # ------------------------------------------------------------------
    # Memori 3-Lapis (Core Profile, Episodic FTS5, Secrets & Reflections)
    # ------------------------------------------------------------------

    def get_profile(self) -> Dict[str, str]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT key, value FROM core_profile"
            ).fetchall()
        return {r["key"]: r["value"] for r in rows}

    def set_profile(self, key: str, value: str) -> None:
        clean = value.strip()
        if not clean:
            return
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            conn.execute(
                "INSERT INTO core_profile(key, value, updated_at) VALUES(?,?,?) "
                "ON CONFLICT(key) DO UPDATE "
                "SET value=excluded.value, updated_at=excluded.updated_at",
                (key, clean[:600], now),
            )

    def add_memory(
        self, topic: str, content: str, importance: int = 5
    ) -> None:
        t, c = topic.strip()[:80], content.strip()[:300]
        if not t or not c:
            return
        imp = max(1, min(10, int(importance)))
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            dup = conn.execute(
                "SELECT id, importance, recall_count FROM episodic_memories "
                "WHERE lower(content) = lower(?) LIMIT 1",
                (c,),
            ).fetchone()
            if dup:
                new_imp = min(10, max(int(dup["importance"]), imp) + 1)
                new_rec = int(dup["recall_count"] or 0) + 1
                conn.execute(
                    "UPDATE episodic_memories "
                    "SET importance = ?, recall_count = ?, last_recalled_at = ? "
                    "WHERE id = ?",
                    (new_imp, new_rec, now, dup["id"]),
                )
                return
            cur = conn.execute(
                "INSERT INTO episodic_memories"
                "(topic, content, importance, created_at, recall_count, last_recalled_at) "
                "VALUES(?,?,?,?,0,'')",
                (t, c, imp, now),
            )
            conn.execute(
                "INSERT INTO episodic_fts(rowid, topic, content) VALUES(?,?,?)",
                (cur.lastrowid, t, c),
            )

    @staticmethod
    def _effective_strength(
        importance: int,
        recall_count: int,
        created_at: str,
        last_recalled_at: str,
        now: datetime,
    ) -> float:
        imp = max(1, min(10, int(importance)))
        rec = max(0, int(recall_count))
        anchor = (last_recalled_at or "").strip() or (created_at or "").strip()
        days_old = 0.0
        if anchor:
            try:
                days_old = max(
                    0.0,
                    (now - datetime.fromisoformat(anchor)).total_seconds() / 86400.0,
                )
            except ValueError:
                days_old = 0.0
        decay_rate = max(0.015, 0.14 - (imp * 0.012) - min(rec, 5) * 0.008)
        decayed = imp * math.exp(-decay_rate * days_old)
        return decayed + min(rec, 6) * 0.45

    def search_memories(
        self,
        query: str,
        limit: int = 4,
        now: Optional[datetime] = None,
        reinforce: bool = True,
    ) -> List[Dict[str, Any]]:
        fts = _fts_query(query)
        if not fts:
            return []
        cur_now = now or datetime.now()
        cand_lim = max(12, limit * 4)
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT m.id, m.topic, m.content, m.importance, m.created_at, "
                "m.recall_count, m.last_recalled_at, bm25(episodic_fts) AS rank "
                "FROM episodic_fts "
                "JOIN episodic_memories m ON m.id = episodic_fts.rowid "
                "WHERE episodic_fts MATCH ? "
                "ORDER BY bm25(episodic_fts) LIMIT ?",
                (fts, cand_lim),
            ).fetchall()
            scored: List[tuple[float, Dict[str, Any]]] = []
            for r in rows:
                imp = int(r["importance"])
                rec = int(r["recall_count"] or 0)
                strength = self._effective_strength(
                    imp, rec, str(r["created_at"]), str(r["last_recalled_at"] or ""), cur_now
                )
                if strength < 0.8 and imp <= 4 and rec == 0:
                    continue
                fts_score = -float(r["rank"] or 0.0)
                score = fts_score * 1.5 + strength * 0.35
                scored.append((
                    score,
                    {
                        "id": int(r["id"]),
                        "topic": r["topic"],
                        "content": r["content"],
                        "importance": imp,
                        "recall_count": rec,
                        "strength": round(strength, 2),
                    },
                ))
            scored.sort(key=lambda item: item[0], reverse=True)
            chosen = [item[1] for item in scored[:limit]]
            if reinforce and chosen:
                now_iso = cur_now.isoformat(timespec="seconds")
                conn.executemany(
                    "UPDATE episodic_memories "
                    "SET recall_count = recall_count + 1, last_recalled_at = ? "
                    "WHERE id = ?",
                    [(now_iso, item["id"]) for item in chosen],
                )
        return chosen

    def list_memories(self, limit: int = 50) -> List[Dict[str, Any]]:
        lim = max(1, min(500, int(limit)))
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, topic, content, importance, recall_count, "
                "last_recalled_at, created_at "
                "FROM episodic_memories ORDER BY id DESC LIMIT ?",
                (lim,),
            ).fetchall()
        return [dict(r) for r in rows]

    def delete_memory(self, memory_id: int) -> bool:
        mid = int(memory_id)
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT id, topic, content FROM episodic_memories WHERE id = ?",
                (mid,),
            ).fetchone()
            if not row:
                return False
            conn.execute(
                "INSERT INTO episodic_fts(episodic_fts, rowid, topic, content) "
                "VALUES('delete', ?, ?, ?)",
                (row["id"], row["topic"], row["content"]),
            )
            conn.execute(
                "DELETE FROM episodic_memories WHERE id = ?",
                (mid,),
            )
            return True

    def add_secret(
        self, title: str, content: str, min_trust: int = 55
    ) -> None:
        slug = re.sub(r"[^a-z0-9_]+", "_", title.lower()).strip("_")[:50]
        c = content.strip()[:250]
        if not slug or len(c) < 12 or c.lower() in {"none", "null", "-"}:
            return
        trust = max(20, min(95, int(min_trust)))
        now = datetime.now().isoformat(timespec="seconds")
        with self._lock, self._connect() as conn:
            unshared_cnt = conn.execute(
                "SELECT COUNT(*) FROM secrets WHERE shared = 0"
            ).fetchone()[0]
            if unshared_cnt >= 12:
                return
            conn.execute(
                "INSERT OR IGNORE INTO secrets"
                "(title, content, min_trust, created_at) VALUES(?,?,?,?)",
                (slug, c, trust, now),
            )

    def get_unlocked_secrets(
        self, closeness: int, limit: int = 2
    ) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, content FROM secrets "
                "WHERE min_trust <= ? AND shared = 0 "
                "ORDER BY min_trust ASC LIMIT ?",
                (closeness, limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_secret_shared(self, title: str) -> None:
        clean = title.strip().lower()
        if not clean or clean in {"none", "null", "-"}:
            return
        with self._lock, self._connect() as conn:
            conn.execute(
                "UPDATE secrets SET shared = 1 WHERE lower(title) = ?",
                (clean,),
            )

    def build_memory_context(self, query: str, closeness: int) -> str:
        profile = self.get_profile()
        memories = self.search_memories(query, limit=3)
        with self._lock, self._connect() as conn:
            unlocked = conn.execute(
                "SELECT content FROM secrets "
                "WHERE min_trust <= ? AND shared = 0 "
                "ORDER BY min_trust ASC LIMIT 1",
                (closeness,),
            ).fetchall()

        lines: List[str] = []
        if profile.get("user_summary"):
            lines.append(
                "- Latar tentang dia (ungkit kalau nyambung aja): "
                + profile["user_summary"]
            )
        for m in memories:
            lines.append(f"- Ingatan ({m['topic']}): {m['content']}")
        for s in unlocked:
            lines.append(
                f"- Isi hati terpendam yang mulai boleh dibuka kalau pas: {s['content']}"
            )
        return "\n".join(lines)

    def run_reflection(
        self, history: List[Dict[str, str]], state_summary: str = ""
    ) -> bool:
        if len(history) < 2:
            return False
        lines = []
        for m in history[-12:]:
            who = "Dia" if m["role"] == "user" else "Yumina Shina"
            lines.append(f"{who}: {m['content'][:220]}")
        convo = "\n".join(lines)
        prompt = "\n".join([
            "Rangkum sesi obrolan Yumina Shina dan Sonatha ini ke JSON.",
            f"Suasana: {state_summary}" if state_summary else "",
            "Transkrip:",
            convo,
            "Balas HANYA JSON datar dengan kunci string (isi string kosong jika tidak ada):",
            "- user_summary: fakta stabil nyata ttg Sonatha yg jelas dia ucapkan "
            "(BUKAN dugaan/cemburu/emosi sesaat), atau kosong",
            "- user_summary_confirmed: true HANYA jika fakta di user_summary "
            "benar-benar fakta nyata terkonfirmasi, selain itu false",
            "- mem_topic: topik bahasan utama sesi ini (2-4 kata) atau kosong",
            "- mem_content: 1 kalimat ringkas apa yg diceritakan Sonatha, atau kosong",
            "- mem_importance: angka 5 sampai 9",
            "- session_summary: 1 kalimat ringkasan obrolan sesi ini",
            "- inner_thought: 1 kalimat isi hati jujur Yumina Shina",
            "- new_secret_title: kode unik snake_case (2-3 kata) jika muncul "
            "perasaan/gengsi terpendam baru di hati Yumina Shina, atau kosong",
            "- new_secret_content: 1 kalimat rahasia batin baru Yumina Shina "
            "(pakai sudut pandang 'Aku...'), atau kosong",
            "- new_secret_trust: angka 45 sampai 85",
        ])
        res = self.llm.chat_json(
            [{"role": "user", "content": prompt}],
            {"num_predict": 240},
        )
        if not res:
            return False
        u_sum = str(res.get("user_summary", "")).strip()
        u_conf = res.get("user_summary_confirmed") is True
        if u_conf and u_sum.lower() not in _PLACEHOLDER_VALS and len(u_sum) >= 8:
            self.merge_profile_note("user_summary", u_sum)
        mt = str(res.get("mem_topic", "")).strip()
        mc = str(res.get("mem_content", "")).strip()
        if (
            mt.lower() not in _PLACEHOLDER_VALS
            and mc.lower() not in _PLACEHOLDER_VALS
            and len(mc) >= 8
        ):
            imp = _safe_int(res.get("mem_importance"), 6)
            self.add_memory(mt, mc, imp)
        s_sum = str(res.get("session_summary", "")).strip()
        thought = str(res.get("inner_thought", "")).strip()
        if s_sum or thought:
            self.add_diary_entry(s_sum, thought)
        sec_t = str(res.get("new_secret_title", "")).strip()
        sec_c = str(res.get("new_secret_content", "")).strip()
        if (
            sec_t.lower() not in _PLACEHOLDER_VALS
            and sec_c.lower() not in _PLACEHOLDER_VALS
        ):
            sec_tr = _safe_int(res.get("new_secret_trust"), 60)
            self.add_secret(sec_t, sec_c, sec_tr)
        return True

    def merge_profile_note(self, key: str, new_note: str) -> None:
        clean = new_note.strip(" ;,-.")
        if not clean or clean.lower() in {"none", "null", "-"}:
            return
        cur = self.get_profile().get(key, "").strip()
        if clean.lower() in cur.lower():
            return
        merged = f"{cur}; {clean}" if cur else clean
        if len(merged) > 580:
            parts = [x.strip() for x in merged.split(";") if x.strip()]
            while len("; ".join(parts)) > 580 and len(parts) > 1:
                parts.pop(0)
            merged = "; ".join(parts)
        self.set_profile(key, merged)

    def add_diary_entry(self, summary: str, thought: str) -> None:
        s_clean = summary.strip()
        t_clean = thought.strip()
        if not s_clean and not t_clean:
            return
        now = datetime.now().isoformat(timespec="seconds")
        sql = (
            "INSERT INTO reflections"
            "(session_summary, inner_thought, created_at) "
            "VALUES(?,?,?)"
        )
        with self._lock, self._connect() as conn:
            conn.execute(sql, (s_clean[:400], t_clean[:300], now))

    def get_archive_session_messages(
        self, session_id: int
    ) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT id, role, source, content, corrected_content, "
                "badge, curation_status, created_at "
                "FROM conversation_archive "
                "WHERE session_id = ? ORDER BY id ASC",
                (int(session_id),),
            ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _format_archive_context(ctx_raw: str) -> str:
        try:
            ctx = json.loads(ctx_raw or "{}")
        except json.JSONDecodeError:
            return ""
        if not isinstance(ctx, dict) or not ctx:
            return ""
        lines: List[str] = []
        if ctx.get("time_label"):
            lines.append(f"- Sekarang: {ctx['time_label']}")
        if ctx.get("mood"):
            lines.append(
                f"- Suasana hatimu: {ctx['mood']} "
                f"(Kedekatan {ctx.get('closeness', 45)}/100, "
                f"Cemburu {ctx.get('jealousy', 0)}/100)"
            )
        if ctx.get("daily_world"):
            lines.append(str(ctx["daily_world"]))
        if ctx.get("memory_context"):
            lines.append(str(ctx["memory_context"]))
        if ctx.get("extra_cue"):
            lines.append(str(ctx["extra_cue"]))
        return "\n".join(lines).strip()

    def export_archive_jsonl(
        self,
        out_path: Path,
        include_raw: bool = False,
        include_idle: bool = False,
        system_core: str = "",
        window_msgs: int = 10,
    ) -> Dict[str, Any]:
        allowed = ("approved", "raw") if include_raw else ("approved",)
        placeholders = ",".join("?" for _ in allowed)
        idle_clause = "" if include_idle else "AND source = 'chat' "
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT id, session_id, role, source, content, "
                f"corrected_content, context_json "
                f"FROM conversation_archive "
                f"WHERE curation_status IN ({placeholders}) "
                f"{idle_clause}"
                f"ORDER BY session_id ASC, id ASC",
                allowed,
            ).fetchall()

        sessions: Dict[int, List[Dict[str, Any]]] = {}
        for r in rows:
            sid = int(r["session_id"])
            sessions.setdefault(sid, []).append(dict(r))

        samples: List[Dict[str, Any]] = []
        exported_turns = 0
        used_sessions = 0

        for _sid, items in sessions.items():
            turns: List[Dict[str, str]] = []
            last_ctx = ""
            for item in items:
                role = str(item["role"])
                text = (
                    str(item["corrected_content"]).strip()
                    or str(item["content"]).strip()
                )
                if not text or role not in {"user", "assistant"}:
                    continue
                if role == "assistant" and not turns:
                    continue
                if turns and turns[-1]["role"] == role:
                    # Hindari menumpuk dua balasan terpisah menjadi tembok teks;
                    # simpan versi paling akhir jika role sama berurutan.
                    turns[-1]["content"] = text
                else:
                    turns.append({"role": role, "content": text})
                if role == "assistant":
                    ctx_txt = self._format_archive_context(
                        str(item.get("context_json", "{}"))
                    )
                    if ctx_txt:
                        last_ctx = ctx_txt

            if turns and turns[-1]["role"] == "user":
                turns.pop()
            if len(turns) < 2:
                continue

            used_sessions += 1
            step = max(2, int(window_msgs) - (int(window_msgs) % 2))
            for idx in range(0, len(turns), step):
                chunk = turns[idx : idx + step]
                if len(chunk) < 2:
                    continue
                sys_parts = [p for p in (system_core.strip(), last_ctx) if p]
                sys_msg = "\n\n".join(sys_parts)
                msgs = (
                    [{"role": "system", "content": sys_msg}] + chunk
                    if sys_msg
                    else chunk
                )
                samples.append({"messages": msgs})
                exported_turns += len(chunk)

        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as fh:
            for s in samples:
                fh.write(json.dumps(s, ensure_ascii=False) + "\n")

        return {
            "sessions": used_sessions,
            "samples": len(samples),
            "messages": exported_turns,
            "path": str(out_path),
        }
