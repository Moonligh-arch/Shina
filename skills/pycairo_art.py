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
    def __init__(self, llm: Optional[OllamaClient] = None):
        ARTWORKS_DIR.mkdir(parents=True, exist_ok=True)
        self.llm = llm or OllamaClient()

    @staticmethod
    def has_visual_cue(text: str, due: List[str]) -> bool: 
        low = text.lower()
        cues = (
            "gambar", "lukis", "sketsa", "ilustrasi", "kartu",
            "stiker", "coret", "bikinin", "buatin", "buatkan",
            "svg", "warna",
        )
        if any(c in low for c in cues):
            return True
        claim = ("janji", "kemarin", "mana", "tagih", "hutang")
        if due and any(w in low for w in claim):
            return True
        return False 

    def decide_art_action(
        self, user_text: str, state: ShinaState 
    ) -> Tuple[str, str]:
        due = state.get_due_promises()
        if not self.has_visual_cue(user_text, due):
            return "none", ""
        prompt = "\n".join([
            "Kamu adalah intuisi batin Yumina Shina (dipanggil Yum/Yumina/Shina/Shin/ayang).",
            "### KONTEKS WAKTU & SUASANA HATI",
            state.get_realtime_context(),
            "",
            "### PESAN PENGGUNA",
            f"Pesan dia: {user_text}",
            "",
            "### TUGAS KEPUTUSAN",
            "Tentukan apakah dia sedang meminta atau menagih GAMBAR VISUAL "
            "(kartu, ilustrasi, atau objek gambar), lalu putuskan tindakan Yumina Shina "
            "berdasarkan kondisi batin, mood, dan jam saat ini:",
            "- Pilih 'none' jika dia tidak meminta gambar visual (misalnya cuma ngobrol, "
            "minta makanan/kopi, atau bantuan teks biasa).",
            "- Pilih 'draw' jika dia meminta gambar visual dan mood mendukung "
            "(terutama saat playful, warm, chill, flustered, atau obsessed melukis buat suami) "
            "serta jam masih wajar.",
            "- Pilih 'refuse' jika dia meminta gambar visual namun Yumina Shina sedang "
            "dingin/menolak/lelah (misalnya angry, jealous, annoyed, sleepy, atau larut malam).",
            "",
            "### FORMAT BALASAN",
            "Balas HANYA dengan satu objek JSON valid tanpa teks tambahan atau markdown fence:",
            "{",
            '  "action": "none | draw | refuse",',
            '  "detail": "deskripsi visual lengkap jika draw (pastikan ejaan nama benar, '
            'misal Moonlight x Yumina Shina), atau alasan perasaan Yumina Shina jika '
            'refuse, atau string kosong \\"\\" jika none"',
            "}",
        ])
        res = self.llm.chat_json(
            [{"role": "user", "content": prompt}],
            {"num_ctx": 2048, "num_predict": 180},
        ) 
        if not res:
            return "none", ""
        act = str(res.get("action", "none")).lower().strip()
        det = str(res.get("detail", "")).strip() 
        if act not in {"none", "draw", "refuse"}:
            return "none", "" 
        if act == "draw":
            ok_mood, reason = self._check_hard_limits(state)
            if not ok_mood:
                return "refuse", reason
            return "draw", det or user_text
        return act, det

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

    def _ask_draw_code(self, req_txt: str, err_hint: str = "") -> str:
        fix = f"\nPERBAIKI ERROR INI: {err_hint}" if err_hint else ""
        prompt = "\n".join([
            f"Gambar ilustrasi cantik untuk: {req_txt}", 
            CHEAT_SHEET,
            "ATURAN:",
            "1. Tulis HANYA fungsi Python: def draw(ctx, w, h):",
            "2. Buat latar estetik, objek utama rapi di tengah,",
            "   dan pastikan teks TIDAK menabrak objek utama",
            "   (taruh teks di bawah objek dgn jarak lega).",
            "3. Tanpa penjelasan di luar kode." + fix,
        ])
        opts = {
            "num_ctx": 2048,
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

    def generate_svg(self, req_txt: str) -> Tuple[Optional[Path], str]:
        err = ""
        for _ in range(2):
            code = self._ask_draw_code(req_txt, err_hint=err)
            if not code:
                err = "Kode kosong dari model"
                continue 
            path, msg = self._render_svg(code)
            if path: 
                return path, "OK"
            err = msg
        return None, err or "Gagal membuat gambar"

