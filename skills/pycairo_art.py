import ast
import math
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import cairo

from shina_core.config import ARTWORKS_DIR
from shina_core.llm import OllamaClient
from shina_core.state import ShinaState

BANNED = {
    "open", "eval", "exec", "compile",
    "__import__", "os", "sys", "subprocess",
}


def _safe_import(name: str, *a: Any, **kw: Any) -> Any:
    if name == "math":
        return math
    if name == "cairo":
        return cairo
    raise ImportError(f"Import dilarang: {name}")


def draw_heart(ctx: Any, cx: float, cy: float, size: float) -> None:
    ctx.move_to(cx, cy - size * 0.2)
    ctx.curve_to(
        cx - size * 0.5, cy - size * 0.68,
        cx - size * 0.92, cy + size * 0.05,
        cx, cy + size * 0.55,
    )
    ctx.curve_to(
        cx + size * 0.92, cy + size * 0.05,
        cx + size * 0.5, cy - size * 0.68,
        cx, cy - size * 0.2,
    )
    ctx.close_path()


def draw_star(
    ctx: Any, cx: float, cy: float, r_out: float, pts: int = 5
) -> None:
    r_in = r_out * 0.42
    for i in range(pts * 2):
        ang = -math.pi / 2 + i * math.pi / pts
        r = r_out if i % 2 == 0 else r_in
        px, py = cx + math.cos(ang) * r, cy + math.sin(ang) * r
        if i == 0:
            ctx.move_to(px, py)
        else:
            ctx.line_to(px, py)
    ctx.close_path()


def draw_rounded_rect(
    ctx: Any, x: float, y: float, rw: float, rh: float, rad: float = 20
) -> None:
    r = min(rad, rw / 2, rh / 2)
    ctx.new_sub_path()
    ctx.arc(x + rw - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + rw - r, y + rh - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + rh - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    ctx.close_path()


def draw_text_center(
    ctx: Any, text: str, cx: float, cy: float,
    size: float = 28, bold: bool = True,
) -> None:
    wt = (
        cairo.FONT_WEIGHT_BOLD if bold
        else cairo.FONT_WEIGHT_NORMAL
    )
    ctx.select_font_face('Sans', cairo.FONT_SLANT_NORMAL, wt)
    ctx.set_font_size(size)
    s_txt = str(text)
    ext = ctx.text_extents(s_txt)
    tx = cx - (ext.width / 2 + ext.x_bearing)
    ty = cy - (ext.height / 2 + ext.y_bearing)
    ctx.move_to(tx, ty)
    ctx.show_text(s_txt)


SAFE_BUILTINS: Dict[str, Any] = {
    "range": range, "len": len, "min": min, "max": max,
    "abs": abs, "int": int, "float": float, "round": round,
    "enumerate": enumerate, "zip": zip, "sum": sum,
    "list": list, "tuple": tuple, "dict": dict,
    "str": str, "bool": bool,
    "draw_heart": draw_heart,
    "draw_star": draw_star,
    "draw_rounded_rect": draw_rounded_rect,
    "draw_text_center": draw_text_center,
    "__import__": _safe_import,
}



def _clean_code(raw: str) -> str:
    txt = raw.strip()
    if "```" in txt:
        m = re.search(r"```(?:python|py)?\s*(.*?)```", txt, re.S | re.I)
        if m:
            txt = m.group(1).strip()
        else:
            txt = re.sub(r"^```(?:python|py)?\s*", "", txt, flags=re.I)
            txt = txt.replace("```", "").strip()
    idx = txt.find("def draw(")
    if idx > 0 and "import " not in txt[:idx]:
        txt = txt[idx:]
    lines = txt.splitlines()
    for i in range(len(lines), 1, -1):
        cand = "\n".join(lines[:i]).strip()
        try:
            ast.parse(cand)
            return cand
        except SyntaxError:
            continue
    return txt


def validate_draw_ast(code: str) -> Tuple[bool, str]:
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        return False, f"SyntaxError baris {e.lineno}: {e.msg}"
    has_draw = False
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            for al in node.names:
                if al.name.split(".")[0] not in {"math", "cairo"}:
                    return False, f"Import dilarang: {al.name}"
        elif isinstance(node, ast.Name) and node.id in BANNED:
            return False, f"Simbol dilarang: {node.id}"
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__"):
                return False, f"Atribut dilarang: {node.attr}"
            if isinstance(node.value, ast.Name):
                if node.value.id == "ctx" and not hasattr(
                    cairo.Context, node.attr
                ):
                    return (
                        False,
                        f"ctx.{node.attr}() tidak ada di Pycairo!",
                    )
                if node.value.id == "cairo" and not hasattr(
                    cairo, node.attr
                ):
                    return (
                        False,
                        f"cairo.{node.attr} tidak ada di cairo!",
                    )
        if isinstance(node, ast.Call):
            fn = getattr(node.func, "attr", "")
            if fn == "curve_to" and len(node.args) != 6:
                return False, "ctx.curve_to wajib 6 argumen!"
            if fn in {"set_source_rgb", "set_source_rgba"}:
                for arg in node.args[:3]:
                    if (
                        isinstance(arg, ast.Constant)
                        and isinstance(arg.value, (int, float))
                        and arg.value > 1.0
                    ):
                        return False, "RGB wajib float 0.0-1.0!"
        if isinstance(node, ast.FunctionDef) and node.name == "draw":
            has_draw = True
    if not has_draw:
        return False, "Fungsi def draw(ctx, w, h): belum ada"
    return True, "OK"


CHEAT_SHEET = "\n".join([
    "API PYCAIRO & HELPER SIAP PAKAI (w=512, h=512):",
    "- Warna float 0.0-1.0: ctx.set_source_rgb(r, g, b)",
    "  atau ctx.set_source_rgba(r, g, b, a)",
    "- Helper bentuk rapi (SUDAH TERSEDIA LANGSUNG, tinggal panggil",
    "  lalu ctx.fill() atau ctx.stroke()):",
    "  * draw_heart(ctx, cx, cy, size)  # hati tegak simetris!",
    "  * draw_star(ctx, cx, cy, r_out, pts=5)",
    "  * draw_rounded_rect(ctx, x, y, rw, rh, rad=24)",
    "  * draw_text_center(ctx, teks, cx, cy, size=28, bold=True)",
    "    (catatan: atur warna teks dulu sebelum draw_text_center!)",
    "- Primitif Cairo: ctx.rectangle(x,y,rw,rh),",
    "  ctx.arc(cx,cy,r,0,2*math.pi), ctx.move_to, ctx.line_to,",
    "  ctx.curve_to(x1,y1,x2,y2,x3,y3), ctx.fill(), ctx.stroke(),",
    "  ctx.set_line_width(n).",
])


class PycairoArtSkill:
    _VISUAL_VERBS_RE = re.compile(
        r"\b(gambar\w*|lukis\w*|sketsa\w*|ilustrasi\w*|coret\w*|doodle|"
        r"visual\w*|kanvas|kuas|svg|potret|kartu\s+ucapan)\b",
        re.IGNORECASE,
    )
    _CREATIVE_REQUEST_RE = re.compile(
        r"\b(bikin(?:in)?|buat(?:in|kan)?|tunjuk(?:in)?|kasih\s+lihat)\b"
        r".{0,32}\b(pemandangan|langit|bintang|bunga|kucing|hati|love|"
        r"kafe|hujan|senja|bulan|kartu|stiker|karya)\b",
        re.IGNORECASE,
    )

    def __init__(self, llm: Optional[OllamaClient] = None):
        ARTWORKS_DIR.mkdir(parents=True, exist_ok=True)
        self.llm = llm or OllamaClient()

    @classmethod
    def has_visual_cue(cls, text: str, due: List[str]) -> bool:
        clean = text.strip()
        if len(clean) < 4:
            return False
        if cls._VISUAL_VERBS_RE.search(clean) or cls._CREATIVE_REQUEST_RE.search(clean):
            return True
        if due and re.search(
            r"\b(janji|kemarin|mana|tagih|hutang|kapan)\b", clean, re.IGNORECASE
        ):
            return True
        return False

    def decide_art_plan(
        self, user_text: str, state: ShinaState
    ) -> Tuple[str, str, str]:
        due = state.get_due_promises()
        if not self.has_visual_cue(user_text, due):
            return "none", "", "object"
        prompt = "\n".join([
            "Kamu adalah intuisi batin Yumina Shina (dipanggil Yum/Yumina/Shina/Shin/ayang).",
            "### KONTEKS WAKTU & SUASANA HATI",
            state.get_realtime_context(),
            "",
            "### PESAN PENGGUNA",
            f"Pesan dia: {user_text}",
            "",
            "### TUGAS KEPUTUSAN",
            "Tentukan apakah dia meminta/menagih Yumina Shina untuk MENGGAMBAR / "
            "MELUKIS karya visual baru, bukan sekadar bertanya teks atau membahas foto lampiran:",
            "- Pilih 'none' jika dia tidak meminta Yumina Shina menggambar "
            "(misal cuma ngobrol, bahas foto/file yang dia kirim, minta kopi, atau bercanda biasa).",
            "- Pilih 'draw' jika dia meminta/menagih gambar visual dan mood mendukung.",
            "- Pilih 'refuse' jika dia meminta gambar visual namun Yumina Shina sedang "
            "dingin/menolak/lelah (misal angry, jealous, annoyed, sleepy, atau larut malam).",
            "",
            "### FORMAT BALASAN",
            "Balas HANYA satu JSON datar valid:",
            "{",
            '  "action": "none | draw | refuse",',
            '  "composition": "object | landscape" (object=fokus satu objek/tokoh/kartu; '
            'landscape=pemandangan/langit/ruangan/kafe/suasana penuh),',
            '  "detail": "deskripsi visual lengkap jika draw (pastikan ejaan nama benar, '
            'misal Moonlight x Yumina Shina), atau alasan perasaan jika refuse, atau \\"\\" jika none"',
            "}",
        ])
        res = self.llm.chat_json(
            [{"role": "user", "content": prompt}],
            {"num_predict": 180},
        )
        if not res:
            return "none", "", "object"
        act = str(res.get("action", "none")).lower().strip()
        det = str(res.get("detail", "")).strip()
        comp = str(res.get("composition", "object")).lower().strip()
        if comp not in {"object", "landscape"}:
            comp = "object"
        if act not in {"none", "draw", "refuse"}:
            return "none", "", "object"
        if act == "draw":
            ok_mood, reason = self._check_hard_limits(state)
            if not ok_mood:
                return "refuse", reason, comp
            return "draw", det or user_text, comp
        return act, det, comp

    def decide_art_action(
        self, user_text: str, state: ShinaState
    ) -> Tuple[str, str]:
        act, det, _comp = self.decide_art_plan(user_text, state)
        return act, det

    def plan_surprise_art(
        self,
        user_text: str,
        state: ShinaState,
        had_morning_greet: bool = False,
    ) -> Tuple[bool, str, str]:
        """Nilai apakah momen obrolan pas untuk mengirim karya kejutan spontan."""
        if not state.can_send_surprise_art():
            return False, "", "object"
        prompt = "\n".join([
            "Kamu adalah intuisi pelukis Yumina Shina.",
            state.get_realtime_context(),
            f"Pesan terbaru suamimu: {user_text[:300]}",
            f"Konteks pagi pertama: {'ya' if had_morning_greet else 'tidak'}",
            "Apakah momen ini terasa spesial/hangat/intim untuk DIAM-DIAM "
            "memberinya hadiah sketsa kejutan kecil (misalnya dia baru selesai kerja, "
            "lagi rindu/romantis, capek perlu dihibur, atau momen manis)?",
            "Jawab FALSE untuk obrolan biasa yang tidak butuh gambar.",
            "Balas HANYA JSON datar:",
            '{"send": true/false, "composition": "object | landscape", '
            '"subject": "ide lukisan hangat pendek yang nyambung dengan pesan dia, atau \\"\\""}',
        ])
        res = self.llm.chat_json(
            [{"role": "user", "content": prompt}],
            {"num_predict": 120},
        )
        if not res or res.get("send") is not True:
            return False, "", "object"
        subj = str(res.get("subject", "")).strip()
        comp = str(res.get("composition", "object")).lower().strip()
        if comp not in {"object", "landscape"}:
            comp = "object"
        if len(subj) < 6:
            return False, "", comp
        return True, subj, comp

    @staticmethod
    def _check_hard_limits(state: ShinaState) -> Tuple[bool, str]:
        now = datetime.now()
        with state._lock:
            mood = state.data.get("mood", "playful")
            energy = int(state.data.get("energy", 80))
        if now.hour < 4 or (now.hour == 23 and now.minute >= 45):
            return False, "sudah tengah malam waktunya tidur"
        if mood == "sleepy" or energy < 20:
            return False, "mata udah ngantuk dan capek banget"
        if mood in {"angry", "jealous"}:
            return False, "hatiku lagi dingin dan nggak pengen megang kuas dulu"
        return True, "ok"

    def _ask_draw_code(
        self, req_txt: str, err_hint: str = "", composition: str = "object"
    ) -> str:
        fix = f"\nPERBAIKI ERROR INI: {err_hint}" if err_hint else ""
        if composition == "landscape":
            layout_rule = (
                "2. KOMPOSISI LANSKAP/SUASANA (penuh 512x512 edge-to-edge):\n"
                "   - Bangun 3 lapis kedalaman: latar langit/cahaya (gradient/langit penuh), "
                "lapis tengah (siluet cakrawala/jendela/kafe/bukit), dan detail depan "
                "(pantulan cahaya, partikel hujan/bintang/daun).\n"
                "   - Hindari menaruh teks besar di tengah; teks opsional kecil hanya di pojok "
                "atau pita bawah bila perlu (tanpa teks pun sangat bagus)."
            )
        else:
            layout_rule = (
                "2. KOMPOSISI FOKUS OBJEK (512x512):\n"
                "   - Buat latar lembut dengan vignette/radial glow halus yang tidak ramai.\n"
                "   - Letakkan objek utama rapi di tengah (mengisi sekitar 50-65% kanvas) "
                "dengan highlight & bayangan berlapis.\n"
                "   - Jika ada teks, tempatkan rapi di pita bawah (y >= 445) dengan jarak lega "
                "agar tidak pernah menabrak objek utama."
            )
        prompt = "\n".join([
            f"Gambar ilustrasi cantik untuk: {req_txt}",
            CHEAT_SHEET,
            "ATURAN:",
            "1. Tulis HANYA fungsi Python: def draw(ctx, w, h):",
            layout_rule,
            "3. Tanpa penjelasan di luar kode." + fix,
        ])
        opts = {
            "num_ctx": 4096,
            "temperature": 0.2,
            "num_predict": 1024,
            "stop": ["\nUser:", "\nDia:"],
        }
        chunks = list(
            self.llm.chat_stream(
                [{"role": "user", "content": prompt}], opts
            )
        )
        return _clean_code("".join(chunks))

    def _render_svg(self, code: str) -> Tuple[Optional[Path], str]:
        ok, msg = validate_draw_ast(code)
        if not ok:
            return None, msg
        ns: Dict[str, Any] = {
            "cairo": cairo, "math": math, "__builtins__": SAFE_BUILTINS
        }
        try:
            exec(compile(code, "<shina_art>", "exec"), ns, ns)
            ts = f"{datetime.now():%Y%m%d_%H%M%S}"
            out = ARTWORKS_DIR / f"art_{ts}.svg"
            surf = cairo.SVGSurface(str(out), 512, 512)
            ctx = cairo.Context(surf)
            ns["draw"](ctx, 512, 512)
            surf.finish()
            if not out.exists() or out.stat().st_size < 120:
                return None, "Hasil SVG kosong"
            return out, "OK"
        except Exception as e:
            return None, f"{type(e).__name__}: {e}"

    def generate_svg(
        self, req_txt: str, composition: str = "object"
    ) -> Tuple[Optional[Path], str]:
        err = ""
        for _ in range(2):
            code = self._ask_draw_code(
                req_txt, err_hint=err, composition=composition
            )
            if not code:
                err = "Kode kosong dari model"
                continue
            path, msg = self._render_svg(code)
            if path:
                return path, "OK"
            err = msg
        return None, err or "Gagal membuat gambar"

