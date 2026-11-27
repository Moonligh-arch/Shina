#!/usr/bin/env python3
import atexit
import contextlib
import os
import sys
try:
    import termios
except ImportError:
    termios = None  # Windows tidak punya termios
from typing import Iterator

from shina_core.engine import ShinaEngine


@contextlib.contextmanager
def _lock_typing() -> Iterator[None]:
    if termios is None or not sys.stdin.isatty():
        yield
        return
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        new = termios.tcgetattr(fd)
        new[3] = new[3] & ~termios.ECHO
        termios.tcsetattr(fd, termios.TCSADRAIN, new)
        yield
    finally:
        termios.tcflush(fd, termios.TCIFLUSH)
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def print_header(engine: ShinaEngine) -> None:
    sess = engine.memory.get_session(engine.current_session_id)
    title = sess["title"] if sess else "Obrolan Baru"
    print("=" * 62)
    print(f"  SHINA  •  {engine.get_badge()}")
    print(f"  {engine.format_now()}")
    print(f"  Sesi Aktif: {title}  (/history • /karya • /new • /exit)")
    print("=" * 62)


def print_recent_tail(engine: ShinaEngine) -> None:
    msgs = engine.get_current_messages()
    if not msgs:
        return
    print("  [Melanjutkan obrolan terakhir:]")
    for m in msgs[-4:]:
        who = "Kamu" if m["role"] == "user" else "Shina"
        txt = m["content"].replace("\n", " ")
        if len(txt) > 76:
            txt = txt[:75] + "…"
        print(f"   {who}: {txt}")
    print("-" * 62)


def main() -> None:
    engine = ShinaEngine()
    atexit.register(engine.shutdown)
    print_header(engine)
    print_recent_tail(engine)

    while True:
        try:
            user_text = input("\nKamu > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\nSampai ketemu lagi ya...")
            engine.shutdown()
            break

        if not user_text:
            continue

        cmd = user_text.lower()
        if cmd in {"exit", "keluar", "/exit", "/quit"}:
            print("Sampai ketemu lagi ya...")
            engine.shutdown()
            break
        if cmd in {"clear", "/clear"}:
            os.system("cls" if os.name == "nt" else "clear")
            print_header(engine)
            continue
        if cmd == "/new":
            engine.new_session()
            print("[Mulai obrolan baru — ingatan & hati tetap jalan]")
            continue
        if cmd.startswith("/history") or cmd.startswith("/riwayat"):
            parts = user_text.split()
            sessions = engine.list_sessions()
            if len(parts) == 2 and parts[1].isdigit():
                idx = int(parts[1]) - 1
                if 0 <= idx < len(sessions):
                    target = sessions[idx]
                    engine.switch_session(int(target["id"]))
                    print(f"[Pindah ke sesi: {target['title']}]")
                    print_recent_tail(engine)
                else:
                    print("[Nomor sesi tidak ditemukan]")
                continue
            print("\n=== RIWAYAT OBROLAN (MAKS 5 SESI) ===")
            for i, s in enumerate(sessions, 1):
                cur = "*" if s["id"] == engine.current_session_id else " "
                cnt = int(s.get("msg_count", 0)) // 2
                print(f" {cur} {i}. {s['title']} ({cnt} chat)")
            print("Ketik '/history <nomor>' untuk membuka sesi tersebut.")
            continue
        if cmd in {"/karya", "/galeri"}:
            arts = engine.list_artworks()
            print(f"\n=== KOLEKSI KARYA SHINA ({len(arts)}) ===")
            if not arts:
                print(" (Belum ada karya tersimpan)")
            for a in arts:
                print(
                    f" - [{a['id']}] {a['title']} "
                    f"({a['created_at']}) -> {a['file_path']}"
                )
            continue

        print(
            f"\nShina ({engine.get_badge()}) > ",
            end="",
            flush=True,
        )
        try:
            on_st = lambda s: print(s, end="", flush=True)
            with _lock_typing():
                for token in engine.chat_stream(
                    user_text, on_status=on_st
                ):
                    print(token, end="", flush=True)
                print()
            if engine.last_artwork_path:
                print(
                    f"[🎨 Tersimpan di Koleksi Karya: "
                    f"{engine.last_artwork_title} -> "
                    f"{engine.last_artwork_path}]"
                )
        except KeyboardInterrupt:
            print("\n")
        except Exception as e:
            print(f"\n[Koneksi terputus: {e}]")


if __name__ == "__main__":
    main()
