#!/usr/bin/env python3
"""
yumina_cli.py

Entry point CLI untuk Yumina AI Coding Assistant.
Menghubungkan pengguna dengan model lokal (Qwen3.5:4b via Ollama)
dengan integrasi Pycairo, memory context, dan conversation archive.
"""

import os
import sys
import atexit
from pathlib import Path

# Konfigurasi encoding UTF-8 untuk terminal Windows agar aman menangani emoji/karakter non-ASCII
if sys.platform == "win32":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# Pastikan workspace root ada di sys.path
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.coding_engine import CodingAssistant, ExecutionResult


def print_banner():
    """Menampilkan banner selamat datang CLI Yumina."""
    banner = r"""
============================================================
              Y  U  M  I  N  A   C  L  I
         Local AI Coding Assistant (Pycairo)
============================================================
 Perintah khusus:
   'exit' / 'quit' / 'keluar' : Keluar dari program
   'new'                      : Mulai sesi percakapan baru
   'clear' / 'cls'            : Bersihkan layar terminal
============================================================
"""
    print(banner.strip())
    print()


def display_execution_result(result: ExecutionResult):
    """Menampilkan ringkasan hasil validasi dan eksekusi kode ke CLI."""
    print()
    print("-" * 50)
    if result.success:
        print("[Eksekusi Kode Berhasil]")
        if result.python_file:
            # Tampilkan path relatif terhadap root project
            rel_py = os.path.relpath(result.python_file, PROJECT_ROOT)
            print(f"Python file : {rel_py}")

        if result.output_files:
            for out in result.output_files:
                rel_out = os.path.relpath(out, PROJECT_ROOT)
                print(f"Output      : {rel_out}")
        else:
            if result.stdout.strip():
                print("Output:")
                print(result.stdout.strip())

        if result.self_corrected:
            print("(Catatan: Kode berhasil diperbaiki otomatis melalui self-correction)")
    else:
        print("[Eksekusi Kode Mengalami Masalah]")
        if result.python_file:
            rel_py = os.path.relpath(result.python_file, PROJECT_ROOT)
            print(f"Python file : {rel_py}")
        if result.error_message:
            print(f"Error       :\n{result.error_message}")
        if result.stderr.strip() and result.stderr.strip() != (result.error_message or "").strip():
            print(f"Stderr      :\n{result.stderr.strip()}")
    print("-" * 50)
    print()


def main():
    print_banner()

    try:
        assistant = CodingAssistant()
    except Exception as e:
        print(f"[Fatal Error] Gagal menginisialisasi Yumina Assistant: {e}")
        sys.exit(1)

    # Pastikan session dipromosikan saat aplikasi ditutup
    atexit.register(assistant.promote_session)

    while True:
        try:
            user_input = input("You > ").strip()
        except (KeyboardInterrupt, EOFError):
            print("\n\nSampai jumpa, Sonatha!")
            assistant.promote_session()
            break

        if not user_input:
            continue

        cmd = user_input.lower()
        if cmd in {"exit", "quit", "keluar"}:
            print("\nSampai jumpa, Sonatha! Sesi percakapan telah disimpan.")
            assistant.promote_session()
            break

        if cmd in {"clear", "cls"}:
            os.system("cls" if os.name == "nt" else "clear")
            print_banner()
            continue

        if cmd == "new":
            assistant.promote_session()
            print("\n[Memulai sesi percakapan baru...]\n")
            assistant = CodingAssistant()
            continue

        print("\nYumina > ", end="", flush=True)

        def stream_callback(token: str):
            print(token, end="", flush=True)

        try:
            _, exec_result = assistant.send_user_message_stream(
                user_input,
                on_token=stream_callback
            )
            print()

            if exec_result is not None:
                display_execution_result(exec_result)

        except Exception as e:
            print(f"\n[Terjadi kesalahan saat memproses pesan: {e}]")

        print()


if __name__ == "__main__":
    main()
