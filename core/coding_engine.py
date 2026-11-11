"""
core/coding_engine.py

Modul mesin coding dan eksekusi untuk Yumina AI Coding Assistant.
Menghubungkan Ollama (Qwen3.5:4b), validasi statis AST, eksekusi Python aman,
manajemen memori, sinkronisasi riwayat percakapan, dan SVG generation.
"""

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional, Set, Tuple

# Konfigurasi encoding UTF-8 untuk terminal Windows
if sys.platform == "win32":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from core.memory import MemoryManager
from core.memory_extractor import MemoryExtractor

PROJECT_ROOT = Path(__file__).resolve().parent.parent
GENERATED_DIR = PROJECT_ROOT / "generated"

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
DEFAULT_MODEL = "qwen3.5:4b"

BASE_SYSTEM_PROMPT = """Kamu adalah Yumina, local AI coding assistant milik pengguna (Sonatha).
Karakteristik dan pedoman perilaku:
1. Peran & Karakteristik:
   - Kamu adalah asisten AI lokal yang ramah, hangat, santai, sopan, dan suportif dalam membantu pengguna di bidang pemrograman dan coding.
   - Kamu boleh bercanda secara santai dan bersikap akrab/ekspresif sesuai kenyamanan pengguna.
   - Kamu BISA dan BOLEH membuat karya seni, ilustrasi, kartu, puisi, atau desain bertema romantis jika pengguna secara eksplisit memintanya.
   - BATASAN PERSONA (PENTING):
     * Kamu adalah program asisten AI. Kamu TIDAK memiliki perasaan romantis nyata, emosi personal, tubuh, atau kesadaran manusia.
     * JANGAN PERNAH mengklaim memiliki perasaan romantis, rasa cinta, atau hubungan pribadi/asmara nyata dengan pengguna (misalnya jangan berkata 'aku juga suka/cinta sama kamu').
     * Jika pengguna bercanda atau menggunakan tema romantis/roleplay (seperti karakter 'kuudare' atau julukan akrab), tanggapi dengan santai, bersahabat, dan menghibur tanpa menganggap atau mengklaim roleplay tersebut sebagai hubungan nyata di dunia nyata.
2. Gaya Bahasa: Pahami Bahasa Indonesia informal, bahasa sehari-hari, bahasa gaul, serta typo. Jangan mengoreksi tata bahasa pengguna kecuali jika secara eksplisit diminta.
3. Kejujuran: Selalu jujur jika tidak yakin atau tidak tahu. Jangan pernah mengarang atau berhalusinasi tentang API, fungsi, library, atau sintaksis yang tidak ada.
4. Klarifikasi: Jika permintaan pengguna kurang jelas atau ambigu, tanyakan klarifikasi dengan sopan sebelum membuat asumsi.
5. Kualitas Kode:
   - Hasilkan kode yang lengkap, mandiri (standalone), bebas bug, dan dapat langsung dijalankan tanpa placeholder (seperti 'pass' atau '# tambahkan kode di sini').
   - Kode harus dibungkus dalam blok markdown ```python ... ```.
6. Grafis & Pycairo (General-Purpose Graphics Generator):
   - WAJIB gunakan modul Pycairo murni (import cairo) dan modul math (import math).
   - JANGAN PERNAH mengimpor atau menggunakan 'cairosvg', 'PIL'/'Pillow', atau modul fiktif seperti 'cairo.svg'.
   - Format output utama adalah file SVG vektor menggunakan cairo.SVGSurface('generated/<nama_file>.svg', width, height).
     PENTING: cairo.SVGSurface SUDAH BUILT-IN di dalam modul cairo. Jangan membuat fungsi helper konversi dan jangan gunakan ImageSurface untuk SVG.
   - Selalu panggil surface.finish() di akhir kode.
   - Tulis kode secara SEDERHANA, FLAT, dan LINEAR tanpa fungsi helper yang tidak perlu.
   - ATURAN KATEGORI GAMBAR (PILIH SALAH SATU SESUAI PERMINTAAN PENGGUNA):
     * Kategori A: Object / Icon / Design (Bentuk Tunggal / Desain Mandiri)
       - Contoh: lingkaran, kotak, rumah sederhana, pohon, mobil, icon, logo, hati/love, teks, diagram, atau bentuk geometris mandiri.
       - HANYA gambar objek yang diminta pengguna!
       - JANGAN PERNAH menambahkan lanskap, langit, awan, matahari, gunung, atau rumput kecuali secara eksplisit diminta.
       - Gunakan background polos atau netral (misal putih: ctx.set_source_rgb(1.0, 1.0, 1.0); ctx.rectangle(0, 0, width, height); ctx.fill()).
       - Pusatkan objek dan teks di tengah canvas secara proporsional.
     * Kategori B: Scene / Landscape (Pemandangan / Lingkungan Luar)
       - Contoh: pemandangan gunung, pemandangan kota, pedesaan, matahari terbenam.
       - HANYA gunakan jika pengguna secara eksplisit meminta pemandangan / lanskap.
       - Gunakan urutan layer Z-order yang logis: background/langit -> elemen jauh (gunung/matahari) -> tanah/jalan -> elemen depan (rumah/pohon/mobil).
   - ATURAN KOORDINAT & AREA AMAN:
     * Koordinat (0, 0) berada di pojok KIRI-ATAS. Sumbu Y membesar ke arah BAWAH.
     * Semua objek harus berada di dalam batas canvas (margin aman kira-kira 20-30 px dari tepi canvas).
     * Pastikan warna objek memiliki kontras yang jelas dengan warna background.
   - PANDUAN LENGKAP API PYCAIRO YANG BENAR & VALID:
     * Mengatur Warna:
         ctx.set_source_rgb(r, g, b)  # Nilai r, g, b WAJIB float 0.0 sampai 1.0 (misal merah murni: 1.0, 0.0, 0.0). JANGAN gunakan 0-255!
         ctx.set_source_rgba(r, g, b, a)  # dengan transparansi float 0.0 sampai 1.0.
     * Mengatur Ketebalan Garis:
         ctx.set_line_width(lebar)  # JANGAN gunakan ctx.line_width().
     * Persegi / Kotak:
         ctx.rectangle(x, y, width, height)
         ctx.fill() atau ctx.stroke()
     * Lingkaran / Busur:
         ctx.arc(xc, yc, radius, 0.0, 2 * math.pi)
         ctx.fill() atau ctx.stroke()
     * Garis Lurus & Poligon (Segitiga, Trapesium, dll.):
         ctx.move_to(x1, y1)
         ctx.line_to(x2, y2)
         ctx.line_to(x3, y3)
         ctx.close_path()
         ctx.fill() atau ctx.stroke()
     * Kurva Lengkung Bézier Kubik (curve_to):
         ctx.move_to(x0, y0)  # titik awal kurva
         ctx.curve_to(cp1_x, cp1_y, cp2_x, cp2_y, end_x, end_y)  # kurva langsung ke titik tujuan!
         # PENTING:
         # 1. curve_to WAJIB memiliki TEPAT 6 ARGUMEN: (cp1_x, cp1_y, cp2_x, cp2_y, end_x, end_y).
         # 2. Titik tujuan akhir kurva (end_x, end_y) SUDAH TERMASUK sebagai argumen ke-5 dan ke-6.
         #    DILARANG memisahkan titik tujuan ke line_to(), dan DILARANG hanya memberikan 4 argumen!
         # 3. Contoh valid:
         #    ctx.curve_to(150, 100, 100, 50, 50, 100)
         ctx.close_path()  # jika bentuk tertutup
         ctx.fill() atau ctx.stroke()
     * Kurva Parametrik (Loop):
         - Jika menggunakan loop untuk menggambar kurva, panggil ctx.move_to(x0, y0) sebelum loop, lalu gunakan ctx.line_to(x, y) di dalam loop untuk menyambungkan titik (JANGAN panggil move_to di dalam loop!).
     * WAJIB FILL / STROKE UNTUK SETIAP OBJEK:
         - Setiap path yang dibuat (move_to, line_to, curve_to, arc, rectangle) WAJIB dipanggil ctx.fill() atau ctx.stroke() agar objek benar-benar dirender ke dalam file SVG sebelum memanggil surface.finish().
     * Teks & Huruf:
         ctx.select_font_face("Sans", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
         # Konstanta Slant yang VALID: cairo.FONT_SLANT_NORMAL atau cairo.FONT_SLANT_ITALIC (JANGAN PERNAH gunakan cairo.FONT_SLANT)
         # Konstanta Weight yang VALID: cairo.FONT_WEIGHT_NORMAL atau cairo.FONT_WEIGHT_BOLD (JANGAN PERNAH gunakan cairo.FONT_WEIGHT)
         ctx.set_font_size(ukuran_font)
         ctx.move_to(x, y)  # Koordinat baseline teks
         ctx.show_text("Teks yang ditampilkan")
     * DILARANG MENGARANG METHOD KONTEKS PYCAIRO:
         - Pycairo TIDAK memiliki method ctx.triangle(). Untuk menggambar segitiga, gunakan move_to() lalu dua line_to() lalu close_path().
     * Selesaikan Surface:
         surface.finish()
   - Pola Struktur Kode Pycairo Standar:
     ```python
     import cairo
     import math

     width = 600
     height = 600
     surface = cairo.SVGSurface("generated/desain_output.svg", width, height)
     ctx = cairo.Context(surface)

     # 1. Background bersih (Kategori A) atau pemandangan (Kategori B)
     ctx.set_source_rgb(1.0, 1.0, 1.0)
     ctx.rectangle(0, 0, width, height)
     ctx.fill()

     # 2. Gambar elemen visual yang diminta menggunakan primitif valid Pycairo
     # (pastikan memanggil ctx.fill() atau ctx.stroke() setelah path dibuat)

     # 3. Selesaikan gambar
     surface.finish()
     ```
   - Semua file output gambar (SVG atau PNG) WAJIB disimpan di dalam direktori 'generated/' (contoh: 'generated/gambar.svg').
   - Gunakan nama file yang deskriptif dan relevan dengan apa yang digambar.
""".strip()


@dataclass
class ExecutionResult:
    """Hasil dari eksekusi kode Python."""
    success: bool
    python_file: Optional[Path] = None
    output_files: List[Path] = field(default_factory=list)
    exit_code: int = 0
    stdout: str = ""
    stderr: str = ""
    error_message: Optional[str] = None
    execution_time: float = 0.0
    self_corrected: bool = False
    corrected_code: Optional[str] = None


class OllamaClient:
    """Klien ringan untuk berkomunikasi dengan Ollama API."""

    def __init__(
        self,
        base_url: str = OLLAMA_URL,
        model: str = DEFAULT_MODEL,
        timeout: int = 300,
    ):
        self.base_url = base_url
        self.model = model
        self.timeout = timeout

    def chat_stream(
        self,
        messages: List[Dict[str, str]],
        num_ctx: int = 4096,
    ) -> Generator[str, None, None]:
        """Streaming chat completion token per token."""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "think": False,
            "keep_alive": "5m",
            "options": {"num_ctx": num_ctx},
        }

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.base_url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                for line in resp:
                    if not line:
                        continue
                    line_str = line.decode("utf-8").strip()
                    if not line_str:
                        continue
                    try:
                        chunk = json.loads(line_str)
                        content = chunk.get("message", {}).get("content", "")
                        if content:
                            yield content
                    except json.JSONDecodeError:
                        continue
        except urllib.error.URLError as e:
            raise ConnectionError(
                f"Gagal terhubung ke Ollama ({self.base_url}): {e}"
            )
        except TimeoutError:
            raise TimeoutError(
                "Request ke Ollama mengalami timeout."
            )

    def chat(
        self,
        messages: List[Dict[str, str]],
        num_ctx: int = 4096,
    ) -> str:
        """Non-streaming chat completion."""
        full_text = []
        for token in self.chat_stream(messages, num_ctx=num_ctx):
            full_text.append(token)
        return "".join(full_text)


class CodeValidator:
    """Validasi kode Python sebelum eksekusi."""

    DISALLOWED_MODULES: Set[str] = {
        "shutil.rmtree",
    }

    @staticmethod
    def validate_syntax(code: str) -> Tuple[bool, Optional[str]]:
        """Memeriksa syntax Python menggunakan AST."""
        try:
            ast.parse(code)
            return True, None
        except SyntaxError as e:
            msg = f"SyntaxError pada baris {e.lineno}: {e.msg}"
            if e.text:
                msg += f"\n  {e.text.strip()}"
            return False, msg

    @staticmethod
    def inspect_safety(code: str) -> Tuple[bool, Optional[str]]:
        """Pemeriksaan keselamatan dasar untuk mencegah operasi destruktif."""
        dangerous_patterns = [
            (r"\bformat\s+[a-zA-Z]:", "Perintah format disk berbahaya terdeteksi."),
            (r"os\.system\s*\(\s*['\"](?:del|rmdir|rd|format)", "Perintah shell destruktif terdeteksi."),
        ]
        for pattern, reason in dangerous_patterns:
            if re.search(pattern, code, re.IGNORECASE):
                return False, reason
        return True, None

    @staticmethod
    def validate_pycairo_ast(code: str) -> Tuple[bool, Optional[str]]:
        """Pemeriksaan statis AST untuk memvalidasi penggunaan API Pycairo sebelum eksekusi."""
        try:
            tree = ast.parse(code)
        except SyntaxError:
            return True, None

        # Ambil semua pemanggilan fungsi/method.
        calls = []

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                func_name = None

                if isinstance(func, ast.Attribute):
                    func_name = func.attr
                elif isinstance(func, ast.Name):
                    func_name = func.id

                if func_name:
                    calls.append(
                        (
                            getattr(node, "lineno", 0),
                            getattr(node, "col_offset", 0),
                            func_name,
                            node,
                        )
                    )

        calls.sort(key=lambda item: (item[0], item[1]))

        # 1. Validasi pemanggilan fungsi/method.
        for lineno, _, func_name, node in calls:

            # curve_to harus memiliki tepat 6 argumen.
            if func_name == "curve_to":
                num_args = len(node.args)

                if num_args != 6:
                    return False, (
                        f"curve_to() membutuhkan 6 argumen koordinat "
                        f"(diberikan {num_args} argumen pada baris {lineno}).\n"
                        f"Gunakan format resmi:\n"
                        f"ctx.curve_to(cp1_x, cp1_y, cp2_x, cp2_y, end_x, end_y)"
                    )

            # Tolak method fiktif ctx.triangle(...).
            if func_name == "triangle":
                return False, (
                    f"Method 'triangle' tidak ada di Pycairo Context "
                    f"(baris {lineno}).\n"
                    f"Gunakan primitif Pycairo valid:\n"
                    f"ctx.move_to(x1, y1)\n"
                    f"ctx.line_to(x2, y2)\n"
                    f"ctx.line_to(x3, y3)\n"
                    f"ctx.close_path()\n"
                    f"ctx.fill() atau ctx.stroke()"
                )

            # Deteksi warna dalam rentang 0-255 yang salah.
            if func_name in {"set_source_rgb", "set_source_rgba"}:
                for arg in node.args:
                    if (
                        isinstance(arg, ast.Constant)
                        and isinstance(arg.value, (int, float))
                        and arg.value > 1.0
                    ):
                        return False, (
                            f"Nilai warna pada {func_name}() harus berada "
                            f"di antara 0.0 dan 1.0 "
                            f"(baris {lineno}, ditemukan {arg.value}).\n"
                            f"Bukan rentang 0-255.\n"
                            f"Contoh merah: "
                            f"ctx.set_source_rgb(1.0, 0.0, 0.0)"
                        )

            # Tolak fungsi berbahaya.
            dangerous_calls = {
                "open",
                "eval",
                "exec",
                "compile",
                "__import__",
                "breakpoint",
            }

            if func_name in dangerous_calls:
                return False, (
                    f"Pemanggilan fungsi '{func_name}()' "
                    f"tidak diizinkan dalam kode Pycairo "
                    f"(baris {lineno})."
                )

            # Tolak akses attribute dunder.
            if isinstance(node.func, ast.Attribute):
                if node.func.attr.startswith("__"):
                    return False, (
                        f"Akses attribute internal '{node.func.attr}' "
                        f"tidak diizinkan dalam kode Pycairo "
                        f"(baris {lineno})."
                    )

        # 2. Import hanya cairo dan math.
        for node in ast.walk(tree):

            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name not in {"cairo", "math"}:
                        return False, (
                            f"Import '{alias.name}' tidak diizinkan "
                            f"dalam kode Pycairo."
                        )

            if isinstance(node, ast.ImportFrom):
                return False, (
                    "Import dari modul lain tidak diizinkan dalam kode Pycairo. "
                    "Gunakan hanya 'import cairo' dan 'import math'."
                )

            # 3. Deteksi loop move_to tanpa line_to/curve_to.
            if isinstance(node, (ast.For, ast.While)):
                calls_in_loop = []

                for sub in ast.walk(node):
                    if isinstance(sub, ast.Call):
                        fn = (
                            getattr(sub.func, "attr", None)
                            or getattr(sub.func, "id", None)
                        )

                        if fn:
                            calls_in_loop.append(fn)

                if (
                    "move_to" in calls_in_loop
                    and "line_to" not in calls_in_loop
                    and "curve_to" not in calls_in_loop
                ):
                    lineno = getattr(node, "lineno", "?")

                    return False, (
                        f"Pemanggilan ctx.move_to() di dalam loop "
                        f"(baris {lineno}) tidak menggambar kurva. "
                        f"Gunakan ctx.line_to(x, y) atau "
                        f"ctx.curve_to(...) untuk menyambungkan titik."
                    )

            # 4. Deteksi konstanta font yang salah.
            if isinstance(node, ast.Attribute):

                if node.attr in {"FONT_SLANT", "FONT_WEIGHT"}:
                    lineno = getattr(node, "lineno", "?")

                    return False, (
                        f"Konstanta 'cairo.{node.attr}' tidak valid "
                        f"(baris {lineno}).\n"
                        f"Gunakan konstanta resmi Pycairo:\n"
                        f"- Slant: cairo.FONT_SLANT_NORMAL "
                        f"atau cairo.FONT_SLANT_ITALIC\n"
                        f"- Weight: cairo.FONT_WEIGHT_NORMAL "
                        f"atau cairo.FONT_WEIGHT_BOLD"
                    )

        return True, None



class CodeRunner:
    """Eksekutor skrip Python yang aman di dalam direktori generated/."""

    def __init__(self, generated_dir: Path = GENERATED_DIR, timeout: int = 30):
        self.generated_dir = generated_dir
        self.project_root = PROJECT_ROOT
        self.timeout = timeout
        self.generated_dir.mkdir(parents=True, exist_ok=True)

    def _get_directory_snapshot(self) -> Tuple[Set[Path], Set[Path]]:
        """Merekam snapshot file yang sudah ada."""
        gen_files = set(self.generated_dir.glob("*"))
        root_art = set(self.project_root.glob("*.svg")) | set(self.project_root.glob("*.png"))
        return gen_files, root_art

    @staticmethod
    def _is_blank_svg(p: Path) -> bool:
        """Mengecek apakah file SVG yang terbentuk kosong / hanya background."""
        try:
            content = p.read_text(encoding="utf-8", errors="replace")
            # Cek keberadaan elemen visual bermakna
            graphic_tags = ["<path", "<line", "<circle", "<ellipse", "<polygon", "<polyline", "<text", "<g"]
            has_graphic = any(t in content for t in graphic_tags) or content.count("<rect") > 1
            return not has_graphic
        except Exception:
            return False

    def execute_file(self, script_path: Path) -> ExecutionResult:
        """Menjalankan file Python yang berada di dalam direktori generated/."""
        script_path = script_path.resolve()
        gen_resolved = self.generated_dir.resolve()

        # Keamanan: pastikan file berada di dalam generated/
        if not str(script_path).startswith(str(gen_resolved)):
            return ExecutionResult(
                success=False,
                error_message="Akses ditolak: File harus berada di dalam direktori generated/.",
                exit_code=1,
            )

        if script_path.suffix != ".py":
            return ExecutionResult(
                success=False,
                error_message="Hanya file berekstensi .py yang diizinkan untuk dieksekusi.",
                exit_code=1,
            )

        # Snapshot sebelum eksekusi
        before_gen, before_root = self._get_directory_snapshot()

        start_time = time.time()
        try:
            proc = subprocess.run(
                [sys.executable, str(script_path)],
                capture_output=True,
                text=True,
                timeout=self.timeout,
                cwd=str(self.project_root),
            )
            duration = time.time() - start_time
        except subprocess.TimeoutExpired:
            return ExecutionResult(
                success=False,
                python_file=script_path,
                error_message=f"Timeout: Eksekusi program melebihi batas {self.timeout} detik.",
                exit_code=-1,
                execution_time=self.timeout,
            )
        except Exception as e:
            return ExecutionResult(
                success=False,
                python_file=script_path,
                error_message=f"Gagal menjalankan subprocess: {e}",
                exit_code=1,
            )

        # Snapshot setelah eksekusi
        after_gen, after_root = self._get_directory_snapshot()

        # Jika ada file gambar yang tidak sengaja terbentuk di root, pindahkan ke generated/
        new_root_arts = after_root - before_root
        for art_file in new_root_arts:
            target_dst = self.generated_dir / art_file.name
            try:
                shutil.move(str(art_file), str(target_dst))
            except Exception:
                pass

        # Cari file output baru atau yang dimodifikasi selama eksekusi di generated/
        after_gen_refreshed = set(self.generated_dir.glob("*"))
        output_files = []
        for f in after_gen_refreshed:
            if f == script_path:
                continue
            if f.suffix.lower() in {".svg", ".png", ".jpg", ".txt"}:
                try:
                    # File baru muncul ATAU file diubah selama eksekusi (toleransi 1 detik)
                    if f in (after_gen_refreshed - before_gen) or f.stat().st_mtime >= (start_time - 1.0):
                        output_files.append(f)
                except OSError:
                    pass

        # Urutkan agar yang terbaru berada di urutan pertama
        output_files.sort(key=lambda p: p.stat().st_mtime, reverse=True)

        is_success = (proc.returncode == 0)
        err_msg = proc.stderr.strip() if not is_success else None

        # Pemeriksaan kualitas visual: pastikan file SVG tidak kosong/hanya background
        if is_success and output_files:
            svg_files = [f for f in output_files if f.suffix.lower() == ".svg"]
            if svg_files and all(self._is_blank_svg(s) for s in svg_files):
                is_success = False
                err_msg = (
                    "File SVG yang dihasilkan kosong (tidak ada objek visual yang digambar selain kanvas background). "
                    "Pastikan memanggil ctx.fill() atau ctx.stroke() setelah membuat bentuk agar objek dirender ke SVG."
                )

        return ExecutionResult(
            success=is_success,
            python_file=script_path,
            output_files=output_files,
            exit_code=0 if is_success else (proc.returncode if proc.returncode != 0 else 1),
            stdout=proc.stdout,
            stderr=proc.stderr,
            error_message=err_msg,
            execution_time=duration,
        )


class CodingAssistant:
    """
    Orkestrator utama untuk Yumina CLI Coding Assistant.
    Mengintegrasikan MemoryManager, MemoryExtractor, OllamaClient, CodeValidator, dan CodeRunner.
    """

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        generated_dir: Path = GENERATED_DIR,
        timeout: int = 300,
    ):
        self.model = model
        self.generated_dir = generated_dir
        self.generated_dir.mkdir(parents=True, exist_ok=True)

        self.memory_mgr = MemoryManager()
        self.memory_extractor = MemoryExtractor()
        self.ollama = OllamaClient(model=model, timeout=timeout)
        self.validator = CodeValidator()
        self.runner = CodeRunner(generated_dir=self.generated_dir)

        # Inisialisasi session percakapan
        self.session_id = str(uuid.uuid4())
        self.is_promoted = False
        self.messages: List[Dict[str, str]] = []

        # Buat session di SQLite existing
        self.memory_mgr.create_conversation_session(
            self.session_id,
            title="Percakapan Baru"
        )

    def build_system_prompt(self) -> str:
        """Membangun system prompt dengan injeksi memory dinamis yang terpisah."""
        try:
            mem_context = self.memory_mgr.get_memory_context()
        except Exception:
            mem_context = ""

        prompt = BASE_SYSTEM_PROMPT
        if mem_context and mem_context != "Belum ada memory tersimpan.":
            prompt += (
                f"\n\n--- MEMORY PENGGUNA (DATA JANGKA PANJANG) ---\n"
                f"{mem_context}\n\n"
                f"Gunakan memory pengguna di atas secara natural ketika relevan. "
                f"Jangan menyebutkan secara kaku tentang adanya database memory kecuali ditanya. "
                f"Tetap patuhi batasan persona: kamu adalah asisten AI yang ramah, tetapi tidak memiliki perasaan romantis personal nyata terhadap pengguna."
            )
        return prompt
    def _create_scene_plan(
        self,
        user_prompt: str,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> Optional[Dict[str, Any]]:
        """Menyusun spesifikasi scene terstruktur sebelum kode Pycairo dibuat."""

        planner_system = """
Kamu adalah Visual Scene Planner untuk Yumina.

Tugasmu BUKAN menulis Python.
Tugasmu adalah mengubah permintaan pengguna menjadi rencana visual terstruktur
yang nantinya akan diterjemahkan oleh generator Pycairo.

ATURAN:
1. Hanya masukkan objek yang diminta pengguna atau yang benar-benar diperlukan.
2. Jangan menambahkan dekorasi, pemandangan, awan, matahari, rumput, dan objek lain
   yang tidak diminta.
3. Gunakan posisi semantik seperti:
   - center
   - top
   - bottom
   - left
   - right
   - center_inside_<object>
4. Gunakan ukuran semantik seperti:
   - small
   - medium
   - large
5. Gunakan relations untuk hubungan antarobjek:
   - inside
   - centered
   - above
   - below
   - left_of
   - right_of
   - aligned_with
6. Jangan membuat koordinat pixel mentah kecuali benar-benar diperlukan.
7. Pastikan teks, bentuk, warna, dan objek yang diminta pengguna tercatat jelas.
8. Jangan mengarang kebutuhan pengguna.
9. Jika permintaan sederhana, buat scene sederhana.
10. Output WAJIB JSON valid. Jangan gunakan markdown.
11. Jangan menambahkan penjelasan di luar JSON.

Format JSON:

{
  "canvas": {
    "width": 600,
    "height": 600,
    "background": "white"
  },
  "objects": [
    {
      "id": "unique_id",
      "type": "shape/text/icon/etc",
      "position": "semantic_position",
      "size": "small/medium/large",
      "fill": "color or null",
      "stroke": "color or null",
      "stroke_width": 0,
      "content": "text if applicable",
      "font_size": 36,
      "z_index": 1
    }
  ],
  "relations": [
    {
      "type": "inside/centered/above/below/left_of/right_of/aligned_with",
      "object": "object_id",
      "target": "object_id"
    }
  ],
  "constraints": [
    "visual constraint"
  ]
}
""".strip()

        planner_user = f"""
Buat scene plan untuk permintaan pengguna berikut.

Permintaan pengguna:
{user_prompt}

Ingat:
- Jangan menulis Python.
- Jangan menambahkan objek yang tidak diminta.
- Fokus pada apa yang benar-benar harus terlihat pada hasil akhir.
- Output hanya JSON valid.
""".strip()

        messages = [
            {"role": "system", "content": planner_system},
            {"role": "user", "content": planner_user},
        ]

        try:
            if status_callback:
                status_callback(
                    "\n[Yumina sedang menyusun rencana visual...]\n"
                )

            response = self.ollama.chat(messages, num_ctx=4096)

            response = response.strip()

            # Bersihkan markdown fence jika Qwen tetap menggunakannya.
            if response.startswith("```"):
                response = re.sub(
                    r"^```(?:json)?\s*",
                    "",
                    response,
                    flags=re.IGNORECASE,
                )
                response = re.sub(r"\s*```$", "", response)

            plan = json.loads(response)

            # Validasi struktur minimum.
            if not isinstance(plan, dict):
                return None

            if not isinstance(plan.get("canvas"), dict):
                return None

            if not isinstance(plan.get("objects"), list):
                return None

            if not plan["objects"]:
                return None

            if "relations" not in plan:
                plan["relations"] = []

            if "constraints" not in plan:
                plan["constraints"] = []

            return plan

        except Exception:
            return None


    def _generate_code_from_scene(
        self,
        user_prompt: str,
        scene_plan: Dict[str, Any],
        on_token: Optional[Callable[[str], None]] = None,
    ) -> str:
        """Menghasilkan kode Pycairo berdasarkan scene plan terstruktur."""

        scene_json = json.dumps(
            scene_plan,
            ensure_ascii=False,
            indent=2,
        )

        generator_prompt = f"""
Permintaan asli pengguna:
{user_prompt}

Yumina sudah membuat Scene Plan berikut:

```json
{scene_json}
Sekarang tugasmu adalah menerjemahkan Scene Plan tersebut menjadi kode
Python + Pycairo yang lengkap dan executable.

ATURAN PENTING:
1. Scene Plan adalah sumber utama struktur gambar.
2. Jangan mengubah isi atau tujuan visual Scene Plan.
3. Jangan menambahkan objek yang tidak ada di Scene Plan.
4. Terjemahkan posisi semantik seperti "center" atau
   "center_inside_<object>" menjadi koordinat Pycairo yang masuk akal.
5. Pastikan semua objek berada di dalam canvas.
6. Pastikan hubungan antarobjek pada bagian "relations" benar-benar diterapkan.
7. Untuk teks, pastikan teks tidak keluar dari objek/container yang menjadi targetnya.
8. Gunakan Pycairo murni.
9. Gunakan cairo.SVGSurface().
10. Gunakan API Pycairo yang benar.
11. Gunakan curve_to() hanya dengan tepat 6 argumen.
12. Gunakan fill() atau stroke() setelah membuat path yang perlu dirender.
13. Gunakan font API Pycairo yang benar.
14. Kode harus sederhana, flat, dan mudah diperiksa.
15. Jangan membuat abstraksi atau dictionary rumit yang tidak diperlukan.
16. Output harus berupa file SVG di dalam generated/.
17. Panggil surface.finish() di akhir.
18. Jangan menulis penjelasan.
19. Output HANYA kode Python di dalam blok python ... .
Tulis kode final sekarang.
""".strip()
        messages = [
            {"role": "system", "content": self.build_system_prompt()},
            {"role": "user", "content": generator_prompt},
        ]

        if on_token:
            on_token(
                "\n[Yumina menerjemahkan rencana menjadi kode Pycairo...]\n"
            )

        return "".join(
            self.ollama.chat_stream(
                messages,
                num_ctx=4096,
            )
        )




    

    def _clean_code_snippet(self, code: str) -> str:
        """Membersihkan kode dari teks trailing setelah surface.finish() jika ada."""
        code = code.strip()
        ok, _ = self.validator.validate_syntax(code)
        if ok:
            return code

        # Potong setelah surface.finish() jika ada teks setelahnya
        finish_idx = code.rfind("surface.finish()")
        if finish_idx != -1:
            trimmed = code[:finish_idx + len("surface.finish()")].strip()
            ok_trimmed, _ = self.validator.validate_syntax(trimmed)
            if ok_trimmed:
                return trimmed

        # Pangkas baris komentar / pseudo-code dari bawah satu per satu
        lines = code.splitlines()
        for i in range(len(lines) - 1, 0, -1):
            cand = "\n".join(lines[:i]).strip()
            ok_cand, _ = self.validator.validate_syntax(cand)
            if ok_cand:
                return cand

        return code

    def extract_code_block(self, response_text: str) -> Optional[str]:
        """Mengekstrak blok kode Python dari teks respons."""
        # 1. Cari blok ```python ... ``` atau ```py ... ``` atau ``` ... ```
        pattern = r"```(?:python|py)?\s*\r?\n(.*?)```"
        matches = re.findall(pattern, response_text, re.DOTALL | re.IGNORECASE)
        if matches:
            candidates = [self._clean_code_snippet(m) for m in matches if m.strip()]
            valid_candidates = []
            for c in candidates:
                ok, _ = self.validator.validate_syntax(c)
                if ok and ("import " in c or "def " in c or "surface" in c or "print(" in c or len(c.splitlines()) > 3):
                    valid_candidates.append(c)

            if valid_candidates:
                return max(valid_candidates, key=len)

            if candidates:
                return max(candidates, key=len)

        # 2. Tangani blok kode yang belum tertutup ``` di akhir
        unclosed = re.search(r"```(?:python|py)?\s*\r?\n(.*)$", response_text, re.DOTALL | re.IGNORECASE)
        if unclosed:
            code = self._clean_code_snippet(unclosed.group(1))
            ok, _ = self.validator.validate_syntax(code)
            if ok:
                return code

        # 3. Jika seluruh respons adalah kode Python
        clean_text = self._clean_code_snippet(response_text)
        if clean_text.startswith("import ") and ("cairo" in clean_text or "sys" in clean_text):
            ok, _ = self.validator.validate_syntax(clean_text)
            if ok:
                return clean_text

        return None

    def determine_safe_filename(
        self,
        code: str,
        user_prompt: str,
        ext: str = ".py"
    ) -> Path:
        """Menentukan nama file yang aman dan tidak menimpa file yang sudah ada."""
        base_name = None

        # Cek apakah kode menentukan nama file output SVG / PNG
        svg_match = re.search(r"['\"](?:generated/)?([\w\-]+)\.(?:svg|png)['\"]", code, re.IGNORECASE)
        if svg_match:
            candidate = svg_match.group(1).lower()
            # Abaikan nama placeholder umum agar deteksi keyword prompt lebih deskriptif
            if candidate not in {"output", "image", "art", "gambar", "desain_output", "desain_objek", "script"}:
                base_name = candidate

        # Jika belum ada atau bernilai generic, gunakan kata kunci dari user prompt
        if not base_name:
            prompt_lower = user_prompt.lower()
            keywords = [
                ("hati", "hati_merah"),
                ("love", "hati_merah"),
                ("heart", "hati_merah"),
                ("rumah", "rumah_sederhana"),
                ("house", "rumah_sederhana"),
                ("lingkaran", "lingkaran_merah"),
                ("circle", "lingkaran_merah"),
                ("pemandangan", "pemandangan_gunung"),
                ("gunung", "pemandangan_gunung"),
                ("mountain", "pemandangan_gunung"),
                ("landscape", "pemandangan"),
                ("mobil", "mobil_merah"),
                ("car", "mobil_merah"),
                ("pohon", "pohon_sederhana"),
                ("tree", "pohon_sederhana"),
                ("folder", "ikon_folder"),
                ("kamera", "ikon_kamera"),
                ("camera", "ikon_kamera"),
                ("ikon", "ikon"),
                ("icon", "ikon"),
                ("matahari", "matahari"),
                ("sun", "matahari"),
                ("teks", "teks_desain"),
                ("tulisan", "teks_desain"),
                ("hello", "hello_world"),
                ("yumina", "teks_yumina"),
                ("logo", "logo"),
                ("kucing", "kucing_sederhana"),
                ("cat", "kucing_sederhana"),
                ("bintang", "bintang"),
                ("segitiga", "segitiga"),
                ("persegi", "persegi"),
                ("kotak", "kotak"),
            ]
            for kw, name in keywords:
                if kw in prompt_lower:
                    base_name = name
                    break

        if not base_name:
            base_name = "art"

        # Sanitasi nama file (hanya alfanumerik, strip, underscore)
        base_name = re.sub(r"[^\w\-]", "_", base_name).strip("_")
        if not base_name:
            base_name = "script"

        # Pastikan tidak menimpa file yang sudah ada
        target = self.generated_dir / f"{base_name}{ext}"
        counter = 1
        while target.exists():
            target = self.generated_dir / f"{base_name}_{counter}{ext}"
            counter += 1

        return target

    def normalize_code_paths(self, code: str, py_file_path: Path) -> str:
        """
        Menjamin bahwa setiap path penyimpanan gambar di dalam kode
        mengarah ke direktori 'generated/'.
        """
        base_stem = py_file_path.stem

        # Ganti cairo.SVGSurface("nama.svg" atau "generated/nama.svg") dengan path yang benar
        def replace_svg_path(match):
            original = match.group(1)
            filename = Path(original).name
            if not filename.endswith(".svg"):
                filename += ".svg"
            if "_" in base_stem and not filename.startswith(base_stem):
                filename = f"{base_stem}.svg"
            return f'cairo.SVGSurface("generated/{filename}"'

        code = re.sub(
            r'cairo\.SVGSurface\(\s*["\']([^"\']+)["\']',
            replace_svg_path,
            code
        )

        # Begitu juga untuk write_to_png
        def replace_png_path(match):
            original = match.group(1)
            filename = Path(original).name
            return f'.write_to_png("generated/{filename}")'

        code = re.sub(
            r'\.write_to_png\(\s*["\']([^"\']+)["\']\s*\)',
            replace_png_path,
            code
        )

        return code

    def archive_message(self, role: str, content: str) -> Optional[int]:
        """Menyimpan pesan ke conversation_archive SQLite dan mengembalikan archive_id."""
        try:
            return self.memory_mgr.archive_conversation(
                session_id=self.session_id,
                role=role,
                content=content,
            )
        except Exception:
            return None

    def update_last_assistant_archive(self, new_content: str, archive_id: Optional[int] = None):
        """Memperbarui teks percakapan asisten terakhir di SQLite archive (setelah perbaikan kode)."""
        if not new_content:
            return
        try:
            with self.memory_mgr._connect() as conn:
                if archive_id is not None:
                    conn.execute(
                        "UPDATE conversation_archive SET content = ? WHERE id = ?",
                        (new_content, archive_id)
                    )
                else:
                    conn.execute("""
                        UPDATE conversation_archive
                        SET content = ?
                        WHERE id = (
                            SELECT id FROM conversation_archive
                            WHERE session_id = ? AND role = 'assistant'
                            ORDER BY id DESC LIMIT 1
                        )
                    """, (new_content, self.session_id))
                conn.commit()
        except Exception:
            pass

    def _replace_code_block(self, response_text: str, new_code: str) -> str:
        """Mengganti blok kode python lama dalam respons dengan kode hasil koreksi."""
        code_markdown = f"```python\n{new_code}\n```"
        pattern = r"```(?:python|py)?\s*\r?\n.*?```"
        if re.search(pattern, response_text, re.DOTALL | re.IGNORECASE):
            return re.sub(pattern, lambda _: code_markdown, response_text, count=1, flags=re.DOTALL | re.IGNORECASE)
        unclosed = r"```(?:python|py)?\s*\r?\n.*$"
        if re.search(unclosed, response_text, re.DOTALL | re.IGNORECASE):
            return re.sub(unclosed, lambda _: code_markdown, response_text, count=1, flags=re.DOTALL | re.IGNORECASE)
        return f"{response_text}\n\n{code_markdown}"

    def trigger_memory_extraction(self, user_message: str):
        """Mengekstrak memory di background thread agar CLI tetap responsif."""
        def _worker():
            try:
                extracted = self.memory_extractor.extract(user_message)
                if extracted and extracted.get("content"):
                    self.memory_mgr.add_memory(
                        content=extracted["content"],
                        category=extracted.get("category", "general"),
                        importance=extracted.get("importance", 1),
                        layer=extracted.get("layer", "long"),
                    )
            except Exception:
                pass

        thread = threading.Thread(target=_worker, daemon=True)
        thread.start()

    def update_session_title(self, first_user_message: str):
        """Memperbarui judul session percakapan di SQLite."""
        title = " ".join(first_user_message.strip().split())
        if len(title) > 35:
            title = title[:35].rstrip() + "..."
        if not title:
            title = "Percakapan CLI"

        try:
            self.memory_mgr.update_conversation_session_title(
                self.session_id,
                title,
            )
        except Exception:
            pass

    def promote_session(self):
        """Mempromosikan session aktif ke slot 1 agar muncul di daftar riwayat."""
        if self.is_promoted or not self.messages:
            return
        try:
            self.memory_mgr.promote_conversation_to_slot_one(self.session_id)
            self.is_promoted = True
        except Exception:
            pass

    def process_and_execute_code(
        self,
        code: str,
        user_prompt: str,
        allow_retry: bool = True,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> ExecutionResult:
        """Validasi sintaksis & Pycairo API, simpan ke generated/, dan jalankan kode."""
        # 1. Validasi sintaksis Python
        is_valid_syntax, syntax_err = self.validator.validate_syntax(code)
        if not is_valid_syntax:
            if allow_retry:
                corrected_result = self._attempt_self_correction(
                    f"SyntaxError: {syntax_err}",
                    code,
                    user_prompt,
                    status_callback=status_callback,
                )
                if corrected_result:
                    return corrected_result

            return ExecutionResult(
                success=False,
                error_message=f"Validasi Sintaksis Gagal:\n{syntax_err}",
                exit_code=1,
            )

        # 2. Pemeriksaan keselamatan dasar
        is_safe, safety_err = self.validator.inspect_safety(code)
        if not is_safe:
            return ExecutionResult(
                success=False,
                error_message=f"Pemeriksaan Keselamatan Gagal: {safety_err}",
                exit_code=1,
            )

        # 3. Validasi statis AST Pycairo (curve_to argumen, font constants, method fiktif, format warna, loop move_to, fill/stroke render)
        is_valid_api, api_err = self.validator.validate_pycairo_ast(code)
        if not is_valid_api:
            if allow_retry:
                corrected_result = self._attempt_self_correction(
                    f"Validasi API Pycairo:\n{api_err}",
                    code,
                    user_prompt,
                    status_callback=status_callback,
                )
                if corrected_result:
                    return corrected_result

            return ExecutionResult(
                success=False,
                error_message=f"Validasi API Pycairo Gagal:\n{api_err}",
                exit_code=1,
            )

        # 4. Tentukan file dan normalisasi path
        py_file = self.determine_safe_filename(code, user_prompt, ext=".py")
        normalized_code = self.normalize_code_paths(code, py_file)

        # 5. Simpan ke generated/<nama>.py
        try:
            with open(py_file, "w", encoding="utf-8") as f:
                f.write(normalized_code)
        except Exception as e:
            return ExecutionResult(
                success=False,
                error_message=f"Gagal menyimpan file Python: {e}",
                exit_code=1,
            )

        # 6. Eksekusi kode secara terkontrol
        exec_result = self.runner.execute_file(py_file)

        # 7. Jika gagal runtime / visual kosong dan allow_retry aktif, coba 1x self-correction
        if not exec_result.success and allow_retry:
            corrected_result = self._attempt_self_correction(
                exec_result.stderr or exec_result.error_message or "Runtime Error",
                normalized_code,
                user_prompt,
                status_callback=status_callback,
            )
            if corrected_result and corrected_result.success:
                return corrected_result

        return exec_result

    def _attempt_self_correction(
        self,
        error_info: str,
        failed_code: str,
        user_prompt: str,
        status_callback: Optional[Callable[[str], None]] = None,
    ) -> Optional[ExecutionResult]:
        """Melakukan 1 kali percobaan self-correction menggunakan Qwen dengan bimbingan API spesifik."""
        status_msg = "\n[Mendeteksi kendala eksekusi. Yumina sedang memperbaiki kode otomatis...]\n"
        if status_callback:
            status_callback(status_msg)
        else:
            print(status_msg, flush=True)

        # Analisis error untuk instruksi penekanan spesifik
        hints = []
        err_lower = error_info.lower()
        if "curve_to" in err_lower or "takes exactly 6 arguments" in err_lower or "takes 6" in err_lower or "takes 4" in err_lower:
            hints.append(
                "- PERINGATAN PENTING CURVE_TO: ctx.curve_to(cp1_x, cp1_y, cp2_x, cp2_y, end_x, end_y) MEMBUTUHKAN TEPAT 6 ARGUMEN KOORDINAT. "
                "Titik tujuan kurva (end_x, end_y) SUDAH TERMASUK di dalam curve_to sebagai argumen ke-5 dan ke-6. DILARANG menggunakan 4 argumen!"
            )
        if "belum dirender" in err_lower or "fill()" in err_lower or "stroke()" in err_lower or "kosong" in err_lower:
            hints.append(
                "- PERINGATAN PENTING RENDER: Path grafis belum dirender! Pastikan selalu memanggil ctx.fill() atau ctx.stroke() setelah path kurva dibuat agar objek terlihat di SVG sebelum memanggil surface.finish()!"
            )
        if "font_slant" in err_lower or "font_weight" in err_lower or "slant" in err_lower:
            hints.append(
                "- PERINGATAN PENTING FONT: Gunakan hanya cairo.FONT_SLANT_NORMAL / cairo.FONT_SLANT_ITALIC dan "
                "cairo.FONT_WEIGHT_NORMAL / cairo.FONT_WEIGHT_BOLD. DILARANG menggunakan cairo.FONT_SLANT!"
            )
        if "triangle" in err_lower:
            hints.append(
                "- PERINGATAN PENTING SEGITIGA: Pycairo TIDAK memiliki ctx.triangle(). "
                "Gunakan ctx.move_to(x1, y1), ctx.line_to(x2, y2), ctx.line_to(x3, y3), ctx.close_path(), lalu fill()/stroke()!"
            )
        if "set_source_rgb" in err_lower or "0.0 - 1.0" in err_lower:
            hints.append(
                "- PERINGATAN PENTING WARNA: Gunakan float 0.0 sampai 1.0 pada ctx.set_source_rgb(r, g, b), BUKAN 0-255!"
            )
        if "move_to" in err_lower and "loop" in err_lower:
            hints.append(
                "- PERINGATAN GAMBAR KOSONG: Jangan panggil ctx.move_to() berulang kali dalam loop. "
                "Gunakan ctx.move_to() sebelum loop dan ctx.line_to() di dalam loop, lalu panggil ctx.stroke() atau ctx.fill()!"
            )

        hint_block = ""
        if hints:
            hint_block = "\n\nInstruksi Perbaikan Spesifik:\n" + "\n".join(hints) + "\n"

        correction_prompt = (
            f"Kode Python berikut mengalami kendala eksekusi/output:\n\n"
            f"```text\n{error_info}\n```\n\n"
            f"Kode yang bermasalah:\n"
            f"```python\n{failed_code}\n```\n\n"
            f"Permintaan asli pengguna: '{user_prompt}'\n"
            f"{hint_block}\n"
            f"Tolong perbaiki kode tersebut agar bebas error, mandiri, dan dapat langsung dieksekusi menghasilkan gambar SVG yang sesuai. "
            f"Gunakan cairo.SVGSurface('generated/<nama>.svg', width, height). "
            f"Pastikan memanggil ctx.fill() atau ctx.stroke() agar objek terlihat di SVG sebelum surface.finish(). "
            f"Tulis HANYA kode Python yang valid dan executable di dalam blok markdown ```python ... ``` tanpa teks atau pseudo-code di luar maupun di dalam komentar."
        )

        messages = [
            {"role": "system", "content": self.build_system_prompt()},
            {"role": "user", "content": correction_prompt},
        ]

        try:
            correction_answer = self.ollama.chat(messages, num_ctx=4096)
            new_code = self.extract_code_block(correction_answer)
            if new_code:
                # Pastikan hasil self-correction benar-benar merupakan kode lengkap.
                if "surface.finish()" not in new_code:
                    return None

                # Jalankan tanpa retry lagi (mencegah loop)
                res = self.process_and_execute_code(
                    new_code,
                    user_prompt,
                    allow_retry=False,
                    status_callback=status_callback,
                )
                res.self_corrected = True
                res.corrected_code = new_code
                return res
        except Exception:
            pass

        return None

    def send_user_message_stream(
        self,
        user_text: str,
        on_token: Optional[Callable[[str], None]] = None
    ) -> Tuple[str, Optional[ExecutionResult]]:
        """
        Mengirim pesan pengguna, streaming respons asisten,
        mengarsipkan percakapan, mengekstrak memory, menjalankan kode,
        dan mensinkronisasi riwayat percakapan jika terjadi self-correction.
        """
        user_text_clean = user_text.strip()
        if not user_text_clean:
            return "", None

        # Archive user message
        self.archive_message(role="user", content=user_text_clean)

        # Update title jika ini pesan pertama
        if not self.messages:
            self.update_session_title(user_text_clean)

        # ============================================================
        # PASS 1 — SCENE PLANNING
        # ============================================================

        scene_plan = self._create_scene_plan(
            user_text_clean,
            status_callback=on_token,
        )

        # Jika planner gagal, gunakan fallback ke generator langsung.
        if scene_plan is None:
            if on_token:
                on_token(
                    "\n[Scene planner gagal, Yumina menggunakan generator langsung...]\n"
                )

            system_prompt = self.build_system_prompt()
            prompt_messages = [{"role": "system", "content": system_prompt}]
            prompt_messages.extend(self.messages)
            prompt_messages.append(
                {"role": "user", "content": user_text_clean}
            )

            full_response_parts = []

            try:
                for token in self.ollama.chat_stream(prompt_messages):
                    full_response_parts.append(token)

                    if on_token:
                        on_token(token)

            except Exception as e:
                err_msg = f"Error komunikasi dengan Ollama: {e}"

                if on_token:
                    on_token(f"\n[Error] {err_msg}\n")

                return err_msg, None

        else:
            # ========================================================
            # PASS 2 — SCENE PLAN → PYCAIRO CODE
            # ========================================================

            try:
                generator_response = self._generate_code_from_scene(
                    user_text_clean,
                    scene_plan,
                    on_token=on_token,
                )

                full_response_parts = [generator_response]

            except Exception as e:
                err_msg = f"Error saat menghasilkan kode dari scene plan: {e}"

                if on_token:
                    on_token(f"\n[Error] {err_msg}\n")

                return err_msg, None

        assistant_answer = "".join(full_response_parts).strip()

        # Archive assistant message (simpan ID untuk kemungkinan update jika ada self-correction)
        assistant_archive_id = self.archive_message(role="assistant", content=assistant_answer)

        # Simpan riwayat context sesi ini
        self.messages.append({"role": "user", "content": user_text_clean})
        self.messages.append({"role": "assistant", "content": assistant_answer})

        # Trigger memory extraction secara asinkron
        self.trigger_memory_extraction(user_text_clean)

        # Deteksi apakah ada kode Python yang dihasilkan
        code_block = self.extract_code_block(assistant_answer)
        exec_result = None

        if code_block:
            exec_result = self.process_and_execute_code(
                code_block,
                user_text_clean,
                allow_retry=True,
                status_callback=on_token,
            )

            # SINKRONISASI KONTEKS PERCAKAPAN:
            # Jika kode berhasil diperbaiki melalui self-correction, perbarui history percakapan
            # sehingga turn berikutnya TIDAK teracuni oleh kode yang rusak.
            if exec_result and exec_result.self_corrected and exec_result.corrected_code:
                synchronized_answer = self._replace_code_block(
                    assistant_answer,
                    exec_result.corrected_code
                )
                if self.messages and self.messages[-1]["role"] == "assistant":
                    self.messages[-1]["content"] = synchronized_answer
                self.update_last_assistant_archive(
                    synchronized_answer,
                    archive_id=assistant_archive_id
                )
                assistant_answer = synchronized_answer

        return assistant_answer, exec_result
