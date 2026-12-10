#!/usr/bin/env python3
"""Manajemen proyek & brankas ingatan terenkripsi Shina (setara php artisan)."""

import hashlib
import hmac
import io
import os
import secrets
import sqlite3
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENV_FILE = ROOT / ".env"
DATA_DIR = ROOT / "data"
DB_FILE = DATA_DIR / "shina.db"
STATE_FILE = DATA_DIR / "shina_state.json"
WORLD_FILE = DATA_DIR / "shina_world.json"
ARTWORKS_DIR = DATA_DIR / "artworks"
VAULT_FILE = DATA_DIR / "shina_memory.vault"
MAGIC = b"SHINAVAULT1"


def _read_key() -> str:
    env_val = os.environ.get("SHINA_KEY", "").strip()
    if env_val:
        return env_val
    if ENV_FILE.exists():
        for raw in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            if k.strip() == "SHINA_KEY":
                return v.strip().strip('"').strip("'")
    return ""


def _xor_keystream(data: bytes, enc_key: bytes, nonce: bytes) -> bytes:
    out = bytearray(len(data))
    mv = memoryview(data)
    pos = 0
    counter = 0
    total = len(data)
    while pos < total:
        block = hmac.digest(
            enc_key, nonce + counter.to_bytes(8, "big"), "sha256"
        )
        chunk = mv[pos : pos + 32]
        n = len(chunk)
        b_int = int.from_bytes(chunk, "big") ^ int.from_bytes(block[:n], "big")
        out[pos : pos + n] = b_int.to_bytes(n, "big")
        pos += n
        counter += 1
    return bytes(out)


def encrypt_blob(plain: bytes, secret: str) -> bytes:
    salt = os.urandom(16)
    nonce = os.urandom(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256", secret.encode("utf-8"), salt, 200_000, dklen=64
    )
    enc_key, mac_key = dk[:32], dk[32:]
    cipher = _xor_keystream(plain, enc_key, nonce)
    header_and_body = MAGIC + salt + nonce + cipher
    tag = hmac.digest(mac_key, header_and_body, "sha256")
    return header_and_body + tag


def decrypt_blob(blob: bytes, secret: str) -> bytes:
    min_len = len(MAGIC) + 16 + 16 + 32
    if len(blob) < min_len or not blob.startswith(MAGIC):
        raise ValueError("Format file vault tidak dikenali atau rusak.")
    tag = blob[-32:]
    header_and_body = blob[:-32]
    off = len(MAGIC)
    salt = header_and_body[off : off + 16]
    nonce = header_and_body[off + 16 : off + 32]
    cipher = header_and_body[off + 32 :]
    dk = hashlib.pbkdf2_hmac(
        "sha256", secret.encode("utf-8"), salt, 200_000, dklen=64
    )
    enc_key, mac_key = dk[:32], dk[32:]
    expected_tag = hmac.digest(mac_key, header_and_body, "sha256")
    if not hmac.compare_digest(tag, expected_tag):
        raise PermissionError(
            "SHINA_KEY di .env salah! Gembok ingatan tidak bisa dibuka."
        )
    return _xor_keystream(cipher, enc_key, nonce)


def cmd_key_generate() -> None:
    cur = _read_key()
    if cur:
        print("ℹ️  SHINA_KEY sudah terpasang di .env (tidak ditimpa).")
        return
    new_key = secrets.token_urlsafe(32)
    ENV_FILE.write_text(
        "# Simpan kunci ini baik-baik untuk buka ingatan di laptop/OS lain!\n"
        f"SHINA_KEY={new_key}\n",
        encoding="utf-8",
    )
    print("✅ File .env berhasil dibuat dengan SHINA_KEY baru!")
    print(f"🔑 Kunci kamu: {new_key}")
    print("   (Catat/simpan kunci ini buat dipakai di Windows/laptop lain ya!)")


def cmd_pack() -> None:
    secret = _read_key()
    if len(secret) < 6:
        print(
            "❌ SHINA_KEY belum diatur di .env (minimal 6 karakter).\n"
            "   Jalankan `python manage.py key:generate` atau isi SHINA_KEY di .env dulu!"
        )
        sys.exit(1)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    packed_items = []
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        if DB_FILE.exists():
            with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tmp:
                tmp_path = Path(tmp.name)
            try:
                src = sqlite3.connect(DB_FILE)
                dst = sqlite3.connect(tmp_path)
                src.backup(dst)
                dst.close()
                src.close()
                zf.write(tmp_path, arcname="shina.db")
                packed_items.append("shina.db")
            finally:
                if tmp_path.exists():
                    tmp_path.unlink()

        if STATE_FILE.exists():
            zf.write(STATE_FILE, arcname="shina_state.json")
            packed_items.append("shina_state.json")

        if WORLD_FILE.exists():
            zf.write(WORLD_FILE, arcname="shina_world.json")
            packed_items.append("shina_world.json")

        if ARTWORKS_DIR.exists():
            svg_cnt = 0
            for svg in sorted(ARTWORKS_DIR.glob("*.svg")):
                zf.write(svg, arcname=f"artworks/{svg.name}")
                svg_cnt += 1
            if svg_cnt:
                packed_items.append(f"{svg_cnt} karya SVG")

    if not packed_items:
        print("⚠️  Belum ada data ingatan di folder data/ untuk dibungkus.")
        sys.exit(1)

    encrypted = encrypt_blob(buf.getvalue(), secret)
    VAULT_FILE.write_bytes(encrypted)
    kb = len(encrypted) / 1024
    print(
        f"🔒 Berhasil mengunci ({', '.join(packed_items)}) -> "
        f"{VAULT_FILE.relative_to(ROOT)} ({kb:.1f} KB)"
    )


def cmd_unpack() -> None:
    secret = _read_key()
    if not secret:
        print("❌ Isi dulu SHINA_KEY yang sama di file .env sebelum unpack!")
        sys.exit(1)
    if not VAULT_FILE.exists():
        print(f"❌ File {VAULT_FILE.relative_to(ROOT)} belum ada.")
        sys.exit(1)

    try:
        plain = decrypt_blob(VAULT_FILE.read_bytes(), secret)
    except Exception as exc:
        print(f"❌ {exc}")
        sys.exit(1)

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    ARTWORKS_DIR.mkdir(parents=True, exist_ok=True)
    # Bersihkan file WAL sisa bila ada sebelum menimpa shina.db
    for ext in ("-wal", "-shm"):
        wal = Path(str(DB_FILE) + ext)
        if wal.exists():
            wal.unlink()

    with zipfile.ZipFile(io.BytesIO(plain), "r") as zf:
        for member in zf.namelist():
            if member == "shina.db":
                DB_FILE.write_bytes(zf.read(member))
            elif member == "shina_state.json":
                STATE_FILE.write_bytes(zf.read(member))
            elif member == "shina_world.json":
                WORLD_FILE.write_bytes(zf.read(member))
            elif member.startswith("artworks/") and member.endswith(".svg"):
                fname = Path(member).name
                (ARTWORKS_DIR / fname).write_bytes(zf.read(member))

    print("✅ Ingatan, perasaan, dunia harian, & koleksi karya Yumina Shina berhasil dipulihkan!")


def cmd_migrate() -> None:
    from shina_core.memory import ShinaMemory
    from shina_core.state import ShinaState

    ShinaMemory()
    st = ShinaState()
    st.save()
    print("✅ Struktur database & state Yumina Shina siap dipakai!")


def cmd_archive_stats() -> None:
    from shina_core.memory import ShinaMemory

    info = ShinaMemory().get_archive_stats()
    c = info["counts"]
    print(
        f"📚 Arsip Percakapan Yumina Shina — Total: {c['total']} pesan "
        f"(raw={c.get('raw', 0)}, approved={c.get('approved', 0)}, "
        f"rejected={c.get('rejected', 0)})"
    )
    for s in info["sessions"]:
        print(
            f"  • Sesi #{s['session_id']} [{s['statuses']}] "
            f"{s['title']} ({s['msg_count']} pesan, "
            f"polesan={s['corrected_count']})"
        )


def cmd_archive_status(args: list[str]) -> None:
    from shina_core.memory import ShinaMemory

    if len(args) < 3 or args[1] not in {"--session", "--id"}:
        print(
            "Gunakan: python manage.py archive:status "
            "<raw|approved|rejected> <--session ID | --id ARCHIVE_ID>"
        )
        sys.exit(1)
    status, flag = args[0], args[1]
    try:
        target = int(args[2])
    except ValueError:
        print("❌ ID harus berupa angka.")
        sys.exit(1)
    mem = ShinaMemory()
    try:
        updated = (
            mem.set_archive_curation(status, session_id=target)
            if flag == "--session"
            else mem.set_archive_curation(status, archive_id=target)
        )
    except ValueError as exc:
        print(f"❌ {exc}")
        sys.exit(1)
    print(f"✅ {updated} baris arsip diubah ke status '{status.strip().lower()}'.")


def cmd_archive_correct(args: list[str]) -> None:
    from shina_core.memory import ShinaMemory

    if len(args) < 2:
        print(
            "Gunakan: python manage.py archive:correct "
            '<ARCHIVE_ID> "<balasan polesan>"'
        )
        sys.exit(1)
    try:
        aid = int(args[0])
    except ValueError:
        print("❌ ARCHIVE_ID harus berupa angka.")
        sys.exit(1)
    text = " ".join(args[1:])
    ok = ShinaMemory().set_archive_correction(aid, text)
    if not ok:
        print("❌ ID arsip tidak ditemukan atau bukan balasan assistant.")
        sys.exit(1)
    print(f"✅ Balasan arsip #{aid} berhasil dipoles & ditandai 'approved'!")


def cmd_memory_list(args: list[str]) -> None:
    from shina_core.memory import ShinaMemory

    limit = 30
    if args:
        try:
            limit = int(args[0])
        except ValueError:
            print("❌ Batas jumlah harus berupa angka.")
            sys.exit(1)

    rows = ShinaMemory().list_memories(limit=limit)
    if not rows:
        print("📭 Belum ada ingatan episodik tersimpan.")
        return
    print(f"🧠 Daftar Ingatan Episodik ({len(rows)} terbaru):")
    for m in rows:
        print(
            f"  • [#{m['id']}] (imp={m['importance']}) "
            f"{m['topic']} — {m['content']} ({m['created_at']})"
        )


def cmd_memory_forget(args: list[str]) -> None:
    from shina_core.memory import ShinaMemory

    if not args:
        print("Gunakan: python manage.py memory:forget <MEMORY_ID>")
        sys.exit(1)
    try:
        mid = int(args[0])
    except ValueError:
        print("❌ MEMORY_ID harus berupa angka.")
        sys.exit(1)

    ok = ShinaMemory().delete_memory(mid)
    if not ok:
        print(f"❌ Ingatan #{mid} tidak ditemukan.")
        sys.exit(1)
    print(f"🗑️  Ingatan #{mid} berhasil dihapus dari memori & indeks FTS5.")


def cmd_archive_show(args: list[str]) -> None:
    from shina_core.memory import ShinaMemory

    if not args:
        print("Gunakan: python manage.py archive:show <SESSION_ID>")
        sys.exit(1)
    try:
        sid = int(args[0])
    except ValueError:
        print("❌ SESSION_ID harus berupa angka.")
        sys.exit(1)

    rows = ShinaMemory().get_archive_session_messages(sid)
    if not rows:
        print(f"📭 Tidak ada pesan di arsip sesi #{sid}.")
        return
    print(f"💬 Isi Arsip Sesi #{sid} ({len(rows)} pesan):")
    for r in rows:
        txt = (r["corrected_content"] or r["content"]).replace("\n", " / ")
        mark = "✏️ " if r["corrected_content"] else ""
        print(
            f"  [#{r['id']}] [{r['curation_status']}] {r['role']}: "
            f"{mark}{txt[:140]}"
        )


def cmd_export_jsonl(args: list[str]) -> None:
    from shina_core.config import DATA_DIR
    from shina_core.memory import ShinaMemory
    from shina_core.persona import PERSONA_CORE

    include_raw = "--include-raw" in args
    include_idle = "--include-idle" in args
    out_path = DATA_DIR / "exports" / "shina_train.jsonl"
    if "--out" in args:
        idx = args.index("--out")
        if idx + 1 >= len(args):
            print("❌ Sertakan path setelah --out.")
            sys.exit(1)
        out_path = Path(args[idx + 1])

    res = ShinaMemory().export_archive_jsonl(
        out_path=out_path,
        include_raw=include_raw,
        include_idle=include_idle,
        system_core=PERSONA_CORE,
    )
    print(
        f"📦 Ekspor selesai: {res['samples']} sampel multi-turn "
        f"({res['messages']} pesan dari {res['sessions']} sesi) -> {res['path']}"
    )


def main() -> None:
    cmd = sys.argv[1].lower() if len(sys.argv) > 1 else "help"
    rest = sys.argv[2:]
    if cmd == "key:generate":
        cmd_key_generate()
    elif cmd == "pack":
        cmd_pack()
    elif cmd == "unpack":
        cmd_unpack()
    elif cmd == "migrate":
        cmd_migrate()
    elif cmd == "archive:stats":
        cmd_archive_stats()
    elif cmd == "archive:status":
        cmd_archive_status(rest)
    elif cmd == "archive:correct":
        cmd_archive_correct(rest)
    elif cmd == "archive:show":
        cmd_archive_show(rest)
    elif cmd == "export:jsonl":
        cmd_export_jsonl(rest)
    elif cmd == "memory:list":
        cmd_memory_list(rest)
    elif cmd == "memory:forget":
        cmd_memory_forget(rest)
    else:
        print("Perintah manage.py Yumina Shina:")
        print("  python manage.py key:generate    # Buat .env & kunci acak baru")
        print("  python manage.py pack            # Enkripsi ingatan -> data/shina_memory.vault")
        print("  python manage.py unpack          # Pulihkan ingatan dari data/shina_memory.vault")
        print("  python manage.py migrate         # Siapkan/migrasi struktur DB")
        print("  python manage.py archive:stats   # Rekap arsip percakapan & kurasi")
        print("  python manage.py archive:status <status> <--session ID|--id ID>")
        print('  python manage.py archive:correct <archive_id> "<balasan polesan>"')
        print("  python manage.py archive:show <session_id>  # Intip isi arsip sesi")
        print("  python manage.py export:jsonl [--include-raw] [--include-idle] [--out path]")
        print("  python manage.py memory:list [limit]   # Lihat daftar ingatan episodik")
        print("  python manage.py memory:forget <id>    # Hapus ingatan episodik berdasarkan ID")


if __name__ == "__main__":
    main()
