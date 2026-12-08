"""Utilitas lampiran gambar (Vision) & ekstraksi teks dokumen ringan untuk Yumina Shina."""

import base64
import re
import shutil
import subprocess
import zlib
from pathlib import Path
from typing import Any, Dict, List, Sequence
from uuid import uuid4

from .config import DATA_DIR

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
TEXT_EXTS = {
    ".txt", ".md", ".py", ".json", ".yaml", ".yml", ".toml",
    ".csv", ".log", ".html", ".css", ".js", ".ts", ".sql",
    ".sh", ".ini", ".cfg", ".xml", ".rs", ".go", ".java",
    ".c", ".cpp", ".h",
}
PDF_EXTS = {".pdf"}

MAX_IMAGES_PER_TURN = 2
MAX_DOCS_PER_TURN = 2
MAX_IMAGE_EDGE = 1024
MAX_RAW_IMAGE_BYTES = 4 * 1024 * 1024
MAX_DOC_CHARS_PER_FILE = 2600
MAX_TOTAL_DOC_CHARS = 4200
UPLOADS_DIR = DATA_DIR / "uploads"


def classify_attachment(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in TEXT_EXTS or ext in PDF_EXTS:
        return "document"
    return "unsupported"


def save_clipboard_image(image: Any) -> str:
    return _save_qimage_png(image)


def _save_qimage_png(image: Any) -> str:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    out = UPLOADS_DIR / f"paste_{uuid4().hex[:10]}.png"
    if image.save(str(out), "PNG"):
        return str(out)
    return ""


def encode_image_b64(path: Path, max_dim: int = MAX_IMAGE_EDGE) -> str:
    """Baca & perkecil gambar (bila perlu) ke base64 agar hemat VRAM/RAM Ollama."""
    if not path.is_file():
        return ""
    try:
        from PySide6.QtCore import QBuffer, QIODevice, Qt
        from PySide6.QtGui import QImage

        img = QImage(str(path))
        if not img.isNull():
            if img.width() > max_dim or img.height() > max_dim:
                img = img.scaled(
                    max_dim,
                    max_dim,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            fmt = "PNG" if img.hasAlphaChannel() else "JPEG"
            quality = -1 if fmt == "PNG" else 85
            if img.save(buf, fmt, quality):
                raw = bytes(buf.data())
                buf.close()
                if raw:
                    return base64.b64encode(raw).decode("ascii")
            buf.close()
    except Exception:
        pass

    try:
        raw = path.read_bytes()
        if not raw or len(raw) > MAX_RAW_IMAGE_BYTES:
            return ""
        return base64.b64encode(raw).decode("ascii")
    except OSError:
        return ""


def _extract_pdf_fallback_zlib(raw: bytes) -> str:
    """Ekstraksi teks PDF ringan berbasis stdlib bila pypdf & pdftotext tidak ada."""
    chunks: List[str] = []
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", raw, re.S):
        stream_bytes = m.group(1)
        data = stream_bytes
        try:
            data = zlib.decompress(stream_bytes)
        except zlib.error:
            pass
        for tm in re.finditer(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)\s*Tj", data):
            txt = tm.group(1).decode("latin-1", errors="replace")
            chunks.append(txt)
        for arr in re.finditer(rb"\[(.*?)\]\s*TJ", data, re.S):
            parts = re.findall(rb"\(([^()\\]*(?:\\.[^()\\]*)*)\)", arr.group(1))
            if parts:
                chunks.append(
                    "".join(p.decode("latin-1", errors="replace") for p in parts)
                )
    return " ".join(" ".join(chunks).split())


def _read_pdf_text(path: Path) -> str:
    try:
        from pypdf import PdfReader  # type: ignore

        reader = PdfReader(str(path))
        pages = [page.extract_text() or "" for page in reader.pages[:12]]
        text = "\n".join(p.strip() for p in pages if p.strip()).strip()
        if text:
            return text
    except Exception:
        pass

    pdftotext = shutil.which("pdftotext")
    if pdftotext:
        try:
            proc = subprocess.run(
                [pdftotext, "-q", "-nopgbrk", "-l", "12", str(path), "-"],
                capture_output=True,
                text=True,
                timeout=8,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        except Exception:
            pass

    try:
        raw = path.read_bytes()[: 4 * 1024 * 1024]
        return _extract_pdf_fallback_zlib(raw)
    except OSError:
        return ""


def read_document_text(
    path: Path, max_chars: int = MAX_DOC_CHARS_PER_FILE
) -> str:
    """Ekstrak isi teks file kode/catatan/PDF ringan tanpa embedding berat."""
    if not path.is_file():
        return ""
    ext = path.suffix.lower()
    if ext in PDF_EXTS:
        text = _read_pdf_text(path)
    else:
        try:
            raw = path.read_bytes()[:512_000]
        except OSError:
            return ""
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            text = raw.decode("latin-1", errors="replace")

    text = text.replace("\x00", "").replace("\r\n", "\n").strip()
    if not text:
        return ""
    if len(text) > max_chars:
        text = text[:max_chars].rstrip() + "\n... [isi dipotong agar ringkas]"
    return text


def prepare_attachments(paths: Sequence[str | Path]) -> Dict[str, Any]:
    images_b64: List[str] = []
    image_names: List[str] = []
    image_paths: List[str] = []
    doc_blocks: List[str] = []
    doc_names: List[str] = []
    warnings: List[str] = []
    used_doc_chars = 0

    for raw in paths:
        p = Path(raw)
        kind = classify_attachment(p)
        if kind == "image":
            if len(images_b64) >= MAX_IMAGES_PER_TURN:
                warnings.append(f"Maksimal {MAX_IMAGES_PER_TURN} gambar per pesan ({p.name} dilewati).")
                continue
            b64 = encode_image_b64(p)
            if not b64:
                warnings.append(f"Gagal membaca gambar: {p.name}")
                continue
            images_b64.append(b64)
            image_names.append(p.name)
            image_paths.append(str(p))
        elif kind == "document":
            if len(doc_blocks) >= MAX_DOCS_PER_TURN:
                warnings.append(f"Maksimal {MAX_DOCS_PER_TURN} dokumen per pesan ({p.name} dilewati).")
                continue
            remain = MAX_TOTAL_DOC_CHARS - used_doc_chars
            if remain < 200:
                warnings.append(f"Batas konteks dokumen tercapai ({p.name} dilewati).")
                continue
            limit = min(MAX_DOC_CHARS_PER_FILE, remain)
            content = read_document_text(p, max_chars=limit)
            if not content:
                warnings.append(f"Isi file kosong atau tidak terbaca: {p.name}")
                continue
            used_doc_chars += len(content)
            doc_names.append(p.name)
            doc_blocks.append(f"[Lampiran File: {p.name}]\n{content}")
        else:
            warnings.append(f"Format belum didukung: {p.name}")

    return {
        "images_b64": images_b64,
        "image_names": image_names,
        "image_paths": image_paths,
        "doc_blocks": doc_blocks,
        "doc_names": doc_names,
        "warnings": warnings,
    }
