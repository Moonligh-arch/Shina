#!/usr/bin/env python3
"""Skrip developer untuk mengintip isi database & state Yumina Shina."""

import sqlite3

from shina_core.config import DB_PATH, STATE_FILE
from shina_core.memory import ShinaMemory

if STATE_FILE.exists():
    print("=== STATE ===")
    print(STATE_FILE.read_text(encoding="utf-8"))

if not DB_PATH.exists():
    print("Database belum dibuat:", DB_PATH)
    raise SystemExit(0)

# Pastikan migrasi tabel baru & sinkronisasi karya terpasang
ShinaMemory(db_path=DB_PATH)

conn = sqlite3.connect(DB_PATH)
conn.row_factory = sqlite3.Row

print("\n=== CHAT SESSIONS (MAX 5) ===")
q_sess = (
    "SELECT s.id, s.title, s.updated_at, COUNT(m.id) AS cnt "
    "FROM chat_sessions s LEFT JOIN chat_messages m ON m.session_id = s.id "
    "GROUP BY s.id ORDER BY s.updated_at DESC, s.id DESC"
)
for r in conn.execute(q_sess):
    print(
        f"- [#{r['id']}] {r['title']} "
        f"({r['cnt']} pesan, update: {r['updated_at']})"
    )

print("\n=== CONVERSATION ARCHIVE (PERMANENT) ===")
for r in conn.execute(
    "SELECT curation_status, COUNT(*) AS cnt "
    "FROM conversation_archive GROUP BY curation_status"
):
    print(f"- status={r['curation_status']}: {r['cnt']} pesan")

print("\n=== ARTWORKS VAULT ===")
q_art = "SELECT id, title, mood, created_at, file_path FROM artworks ORDER BY id DESC"
for r in conn.execute(q_art):
    print(
        f"- [#{r['id']}] {r['title']} "
        f"(mood={r['mood']}, {r['created_at']}) -> {r['file_path']}"
    )

print("\n=== CORE PROFILE ===")
for r in conn.execute("SELECT key, value FROM core_profile"):
    print(f"- {r['key']}: {r['value']}")

print("\n=== EPISODIC MEMORIES (LATEST 10) ===")
q_mem = (
    "SELECT id, topic, content, importance "
    "FROM episodic_memories ORDER BY id DESC LIMIT 10"
)
for r in conn.execute(q_mem):
    print(f"[{r['id']}] ({r['importance']}) {r['topic']}: {r['content']}")

print("\n=== SECRETS ===")
for r in conn.execute(
    "SELECT title, min_trust, shared, content FROM secrets"
):
    print(
        f"- {r['title']} (trust>={r['min_trust']}, shared={r['shared']}): "
        f"{r['content']}"
    )

print("\n=== REFLECTIONS (LATEST 5) ===")
q_ref = (
    "SELECT created_at, session_summary, inner_thought "
    "FROM reflections ORDER BY id DESC LIMIT 5"
)
for r in conn.execute(q_ref):
    print(
        f"- [{r['created_at']}] {r['session_summary']} | "
        f"Batin: {r['inner_thought']}"
    )
