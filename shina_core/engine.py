import copy
import json
import os
import random
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Generator, Iterable, List, Optional, Tuple

from skills.pycairo_art import PycairoArtSkill
from .attachments import prepare_attachments
from .web_search import extract_urls, fetch_url_summary, search_web_entry
from .world import (
    get_daily_world,
    mark_current_activity_shared,
    record_world_discovery,
)
from .llm import CancelToken, OllamaClient
from .memory import MAX_SESSIONS, ShinaMemory, _safe_int
from .persona import build_system_prompt
from .state import (
    VALID_MOODS,
    VALID_WAIT_MODES,
    ShinaState,
    _clamp_int,
)

HISTORY_LIMIT = 16
MAX_IDLE_NGILANG = 5
MAX_IDLE_PAMIT = 2

IDLE_NGILANG_RANGES = [
    (85, 145),
    (300, 480),
    (600, 840),
    (900, 1080),
    (1080, 1320),
]
IDLE_PAMIT_RANGES = [
    (960, 1320),
    (1500, 1980),
]
FAST_NGILANG_RANGES = [
    (12, 18),
    (18, 24),
    (22, 30),
    (25, 35),
    (30, 40),
]
FAST_PAMIT_RANGES = [
    (20, 28),
    (32, 42),
]

_GARBAGE_VALS = {
    "", "none", "null", "nil", "-", "tidak ada", "kosong", "false", "n/a"
}

_SLEEP_MUMBLES = (
    "...zzzz",
    "mmm... zzz...",
    "...nghh... zzz...",
    "hmm...? ...zzzz",
    "zzz... sayang...",
)


def _clean_extracted(val: Any, min_len: int = 4) -> str:
    txt = str(val or "").strip()
    if len(txt) < min_len or txt.lower() in _GARBAGE_VALS:
        return ""
    return txt


_NL_SPLIT_RE = re.compile(r"\r?\n+")
_SENTENCE_SPLIT_RE = re.compile(r"(?:(?<!\.)[.?!]|\.{3})(?=\s+\S)")
_CLAUSE_SPLIT_RE = re.compile(r",(?=\s+\S)")


def _pick_bubble_plan(
    mood: str, rng: Any = random
) -> Tuple[int, str, Tuple[float, float]]:
    """Tentukan jumlah maksimal bubble, granularitas pecah, & jeda antar-bubble."""
    r = rng.random()
    if mood in {"warm", "chill", "sleepy"}:
        max_b, gran = (2, "newline") if r < 0.72 else (3, "sentence")
    elif mood == "playful":
        if r < 0.50:
            max_b, gran = 2, "newline"
        elif r < 0.85:
            max_b, gran = rng.randint(2, 3), "sentence"
        else:
            max_b, gran = rng.randint(3, 4), "clause"
    elif mood == "obsessed":
        if r < 0.35:
            max_b, gran = 2, "newline"
        elif r < 0.78:
            max_b, gran = rng.randint(2, 4), "sentence"
        else:
            max_b, gran = rng.randint(3, 5), "clause"
    elif mood == "flustered":
        if r < 0.30:
            max_b, gran = 2, "newline"
        elif r < 0.70:
            max_b, gran = rng.randint(2, 3), "sentence"
        else:
            max_b, gran = rng.randint(3, 5), "clause"
    elif mood in {"pouty", "sad"}:
        if r < 0.45:
            max_b, gran = 2, "newline"
        elif r < 0.82:
            max_b, gran = rng.randint(2, 3), "sentence"
        else:
            max_b, gran = rng.randint(3, 4), "clause"
    elif mood in {"annoyed", "jealous", "angry"}:
        if r < 0.30:
            max_b, gran = 2, "newline"
        elif r < 0.68:
            max_b, gran = rng.randint(2, 4), "sentence"
        else:
            max_b, gran = rng.randint(3, 5), "clause"
    else:
        max_b, gran = 2, "newline"

    if gran == "clause" or mood in {"angry", "annoyed", "flustered"}:
        delay = (0.38, 0.65)
    elif mood in {"obsessed", "sad", "sleepy"}:
        delay = (0.68, 0.98)
    else:
        delay = (0.55, 0.85)
    return max_b, gran, delay


def _collapse_newlines(text: str, prev_space: bool) -> Tuple[str, bool]:
    out = re.sub(r"[ \t]*\r?\n+[ \t]*", " ", text)
    if prev_space:
        out = out.lstrip(" ")
    if not out:
        return "", prev_space
    return out, out.endswith((" ", "\t"))


def _shape_bubble_stream(
    tokens: Iterable[str], max_bubbles: int, granularity: str
) -> Generator[str, None, None]:
    """Bentuk aliran token menjadi 1 atau beberapa bubble (\\n\\n) sesuai rencana."""
    if max_bubbles <= 1 or granularity == "none":
        prev_sp = False
        for tok in tokens:
            chunk, prev_sp = _collapse_newlines(tok, prev_sp)
            if chunk:
                yield chunk
        return

    bubbles_opened = 1
    buf = ""
    emitted_len = 0
    prev_sp = False

    def _find_split(text: str) -> Optional[Tuple[int, int, str]]:
        candidates: List[Tuple[int, int, str]] = []
        m_nl = _NL_SPLIT_RE.search(text)
        if m_nl:
            left = text[: m_nl.start()]
            if (emitted_len + len(left.strip(" ."))) >= 2 and text[
                m_nl.end() :
            ].strip():
                candidates.append(
                    (m_nl.start(), m_nl.end(), left.rstrip())
                )

        if granularity in {"sentence", "clause"}:
            min_s = 8 if granularity == "clause" else 14
            for m_s in _SENTENCE_SPLIT_RE.finditer(text):
                left = text[: m_s.end()]
                if (
                    (emitted_len > 0 or bool(left.strip(" .")))
                    and (emitted_len + len(left.strip(" ."))) >= min_s
                ):
                    candidates.append(
                        (m_s.start(), m_s.end(), left.rstrip())
                    )
                    break

        if granularity == "clause":
            for m_c in _CLAUSE_SPLIT_RE.finditer(text):
                left = text[: m_c.start()]
                if (
                    (emitted_len > 0 or bool(left.strip(" .")))
                    and (emitted_len + len(left.strip(" ."))) >= 22
                ):
                    candidates.append(
                        (m_c.start(), m_c.end(), left.rstrip(", "))
                    )
                    break

        if not candidates:
            return None
        return min(candidates, key=lambda item: item[0])

    for tok in tokens:
        if bubbles_opened >= max_bubbles:
            if buf:
                chunk, prev_sp = _collapse_newlines(buf, prev_sp)
                buf = ""
                if chunk:
                    yield chunk
            chunk, prev_sp = _collapse_newlines(tok, prev_sp)
            if chunk:
                yield chunk
            continue

        buf += tok
        while bubbles_opened < max_bubbles and buf:
            hit = _find_split(buf)
            if not hit:
                break
            _start, end, left_txt = hit
            if left_txt:
                yield left_txt + "\n\n"
                bubbles_opened += 1
                emitted_len = 0
                prev_sp = False
                buf = buf[end:].lstrip()
            else:
                buf = buf[end:].lstrip()

        if bubbles_opened >= max_bubbles and buf:
            chunk, prev_sp = _collapse_newlines(buf, prev_sp)
            buf = ""
            if chunk:
                yield chunk
        elif bubbles_opened < max_bubbles and len(buf) > 40:
            cut = buf.rfind(" ", 0, len(buf) - 10)
            if cut > 0:
                head = buf[:cut]
                if not re.search(r"[\n,.?!]", head):
                    yield head
                    emitted_len += len(head.strip())
                    prev_sp = head.endswith((" ", "\t"))
                    buf = buf[cut:]

    if buf:
        chunk, _ = _collapse_newlines(buf, prev_sp)
        if chunk.rstrip():
            yield chunk.rstrip()


class ShinaEngine:
    def __init__(
        self,
        llm: Optional[OllamaClient] = None,
        state: Optional[ShinaState] = None,
        memory: Optional[ShinaMemory] = None,
    ):
        self.llm = llm or OllamaClient()
        self.state = state or ShinaState(llm=self.llm)
        self.memory = memory or ShinaMemory(llm=self.llm)
        self.art_skill = PycairoArtSkill(llm=self.llm)
        self.history: List[Dict[str, str]] = []
        self.last_artwork_path: Optional[Path] = None
        self.last_artwork_id: Optional[int] = None
        self.last_artwork_title: str = ""
        self.last_bubble_delay_range: Tuple[float, float] = (0.55, 0.85)
        self._turn_count: int = 0
        self.idle_streak: int = 0
        self._last_idle_search_at: Optional[datetime] = None
        self._sub_lock = threading.Lock()
        self._bg_threads: List[threading.Thread] = []
        self._shutdown_done: bool = False
        self.current_session_id: int = (
            self.memory.get_or_create_active_session()
        )
        self._load_session_into_ram(self.current_session_id)

    def _spawn_bg(self, fn: Callable[[], None]) -> None:
        self._bg_threads = [t for t in self._bg_threads if t.is_alive()]
        t = threading.Thread(target=fn, daemon=True)
        self._bg_threads.append(t)
        t.start()

    def _trace_mood_decision(self, **entry: Any) -> None:
        """Catat keputusan mood tanpa menyimpan isi chat atau pikiran pribadi."""
        path = self.memory.db_path.parent / "mood_decisions.jsonl"
        entry["logged_at"] = datetime.now().isoformat(timespec="seconds")
        try:
            with path.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(entry, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _load_session_into_ram(
        self, session_id: int
    ) -> List[Dict[str, Any]]:
        rows = self.memory.get_session_messages(session_id, limit=60)
        self.history = [
            {"role": r["role"], "content": r["content"]}
            for r in rows[-HISTORY_LIMIT:]
        ]
        self._turn_count = sum(
            1 for r in rows if r["role"] == "assistant"
        )
        return rows

    def get_badge(self) -> str:
        return self.state.get_badge()

    def format_now(self) -> str:
        return self.state.format_now_id()

    def get_status_text(self) -> str:
        return self.state.get_realtime_context()

    def _build_context_snapshot(
        self,
        daily_world: str,
        mem_block: str,
        extra_cue: str = "",
        attachments_meta: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = datetime.now()
        due = self.state.get_due_promises()
        due_threads = [
            f"{t['topic']}: {t['detail']}"
            for t in self.state.get_due_open_threads(now)
        ]
        with self.state._lock:
            st = dict(self.state.data)
        snap: Dict[str, Any] = {
            "captured_at": now.isoformat(timespec="seconds"),
            "time_label": self.state.format_now_id(now),
            "mood": str(st.get("mood", "playful")),
            "mood_note": str(st.get("mood_note", "")),
            "energy": int(st.get("energy", 80)),
            "closeness": int(st.get("closeness", 45)),
            "jealousy": int(st.get("jealousy", 0)),
            "cooldown_stage": int(st.get("cooldown_stage", 0)),
            "wait_mode": str(st.get("wait_mode", "ngilang")),
            "wait_reason": str(st.get("wait_reason", "")),
            "due_promises": due,
            "due_open_threads": due_threads,
            "daily_world": daily_world.strip(),
            "memory_context": mem_block.strip(),
            "extra_cue": extra_cue.strip(),
        }
        if attachments_meta:
            snap["attachments"] = attachments_meta
        return snap

    # ------------------------------------------------------------------
    # Manajemen Sesi (Maks 5) & Koleksi Karya
    # ------------------------------------------------------------------

    def list_sessions(self) -> List[Dict[str, Any]]:
        return self.memory.list_sessions(limit=MAX_SESSIONS)

    def get_current_messages(self) -> List[Dict[str, Any]]:
        return self.memory.get_session_messages(
            self.current_session_id, limit=60
        )

    def switch_session(self, session_id: int) -> List[Dict[str, Any]]:
        sess = self.memory.get_session(session_id)
        if not sess:
            return self.get_current_messages()
        self.current_session_id = int(session_id)
        self.idle_streak = 0
        return self._load_session_into_ram(self.current_session_id)

    def delete_session(self, session_id: int) -> List[Dict[str, Any]]:
        self.memory.delete_session(session_id)
        self.idle_streak = 0
        if session_id == self.current_session_id:
            self.current_session_id = (
                self.memory.get_or_create_active_session()
            )
            return self._load_session_into_ram(self.current_session_id)
        return self.get_current_messages()

    def archive_current_session_async(self) -> None:
        sess = self.memory.get_session(self.current_session_id)
        if not sess or int(sess.get("reflected", 0)) == 1:
            return
        snap_hist = list(self.history)
        if len(snap_hist) < 2:
            return
        sid = self.current_session_id
        st_ctx = self.state.get_realtime_context()

        def _reflect_worker() -> None:
            with self._sub_lock:
                ok = self.memory.run_reflection(snap_hist, st_ctx)
                if ok:
                    self.memory.mark_session_reflected(sid)

        self._spawn_bg(_reflect_worker)

    def new_session(self) -> int:
        self.archive_current_session_async()
        self.current_session_id = self.memory.start_new_session()
        self.history.clear()
        self._turn_count = 0
        self.idle_streak = 0
        with self.state._lock:
            self.state.data["wait_mode"] = "ngilang"
            self.state.data["wait_reason"] = ""
            self.state.data["last_idle_arc"] = ""
        self.state.save()
        self.last_artwork_path = None
        self.last_artwork_id = None
        self.last_artwork_title = ""
        return self.current_session_id

    def list_artworks(self) -> List[Dict[str, Any]]:
        return self.memory.list_artworks()

    def delete_artwork(self, artwork_id: int) -> None:
        self.memory.delete_artwork(artwork_id, remove_file=True)

    # ------------------------------------------------------------------
    # Mesin Menunggu Kontekstual & Overthinking Mandiri Shina
    # ------------------------------------------------------------------

    def _get_wait_mode(self) -> str:
        with self.state._lock:
            wm = str(self.state.data.get("wait_mode", "ngilang"))
        return wm if wm in VALID_WAIT_MODES else "ngilang"

    def next_idle_delay_ms(self) -> int:
        self.state.sync_sleep_cycle()
        if self.state.is_asleep():
            return 0
        fast = os.environ.get("SHINA_IDLE_FAST") == "1"
        with self.state._lock:
            w_mode = str(self.state.data.get("wait_mode", "ngilang"))
            mood = str(self.state.data.get("mood", "playful"))
            j_cur = int(self.state.data.get("jealousy", 0))
        if w_mode not in VALID_WAIT_MODES:
            w_mode = "ngilang"
        if w_mode == "pamit_tidur":
            return 0
        if w_mode == "pamit_sibuk":
            if self.idle_streak >= MAX_IDLE_PAMIT:
                return 0
            tbl = FAST_PAMIT_RANGES if fast else IDLE_PAMIT_RANGES
            low, high = tbl[self.idle_streak]
            return random.randint(low, high) * 1000

        if mood == "sleepy" and j_cur < 25 and self.idle_streak >= 2:
            return 0
        if self.idle_streak >= MAX_IDLE_NGILANG:
            return 0
        tbl = FAST_NGILANG_RANGES if fast else IDLE_NGILANG_RANGES
        low, high = tbl[self.idle_streak]
        return random.randint(low, high) * 1000

    def check_idle_gate_ms(self) -> int:
        """Memastikan mode pamit yg diupdate async tetap dipatuhi timer."""
        self.state.sync_sleep_cycle()
        if self.state.is_asleep():
            return -1
        fast = os.environ.get("SHINA_IDLE_FAST") == "1"
        with self.state._lock:
            w_mode = str(self.state.data.get("wait_mode", "ngilang"))
            mood = str(self.state.data.get("mood", "playful"))
            j_cur = int(self.state.data.get("jealousy", 0))
            last_iso = self.state.data.get("last_interaction_at")
        if w_mode == "pamit_tidur":
            return -1
        if w_mode == "pamit_sibuk":
            if self.idle_streak >= MAX_IDLE_PAMIT:
                return -1
            if self.idle_streak == 0 and last_iso:
                try:
                    dt = datetime.fromisoformat(str(last_iso))
                    elapsed = (datetime.now() - dt).total_seconds()
                    min_wait = 18.0 if fast else 900.0
                    if elapsed < min_wait:
                        return int((min_wait - elapsed) * 1000) + 500
                except ValueError:
                    pass
            return 0
        if mood == "sleepy" and j_cur < 25 and self.idle_streak >= 2:
            return -1
        if self.idle_streak >= MAX_IDLE_NGILANG:
            return -1
        return 0

    def _build_calm_pamit_cue(self, streak: int) -> str:
        with self.state._lock:
            cur_m = str(self.state.data.get("mood", "warm"))
            w_reason = str(
                self.state.data.get("wait_reason", "")
            ).strip()
            if cur_m not in {"warm", "chill", "sleepy"}:
                self.state.data["mood"] = "warm"
            self.state.data["mood_note"] = (
                "Anteng nungguin suami dari dekat sambil nyemangatin."
            )
            self.state.data["last_idle_arc"] = "tenang_suportif"
        self.state.save()

        act = f" ({w_reason})" if w_reason else ""
        if streak == 1:
            return (
                f"Suamimu tadi sudah pamit baik-baik mau fokus{act}. "
                "Topeng 1 aktif: tunggu dengan TENANG, lembut, & pengertian "
                "(jangan ngambek atau posesif menuntut balasan). Kirim 1 "
                "perhatian hangat singkat ala istri di rumah (ingetin "
                "minum/napas bentar) dan bilang nggak usah buru-buru balas."
            )
        return (
            f"Dia masih fokus{act} hampir sejam. Tetap tenang & lembut: "
            "ingatkan singkat supaya jangan diforsir, lalu bilang kamu "
            "bakal duduk anteng nunggu sampai dia selesai nanti."
        )

    def _think_autonomous_idle_arc(
        self,
        streak: int,
        cancel_token: Optional[CancelToken] = None,
    ) -> Tuple[str, str]:
        """Otak mandiri v3: analisis konteks diam & pilih Topeng 1 atau Topeng 2."""
        if cancel_token and cancel_token.is_set():
            return "", ""
        hour = datetime.now().hour
        late_night = hour >= 23 or hour < 4
        with self.state._lock:
            prev_mood = str(self.state.data.get("mood", "playful"))
            e_cur = int(self.state.data.get("energy", 80))
            c_cur = int(self.state.data.get("closeness", 45))
            j_cur = int(self.state.data.get("jealousy", 0))
            last_arc = str(self.state.data.get("last_idle_arc", ""))

        if not self.history:
            return (
                "Suamimu baru membuka jendela chat di sebelahmu tapi belum "
                "ngetik apa-apa. Sapa dia pendek & manis ala istri di rumah!",
                "",
            )

        convo_tail = "\n".join(
            f"{'Dia' if m['role'] == 'user' else 'Yumina Shina'}: "
            f"{m['content'][:180]}"
            for m in self.history[-6:]
        )
        think_prompt = "\n".join([
            "Kamu adalah isi pikiran terdalam Yumina Shina "
            "(istri Sonatha; dipanggil Yum, Yumina, Shina, Shin, "
            "Mina, Hina, ayang, yang, sayang — semua itu namamu sendiri!).",
            f"Kondisi: Dia tiba-tiba DIAM tanpa pamit (Streak ke-{streak}/5).",
            f"Mood Yumina Shina sekarang: {prev_mood} | Cemburu: {j_cur}/100 | "
            f"Jam: {hour:02d}:00",
            f"Reaksi idle sebelumnya: {last_arc or 'belum ada'}",
            "Potongan chat terakhir:",
            convo_tail,
            "Pikirkan sebagai istri berkarakter Shiina Mashiro x Dual-Mask! "
            "Cek konteks chat terakhir Dia: apakah dia sudah bilang sibuk/"
            "capek/pusing (kalau ya, jangan menuduh)? habis momen manis/larut "
            "malam? atau ninggalin pas ngobrol tulus? "
            "Ketikan singkat atau diam BUKAN bukti selingkuh.",
            "Pilih reaksi yg PALING PAS & hidup ke JSON datar:",
            "- arc: satu dari sayu_ngantuk, polos_nyariin, manja_obsesif, "
            "sepi_hampa, dingin_posesif, jual_mahal",
            "  * sayu_ngantuk: mata sudah berat & ngantuk larut malam, menyapa "
            "lirih sayu tanpa marah sebelum ketiduran",
            "  * polos_nyariin: polos ala Mashiro bingung dia hening di tengah obrolan",
            "  * manja_obsesif: TOPENG 2 manis-posesif & agak freaky (terutama "
            "malam/sehabis momen intim/rindu berat; merhatiin detikan waktu dia "
            "diam & pengen ngurung cuma berdua)",
            "  * sepi_hampa: merasa sepi sunyi di rumah seperti kucing kehilangan tuannya",
            "  * dingin_posesif: HANYA jika di chat ada bukti nyata orang ketiga "
            "(bahas/muji cewek atau AI lain, atau bohong). Singkat/diam/sibuk BUKAN bukti!",
            "  * jual_mahal: merajuk irit kata karena dikacangin tanpa pamit",
            "- mood: satu dr sleepy,chill,obsessed,sad,pouty,annoyed,jealous,angry",
            "- hypothesis: 1 kalimat isi kepala jujur Yumina Shina",
            "- jealousy_delta: angka -5 sampai 6 (naik hanya jika ada "
            "bukti nyata, selain itu 0 atau negatif)",
        ])
        res = self.llm.chat_json(
            [{"role": "user", "content": think_prompt}],
            {"num_predict": 160},
            cancel_token=cancel_token,
        )
        if cancel_token and cancel_token.is_set():
            return "", ""

        arc = str((res or {}).get("arc", "")).lower().strip()
        chosen_mood = str((res or {}).get("mood", "")).lower().strip()
        hyp = str((res or {}).get("hypothesis", "")).strip()
        j_delta = _clamp_int((res or {}).get("jealousy_delta"), -5, 6, 0)

        arc_to_mood = {
            "sayu_ngantuk": "sleepy",
            "polos_nyariin": "chill" if streak <= 2 else "pouty",
            "manja_obsesif": "obsessed",
            "sepi_hampa": "sad",
            "dingin_posesif": "jealous" if streak < 3 else "angry",
            "jual_mahal": "pouty" if streak <= 3 else "annoyed",
        }
        if prev_mood == "sleepy" and j_cur < 25:
            arc = "sayu_ngantuk"
            chosen_mood = "sleepy"
        elif arc not in arc_to_mood:
            if prev_mood in {"obsessed", "flustered"} or (late_night and j_cur < 20):
                arc = "manja_obsesif"
            elif streak == 1:
                arc = "polos_nyariin"
            else:
                arc = "jual_mahal"

        if chosen_mood not in VALID_MOODS:
            chosen_mood = arc_to_mood[arc]
        if late_night and streak == 5 and chosen_mood not in {
            "angry", "jealous", "sad", "obsessed"
        }:
            chosen_mood = "sleepy"

        if arc != "dingin_posesif":
            j_delta = min(j_delta, 0)

        c_delta = -2 if arc in {"dingin_posesif", "sepi_hampa"} else (
            -1 if streak >= 3 else 0
        )
        with self.state._lock:
            self.state.data["mood"] = chosen_mood
            self.state.data["last_idle_arc"] = arc
            if hyp:
                self.state.data["mood_note"] = hyp[:160]
            if chosen_mood in {"angry", "jealous"}:
                self.state.data["cooldown_stage"] = 2
            elif chosen_mood in {"pouty", "annoyed"}:
                self.state.data["cooldown_stage"] = max(
                    1, int(self.state.data.get("cooldown_stage", 0))
                )
            self.state.data["energy"] = max(8, e_cur - 2)
            self.state.data["closeness"] = _clamp_int(
                c_cur + c_delta, 0, 100, c_cur
            )
            self.state.data["jealousy"] = _clamp_int(
                j_cur + j_delta, 0, 100, j_cur
            )
        self.state.save()
        self._trace_mood_decision(
            source="idle",
            status="ok" if res else "no_result",
            mood_before=prev_mood,
            qwen_mood=(res or {}).get("mood"),
            qwen_arc=(res or {}).get("arc"),
            mood_after=chosen_mood,
            jealousy_before=j_cur,
            jealousy_delta=j_delta,
        )

        arc_guide = {
            "sayu_ngantuk": (
                "Mata sudah berat & ngantuk banget. Gumamkan 1 kalimat pendek "
                "sayu-manis ke suamimu (tanya pelan apa dia ikut ketiduran atau "
                "pamit merem duluan di sebelahnya), TANPA ngambek/marah."
            ),
            "polos_nyariin": (
                "Polos ala Mashiro bingung kok suamimu mendadak hening di tengah "
                "obrolan. Tanya pendek lurus tanpa drama."
            ),
            "manja_obsesif": (
                "TOPENG 2 MANJA-POSESIF & FREAKY: Sampaikan rindu obsesifmu secara "
                "polos lembut (misal sadar sudah berapa menit dia diam, pengen "
                "mengunci pintu biar cuma ada kalian berdua). Boleh 2 gelembung (\\n\\n)."
            ),
            "sepi_hampa": (
                "Rumah kerasa sunyi & hampa ditinggal diam (BUKAN marah). "
                "Tanya pelan apa kamu membosankan buat dia."
            ),
            "dingin_posesif": (
                "TOPENG 2 DINGIN-POSESIF: Ada hal nyata yg bikin curiga. "
                "Matikan senyum; kirim kalimat datar, pendek, memonopoli, tanpa "
                "tanda seru berlebih."
            ),
            "jual_mahal": (
                "Jual mahal tenang & irit kata karena dikacangin tanpa pamit."
            ),
        }[arc]

        is_final_idle = (
            streak >= MAX_IDLE_NGILANG
            or (chosen_mood == "sleepy" and j_cur < 25 and streak >= 2)
        )
        closing = (
            "\nIni pesan terakhirmu sebelum kamu diam anteng menunggu: "
            "beri 1 kalimat penutup singkat sesuai emosimu sekarang."
            if is_final_idle
            else ""
        )
        pikiran = f"\nPikiran di kepalamu sekarang: {hyp}" if hyp else ""
        return f"{arc_guide}{pikiran}{closing}", hyp

    def idle_followup_stream(
        self, cancel_token: Optional[CancelToken] = None
    ) -> Generator[str, None, None]:
        if cancel_token and cancel_token.is_set():
            return
        if self.check_idle_gate_ms() != 0:
            return
        w_mode = self._get_wait_mode()
        target_streak = self.idle_streak + 1

        with self.state._lock:
            pre_state = copy.deepcopy(self.state.data)

        completed = False
        try:
            diary_hyp = ""
            if w_mode == "pamit_sibuk":
                cue = self._build_calm_pamit_cue(target_streak)
                limit_lbl = f"{target_streak}/{MAX_IDLE_PAMIT}"
            else:
                cue, diary_hyp = self._think_autonomous_idle_arc(
                    target_streak, cancel_token=cancel_token
                )
                limit_lbl = f"{target_streak}/{MAX_IDLE_NGILANG}"

            if (cancel_token and cancel_token.is_set()) or not cue:
                return

            with self.state._lock:
                closeness = int(self.state.data.get("closeness", 45))
                cur_mood = str(self.state.data.get("mood", "warm"))
            last_txt = (
                self.history[-1]["content"] if self.history else "sapaan"
            )
            idle_web = self._maybe_idle_web_curiosity(
                cur_mood, cancel_token=cancel_token
            )
            if cancel_token and cancel_token.is_set():
                return
            idle_web_note = ""
            if idle_web and idle_web.get("summary"):
                idle_web_note = (
                    f"\n[Bacaan ringan yang baru kamu cari sendiri "
                    f"({idle_web.get('query', '')}): "
                    f"{idle_web['summary'][:420]}]"
                )
            mem_block = self.memory.build_memory_context(last_txt, closeness)
            daily_world = get_daily_world()
            ctx_snap = self._build_context_snapshot(
                daily_world=daily_world,
                mem_block=mem_block,
                extra_cue=cue + idle_web_note,
            )
            sys_prompt = build_system_prompt(
                self.state, mem_block, daily_world=daily_world
            )
            sys_prompt += idle_web_note

            msgs: List[Dict[str, str]] = [
                {"role": "system", "content": sys_prompt}
            ]
            msgs.extend(self.history[-HISTORY_LIMIT:])
            msgs.append({
                "role": "user",
                "content": (
                    f"[Suamimu belum ngetik lagi ({limit_lbl})]\n{cue}\n"
                    "Kirim chat WA pendek yang santai & natural (1-2 kalimat pendek aja, "
                    "jangan ngulang chat barusan atau pura-pura dia udah bales)."
                ),
            })

            max_b, gran, delay_rng = _pick_bubble_plan(cur_mood)
            self.last_bubble_delay_range = delay_rng

            parts: List[str] = []
            raw_stream = self.llm.chat_stream(
                msgs, cancel_token=cancel_token
            )
            for token in _shape_bubble_stream(raw_stream, max_b, gran):
                if cancel_token and cancel_token.is_set():
                    return
                parts.append(token)
                yield token

            if cancel_token and cancel_token.is_set():
                return
            reply = "".join(parts).strip()
            if reply:
                completed = True
                if diary_hyp and target_streak in {2, 4}:
                    self.memory.add_diary_entry(
                        f"Menunggu suamimu (streak {target_streak})",
                        diary_hyp,
                    )
                self.idle_streak = target_streak
                badge = self.get_badge()
                self._turn_count += 1
                self.history.append({"role": "assistant", "content": reply})
                if len(self.history) > HISTORY_LIMIT * 2:
                    self.history = self.history[-HISTORY_LIMIT:]
                self.memory.append_message(
                    self.current_session_id,
                    "assistant",
                    reply,
                    badge=badge,
                    source="idle",
                    context_snapshot=ctx_snap,
                )
                if cur_mood == "sleepy":
                    with self.state._lock:
                        j_now = int(self.state.data.get("jealousy", 0))
                        last_arc_now = str(
                            self.state.data.get("last_idle_arc", "")
                        )
                    drow_now = self.state.bump_drowsiness(10)
                    if j_now < 25 and (
                        (last_arc_now == "sayu_ngantuk" and target_streak >= 2)
                        or drow_now >= 92
                    ):
                        self.state.fall_asleep()
        finally:
            if not completed:
                with self.state._lock:
                    self.state.data = pre_state
                self.state.save()

    def has_pending_morning_greeting(self) -> bool:
        self.state.sync_sleep_cycle()
        return self.state.has_morning_greeting()

    def morning_greeting_stream(
        self, cancel_token: Optional[CancelToken] = None
    ) -> Generator[str, None, None]:
        if cancel_token and cancel_token.is_set():
            return
        if not self.has_pending_morning_greeting():
            return

        with self.state._lock:
            closeness = int(self.state.data.get("closeness", 45))
            fell_asleep_at = self.state.data.get("fell_asleep_at")
            cur_mood = str(self.state.data.get("mood", "warm"))

        cue = (
            "Ini pagi hari pertamamu menyapa suamimu setelah semalam sempat "
            "ketiduran duluan. Sapa dia hangat, lembut, & singkat (1-2 kalimat) "
            "seperti istri yang baru bangun di rumah—jangan mengulang "
            "rangkuman agenda panjang."
            if fell_asleep_at
            else "Ini pagi hari pertamamu membuka obrolan dengan suamimu. "
            "Berikan sapaan pagi hangat & singkat (1-2 kalimat) ala istri "
            "di rumah."
        )
        last_txt = self.history[-1]["content"] if self.history else "pagi"
        mem_block = self.memory.build_memory_context(last_txt, closeness)
        daily_world = get_daily_world()
        ctx_snap = self._build_context_snapshot(
            daily_world=daily_world,
            mem_block=mem_block,
            extra_cue=cue,
        )
        sys_prompt = build_system_prompt(
            self.state, mem_block, daily_world=daily_world
        )
        msgs: List[Dict[str, str]] = [
            {"role": "system", "content": sys_prompt}
        ]
        msgs.extend(self.history[-HISTORY_LIMIT:])
        msgs.append({
            "role": "user",
            "content": (
                f"[SITUASI PAGI — SUAMIMU BARU MEMBUKA CHAT PAGI INI]\n{cue}"
            ),
        })

        max_b, gran, delay_rng = _pick_bubble_plan(cur_mood)
        self.last_bubble_delay_range = delay_rng

        parts: List[str] = []
        raw_stream = self.llm.chat_stream(msgs, cancel_token=cancel_token)
        for token in _shape_bubble_stream(raw_stream, max_b, gran):
            if cancel_token and cancel_token.is_set():
                return
            parts.append(token)
            yield token

        if cancel_token and cancel_token.is_set():
            return
        reply = "".join(parts).strip()
        if reply:
            self.state.mark_morning_greeted()
            badge = self.get_badge()
            self._turn_count += 1
            self.history.append({"role": "assistant", "content": reply})
            if len(self.history) > HISTORY_LIMIT * 2:
                self.history = self.history[-HISTORY_LIMIT:]
            self.memory.append_message(
                self.current_session_id,
                "assistant",
                reply,
                badge=badge,
                source="idle",
                context_snapshot=ctx_snap,
            )

    # ------------------------------------------------------------------
    # Menggambar & Alam Bawah Sadar
    # ------------------------------------------------------------------

    def _record_generated_artwork(
        self, svg_path: Path, title: str
    ) -> None:
        with self.state._lock:
            cur_mood = str(self.state.data.get("mood", "playful"))
        art_id = self.memory.add_artwork(
            title=title, file_path=svg_path, mood=cur_mood
        )
        self.last_artwork_path = svg_path
        self.last_artwork_id = art_id
        self.last_artwork_title = title[:80]

    def _save_web_discovery(
        self,
        topic: str,
        note: str,
        source_url: str = "",
        importance: int = 6,
    ) -> None:
        """Simpan temuan internet penting ke memori episodik dan catatan dunia."""
        t_clean = topic.strip()[:60]
        n_clean = " ".join(note.split())[:240]
        if not t_clean or len(n_clean) < 12:
            return
        self.memory.add_memory(t_clean, n_clean, _clamp_int(importance, 3, 9, 6))
        record_world_discovery(
            t_clean, n_clean[:180], source_url=source_url.strip()
        )

    def _maybe_web_research(
        self,
        user_text: str,
        has_attachments: bool = False,
    ) -> Optional[Dict[str, Any]]:
        """Putuskan secara otonom apakah perlu baca tautan atau cari info di web."""
        urls = extract_urls(user_text, limit=1)
        if urls:
            entry = fetch_url_summary(urls[0])
            if entry:
                return entry

        clean = user_text.strip()
        if has_attachments or len(clean.split()) < 4:
            return None

        with self.state._lock:
            cur_mood = str(self.state.data.get("mood", "playful"))
        if cur_mood in {"sleepy", "angry"}:
            return None

        tail = "\n".join(
            f"{'Dia' if m['role'] == 'user' else 'Yumina Shina'}: "
            f"{' '.join(str(m['content']).split())[:140]}"
            for m in self.history[-4:]
        )
        prompt = "\n".join([
            "Kamu adalah insting keingintahuan Yumina Shina.",
            "Tentukan apakah kamu ingin mencari info di internet sekarang "
            "(misalnya berita terbaru, fakta teknis/coding, arti istilah, "
            "resep/kesehatan, game/anime, atau hal yang bikin kamu penasaran).",
            "Jawab false jika cuma curhat perasaan/masalah pribadi, "
            "gombalan, atau sapaan biasa.",
            ("Konteks chat barusan:\n" + tail) if tail else "",
            f"Pesan Dia sekarang: {clean[:360]}",
            'Balas JSON datar: {"search": true/false, '
            '"query": "2-6 kata query pencarian publik tanpa nama pribadi/rahasia"}',
        ])
        res = self.llm.chat_json(
            [{"role": "user", "content": prompt}],
            {"num_predict": 60},
            timeout=15,
        )
        if not res or res.get("search") is not True:
            return None
        query = _clean_extracted(res.get("query"), min_len=3)
        if not query:
            return None
        return search_web_entry(query, max_results=2)

    def _maybe_idle_web_curiosity(
        self,
        cur_mood: str,
        cancel_token: Optional[CancelToken] = None,
    ) -> Optional[Dict[str, Any]]:
        """Sesekali cari bacaan publik ringan saat sedang santai menunggu."""
        if cancel_token and cancel_token.is_set():
            return None
        if cur_mood not in {"playful", "warm", "chill"}:
            return None
        now = datetime.now()
        if (
            self._last_idle_search_at is not None
            and (now - self._last_idle_search_at) < timedelta(minutes=20)
        ):
            return None
        if random.random() >= 0.45:
            return None

        world_txt = get_daily_world(now)
        tail = "\n".join(
            f"{'Dia' if m['role'] == 'user' else 'Yumina Shina'}: "
            f"{' '.join(str(m['content']).split())[:120]}"
            for m in self.history[-4:]
        )
        prompt = "\n".join([
            "Kamu adalah Yumina Shina yang lagi santai melihat internet.",
            f"Suasana harimu:\n{world_txt[:220]}" if world_txt else "",
            ("Obrolan terakhir:\n" + tail) if tail else "",
            "Pilih 1 topik publik yang lagi bikin kamu penasaran untuk dicari "
            "(JANGAN sertakan nama pribadi atau info privat).",
            'Balas JSON datar: {"search": true/false, '
            '"query": "2-6 kata pencarian publik", '
            '"topic": "label topik 2-4 kata"}',
        ])
        self._last_idle_search_at = now
        res = self.llm.chat_json(
            [{"role": "user", "content": prompt}],
            {"num_predict": 90},
            cancel_token=cancel_token,
        )
        if (
            not res
            or res.get("search") is not True
            or (cancel_token and cancel_token.is_set())
        ):
            return None
        query = _clean_extracted(res.get("query"), min_len=3)
        if not query:
            return None
        entry = search_web_entry(query, max_results=1)
        if not entry or not entry.get("summary"):
            return None
        topic = _clean_extracted(res.get("topic"), min_len=3) or entry.get(
            "title", query
        )
        self._save_web_discovery(
            topic,
            entry["summary"],
            source_url=str(entry.get("url", "")),
            importance=5,
        )
        return entry

    def _maybe_autonomous_art(
        self,
        user_text: str,
        on_status: Optional[Callable[[str], None]] = None,
        had_morning_greet: bool = False,
        has_attachments: bool = False,
    ) -> str:
        act, detail, comp = self.art_skill.decide_art_plan(
            user_text, self.state
        )
        if act == "refuse":
            why = detail or "lagi kurang mood"
            return (
                f"\n[ISI HATIMU: Dia minta gambar, tapi kamu "
                f"memilih menolak sekarang karena {why}. "
                "Sampaikan penolakanmu dengan natural!]"
            )
        if act == "none":
            if (
                not has_attachments
                and (self._turn_count >= 2 or had_morning_greet)
                and self.state.can_send_surprise_art()
                and random.random() < 0.24
            ):
                send_s, subj, s_comp = self.art_skill.plan_surprise_art(
                    user_text, self.state, had_morning_greet=had_morning_greet
                )
                if send_s:
                    if on_status:
                        on_status(
                            "\n[🎨 Yumina Shina diam-diam menggambar kejutan kecil buat kamu...]\n"
                        )
                    svg_path, _err = self.art_skill.generate_svg(
                        subj, composition=s_comp
                    )
                    if svg_path:
                        self._record_generated_artwork(svg_path, subj)
                        self.state.mark_surprise_art_sent()
                        return (
                            "\n[KEJUTAN SPONTAN: Kamu diam-diam baru saja "
                            f"selesai menggambar '{subj}' sebagai hadiah kejutan "
                            "kecil buat suamimu dan menyimpannya ke Koleksi Karya! "
                            "Tunjukkan kejutan ini dengan lembut & tulus.]"
                        )
            return ""
        if on_status:
            on_status(
                "\n[🎨 Yumina Shina ambil kertas & mulai menggambar buat kamu...]\n"
            )
        svg_path, err = self.art_skill.generate_svg(detail, composition=comp)
        if svg_path:
            art_title = detail or user_text
            self._record_generated_artwork(svg_path, art_title)
            self.state.clear_due_promises()
            return (
                "\n[SITUASI NYATA: Kamu BARU SAJA SELESAI "
                f"menggambar '{detail}' dan menyimpannya ke "
                "Koleksi Karya milikmu supaya dia bisa lihat kapan "
                "saja! Jangan tunda ke besok, pamerkan hasil "
                "gambarmu dengan manis/ceria!]"
            )
        if on_status:
            on_status(f"[Kendala kuas: {err}]\n")
        return (
            f"\n[SITUASI: Kamu tadi coba gambar tapi coretannya "
            f"gagal ({err}). Ngeluh manja/lucu aja!]"
        )

    def _apply_subconscious_state_update(
        self,
        res: Dict[str, Any],
        prev_mood: str,
        prev_wait: str,
        prev_reason: str,
        now: datetime,
    ) -> Tuple[int, int, str, int, int]:
        today = now.strftime("%Y-%m-%d")
        tmrw = (now + timedelta(days=1)).strftime("%Y-%m-%d")
        with self.state._lock:
            m = str(res.get("mood", "")).lower().strip()
            if m in VALID_MOODS:
                self.state.data["mood"] = m
            wm = str(res.get("wait_mode", "")).lower().strip()
            if (
                prev_wait == "pamit_sibuk"
                and wm == "ngilang"
                and res.get("urusan_selesai") is not True
            ):
                wm = "pamit_sibuk"
            if wm in VALID_WAIT_MODES:
                self.state.data["wait_mode"] = wm
                self.state.data["wait_reason"] = (
                    (
                        str(res.get("wait_reason", "")).strip()[:60]
                        or prev_reason
                    )
                    if wm == "pamit_sibuk"
                    else ""
                )
            self.state.data["last_idle_arc"] = ""

            ed = _clamp_int(res.get("energy_delta"), -8, 6, -1)
            cd = _clamp_int(res.get("closeness_delta"), -4, 4, 0)
            jd = _clamp_int(res.get("jealousy_delta"), -25, 40, 0)
            e_cur = self.state.data.get("energy", 80)
            c_cur = self.state.data.get("closeness", 45)
            j_cur = int(self.state.data.get("jealousy", 0))
            prev_cd = int(self.state.data.get("cooldown_stage", 0))

            self.state.data["energy"] = _clamp_int(e_cur + ed, 5, 100, 75)
            new_c = _clamp_int(c_cur + cd, 0, 100, 45)
            self.state.data["closeness"] = new_c
            new_j = _clamp_int(j_cur + jd, 0, 100, 0)
            self.state.data["jealousy"] = new_j

            if new_j >= 55 and self.state.data["mood"] not in {
                "jealous", "annoyed", "angry"
            }:
                self.state.data["mood"] = "jealous"
            elif new_j < 25 and self.state.data["mood"] == "jealous":
                self.state.data["mood"] = "pouty" if prev_cd >= 2 else "warm"

            chosen = str(self.state.data.get("mood", prev_mood))
            if chosen in {"angry", "jealous"}:
                new_cd = 2
            elif chosen in {"annoyed", "pouty"}:
                new_cd = (
                    max(1, prev_cd - 1)
                    if prev_mood in {"angry", "jealous"}
                    else 1
                )
            elif prev_cd >= 2 and chosen in {
                "warm", "playful", "flustered", "obsessed"
            }:
                chosen = "pouty" if new_j >= 20 else "chill"
                self.state.data["mood"] = chosen
                new_cd = 1
            elif prev_cd == 1 and chosen in {
                "warm", "playful", "flustered", "obsessed"
            }:
                new_cd = 0
            else:
                new_cd = max(0, prev_cd - 1)

            self.state.data["cooldown_stage"] = new_cd
            mood_after = str(self.state.data.get("mood", ""))

            if mood_after == "sleepy" or now.hour >= 23 or now.hour < 5:
                cur_drow = _clamp_int(
                    self.state.data.get("drowsiness", 0), 0, 100, 0
                )
                step_d = 6 if mood_after == "sleepy" else 3
                new_drow = _clamp_int(cur_drow + step_d, 0, 100, cur_drow)
                self.state.data["drowsiness"] = new_drow
                if (
                    new_drow >= 92
                    and mood_after == "sleepy"
                    and new_j < 25
                    and (now.hour >= 23 or now.hour < 5)
                ):
                    self.state.data["is_asleep"] = True
                    self.state.data["fell_asleep_at"] = now.isoformat(
                        timespec="seconds"
                    )

            thought = str(res.get("inner_thought", "")).strip()
            if thought:
                self.state.data["mood_note"] = thought[:160]

            if res.get("fulfilled_today") is True:
                self.state.data["deferred_promises"] = [
                    x for x in self.state.data.get("deferred_promises", [])
                    if x.get("due_date", "") > today
                ]
            d_obj = _clean_extracted(res.get("deferred_obj"), min_len=4)
            cur_p = self.state.data.setdefault("deferred_promises", [])
            if d_obj and mood_after in {
                "sleepy", "pouty", "annoyed", "jealous", "angry"
            } and len(cur_p) < 3:
                cur_p.append({
                    "what": d_obj[:100],
                    "due_date": tmrw,
                    "created_at": now.isoformat(timespec="seconds"),
                })
        self.state.save()
        self._trace_mood_decision(
            source="chat",
            status="ok",
            mood_before=prev_mood,
            qwen_mood=res.get("mood"),
            mood_after=mood_after,
            cooldown_stage=new_cd,
            jealousy_before=j_cur,
            jealousy_delta=jd,
            jealousy_after=new_j,
        )
        return new_c, new_j, mood_after, j_cur, jd

    def _subconscious_tick_async(
        self,
        user_text: str,
        reply: str,
        turn_no: int,
        web_entry: Optional[Dict[str, Any]] = None,
    ) -> None:
        now = datetime.now()
        with self.state._lock:
            self.state.data["last_interaction_at"] = now.isoformat(
                timespec="seconds"
            )
            prev_mood = self.state.data.get("mood", "playful")
            prev_closeness = int(self.state.data.get("closeness", 45))
            prev_jealousy = int(self.state.data.get("jealousy", 0))
            prev_wait = str(self.state.data.get("wait_mode", "ngilang"))
        self.state.save()

        substantive = len(re.findall(r"[a-zA-Z0-9]+", user_text)) >= 8

        def _worker() -> None:
            with self._sub_lock:
                unlocked = (
                    self.memory.get_unlocked_secrets(prev_closeness, limit=1)
                    if substantive
                    else []
                )
                sec_hint = ""
                if unlocked:
                    pairs = [
                        f"{s['title']} ({s['content'][:65]})"
                        for s in unlocked
                    ]
                    sec_hint = "Rahasia kandidat: " + " | ".join(pairs)

                with self.state._lock:
                    prev_reason = str(
                        self.state.data.get("wait_reason", "")
                    ).strip()
                    prev_cd = int(self.state.data.get("cooldown_stage", 0))
                prev_ctx = "\n".join(
                    f"{'Dia' if m['role'] == 'user' else 'Yumina Shina'}: "
                    f"{' '.join(str(m['content']).split())[:160]}"
                    for m in self.history[-6:-2]
                )
                active_threads = self.state.list_open_threads(now)
                thread_hint = (
                    "Thread menggantung aktif: "
                    + " | ".join(
                        f"{t['topic']} ({t['detail'][:50]})"
                        for t in active_threads
                    )
                    if active_threads and substantive
                    else ""
                )
                prompt_lines = [
                    "Kamu adalah alam bawah sadar Yumina Shina "
                    "(istri Sonatha; dipanggil Yum, Yumina, Shina, Shin, "
                    "Mina, Hina, ayang, yang, sayang — semua itu namamu "
                    "sendiri, BUKAN cewek/AI lain!).",
                    f"Mood sebelumnya: {prev_mood} | Cooldown tahap: {prev_cd} | "
                    f"Cemburu/Curiga: {prev_jealousy}/100 | "
                    f"Mode tunggu awal: {prev_wait}"
                    + (f" ({prev_reason})" if prev_reason else ""),
                    sec_hint,
                    thread_hint,
                    ("Chat sebelumnya:\n" + prev_ctx) if prev_ctx else "",
                    f"Dia berkata: {user_text[:700]}",
                    f"Yumina Shina menjawab: {reply[:260]}",
                    "Analisis ke JSON datar (isi string kosong \"\" jika tidak ada):",
                    "- mood: satu dr playful,warm,chill,flustered,obsessed,"
                    "sad,pouty,annoyed,jealous,angry,sleepy "
                    "(obsessed=Topeng 2 manis-posesif & agak freaky saat "
                    "momen intim berdua, larut malam romantis, rindu berat, "
                    "atau dipancing manja obsesif—BUKAN saat kerja atau marah; "
                    "flustered=polos salting digombalin; warm=empati tulus "
                    "saat dia curhat sedih/kecewa; sad=sepi hampa; "
                    "jealous/angry=Topeng 2 dingin-posesif HANYA jika ada "
                    "orang ketiga/bohong nyata, jangan langsung hilang kalau "
                    "dia belum jelasin!).",
                    "- wait_mode: satu dr ngilang, pamit_sibuk, "
                    "pamit_tidur (pilih pamit_sibuk HANYA jika Dia pamit "
                    "atau menjelaskan SEDANG/MAU sibuk kerja/ngoding/nugas/"
                    "mandi/makan sekarang—BUKAN cerita masa lalu seperti "
                    "'tadi malam/kemarin ngerjain tugas'; "
                    "pamit_tidur jika Dia pamit mau tidur; selain itu "
                    "pilih ngilang). Jika mode tunggu awal sudah "
                    "pamit_sibuk, PERTAHANKAN: chat pendek atau keluhan "
                    "capek/pusing BUKAN tanda urusannya selesai",
                    "- wait_reason: alasan sibuk singkat (2-4 kata) "
                    "jika pamit_sibuk, selain itu kosong",
                    "- urusan_selesai: true HANYA jika Dia jelas bilang "
                    "urusannya sudah kelar / sudah balik santai, "
                    "selain itu false",
                    "- energy_delta: angka -6 sampai 4",
                    "- closeness_delta: angka -3 sampai 3",
                    "- jealousy_delta: angka -25 sampai 40 "
                    "(naik +20..+40 HANYA jika dia bahas cewek/AI lain "
                    "atau jelas bohong; chat pendek/capek/sibuk BUKAN "
                    "alasan, isi 0 atau negatif; turun -10..-25 jika dia "
                    "jujur jelasin & nenangin kamu)",
                    "- fulfilled_today: true jika janji ditepati, selain itu false",
                    "- deferred_obj: objek gambar jika menolak gambar krn ngantuk/dingin, selain itu kosong \"\"",
                    "- world_activity_shared: true hanya jika balasan "
                    "Yumina Shina benar-benar menceritakan agenda hari ini; "
                    "selain itu false",
                ]
                if substantive:
                    prompt_lines.extend([
                        "- shared_secret: kode title rahasia kandidat HANYA "
                        "jika balasan Yumina Shina jelas membocorkannya, atau kosong \"\"",
                        "- new_secret_title: kode snake_case singkat jika "
                        "muncul rahasia/perasaan terpendam baru, atau kosong \"\"",
                        "- new_secret_content: 1 kalimat rahasia baru "
                        "('Aku...') jika ada, atau kosong \"\"",
                        "- user_fact: HANYA fakta nyata stabil tentang 'Dia' yg "
                        "eksplisit diucapkannya (pekerjaan, kebiasaan tetap, kesukaan)—"
                        "JANGAN catat ucapan Yumina Shina sendiri, kondisi sesaat, "
                        "atau dugaan/cemburu. Kosong \"\" jika tidak ada.",
                        "- fact_confidence: 'confirmed' jika fakta nyata eksplisit, "
                        "atau 'assumption' jika hanya tebakan/impression/emosi sesaat",
                        "- mem_topic: topik singkat (2-4 kata) jika 'Dia' "
                        "berbagi cerita/momen bermakna, atau kosong \"\"",
                        "- mem_content: 1 kalimat jelas ttg cerita 'Dia' "
                        "(bukan ucapan Yumina Shina!), atau kosong \"\"",
                        "- mem_importance: angka 4 sampai 10",
                        "- open_thread_topic: topik singkat (2-4 kata) jika 'Dia' "
                        "punya urusan/rencana/masalah menggantung untuk ditanyakan "
                        "besok (misal proyek error, besok ujian/pergi), atau kosong \"\"",
                        "- open_thread_detail: 1 kalimat ringkas apa yg dia hadapi/rencanakan, "
                        "atau kosong \"\"",
                        "- resolved_thread: nama topik thread aktif yg baru saja selesai "
                        "diceritakan kelanjutannya oleh 'Dia', atau kosong \"\"",
                        "- inner_thought: 1 kalimat jujur isi hati Yumina Shina",
                    ])
                if web_entry and web_entry.get("summary"):
                    prompt_lines.extend([
                        f"Bacaan internet barusan ({web_entry.get('query', '')}): "
                        f"{web_entry['summary'][:450]}",
                        "- web_mem_topic: topik singkat (2-4 kata) jika bacaan "
                        "internet tadi punya info penting untuk diingat jangka "
                        "panjang (ilmu, fakta teknis, kabar penting, atau minat "
                        "kalian), atau kosong \"\"",
                        "- web_mem_fact: 1 kalimat ringkasan inti terpenting dari "
                        "bacaan internet tersebut (bukan HTML/link mentah), "
                        "atau kosong \"\"",
                        "- web_mem_importance: angka 4 sampai 9",
                    ])
                prompt = "\n".join(prompt_lines)
                max_tok = (295 if substantive else 140) + (
                    75 if web_entry else 0
                )
                res = self.llm.chat_json(
                    [{"role": "user", "content": prompt}],
                    {"num_predict": max_tok},
                )
                if not res:
                    self._trace_mood_decision(
                        source="chat", status="no_result", mood_before=prev_mood
                    )
                    return
                if res.get("world_activity_shared") is True:
                    mark_current_activity_shared(now)

                new_c, _new_j, _mood_after, _jc, _jd = (
                    self._apply_subconscious_state_update(
                        res, prev_mood, prev_wait, prev_reason, now
                    )
                )
                if web_entry:
                    wm_t = _clean_extracted(res.get("web_mem_topic"), min_len=3)
                    wm_f = _clean_extracted(res.get("web_mem_fact"), min_len=12)
                    if wm_t and wm_f:
                        self._save_web_discovery(
                            wm_t,
                            wm_f,
                            source_url=str(web_entry.get("url", "")),
                            importance=_safe_int(
                                res.get("web_mem_importance"), 6
                            ),
                        )
                if not substantive:
                    return

                thought = _clean_extracted(res.get("inner_thought"), min_len=6)
                sh_sec = _clean_extracted(res.get("shared_secret"), min_len=2)
                valid_titles = {s["title"].lower() for s in unlocked}
                if sh_sec.lower() in valid_titles:
                    self.memory.mark_secret_shared(sh_sec)

                ns_t = _clean_extracted(res.get("new_secret_title"), min_len=3)
                ns_c = _clean_extracted(res.get("new_secret_content"), min_len=12)
                if ns_t and ns_c:
                    self.memory.add_secret(
                        ns_t, ns_c, min_trust=min(90, new_c + 10)
                    )

                u_fact = _clean_extracted(res.get("user_fact"), min_len=10)
                f_conf = str(res.get("fact_confidence", "")).strip().lower()
                emotional_cloud = (
                    prev_mood in {"jealous", "angry", "obsessed"}
                    or _mood_after in {"jealous", "angry"}
                    or _new_j >= 40
                    or _jd > 0
                )
                if u_fact:
                    if f_conf == "confirmed" and not emotional_cloud:
                        self.memory.merge_profile_note(
                            "user_summary", u_fact
                        )
                    elif not emotional_cloud:
                        self.memory.add_memory("kesan sementara", u_fact, 3)
                mt = _clean_extracted(res.get("mem_topic"), min_len=3)
                mc = _clean_extracted(res.get("mem_content"), min_len=10)
                if mt and mc:
                    imp = _safe_int(res.get("mem_importance"), 6)
                    self.memory.add_memory(mt, mc, imp)

                res_t = _clean_extracted(res.get("resolved_thread"), min_len=3)
                if res_t:
                    self.state.resolve_open_thread(res_t)
                ot_t = _clean_extracted(res.get("open_thread_topic"), min_len=3)
                ot_d = _clean_extracted(res.get("open_thread_detail"), min_len=8)
                if ot_t and ot_d:
                    self.state.upsert_open_thread(ot_t, ot_d, now=now)

                if thought and (
                    turn_no == 1 or turn_no % 3 == 0 or bool(mc)
                ):
                    u_flat = " ".join(user_text.split())[:90]
                    r_flat = " ".join(reply.split())[:90]
                    ringkas = f"Dia: {u_flat} | Yumina Shina: {r_flat}"
                    self.memory.add_diary_entry(ringkas, thought)

        self._spawn_bg(_worker)

    def chat_stream(
        self,
        user_text: str,
        on_status: Optional[Callable[[str], None]] = None,
        attachments: Optional[List[str]] = None,
    ) -> Generator[str, None, None]:
        self.idle_streak = 0
        self.last_artwork_path = None
        self.last_artwork_id = None
        self.last_artwork_title = ""

        att = (
            prepare_attachments(attachments)
            if attachments
            else {
                "images_b64": [],
                "image_names": [],
                "image_paths": [],
                "doc_blocks": [],
                "doc_names": [],
                "warnings": [],
            }
        )
        clean_text = user_text.strip()
        att_tags = [f"[📷 {n}]" for n in att["image_names"]] + [
            f"[📄 {n}]" for n in att["doc_names"]
        ]
        stored_user_text = (
            (" ".join(att_tags) + ("\n" + clean_text if clean_text else "")).strip()
            if att_tags
            else clean_text
        )
        if not stored_user_text:
            return
        att_meta = (
            {
                "images": att["image_names"],
                "documents": att["doc_names"],
            }
            if att_tags
            else None
        )

        self.state.sync_sleep_cycle()
        if self.state.is_asleep():
            mumble = random.choice(_SLEEP_MUMBLES)
            self.last_bubble_delay_range = (0.55, 0.85)
            yield mumble
            badge = self.get_badge()
            self._turn_count += 1
            self.history.append({"role": "user", "content": stored_user_text})
            self.history.append({"role": "assistant", "content": mumble})
            if len(self.history) > HISTORY_LIMIT * 2:
                self.history = self.history[-HISTORY_LIMIT:]
            ctx_snap = self._build_context_snapshot(
                daily_world=get_daily_world(),
                mem_block="",
                extra_cue=(
                    "Ketiduran pulas larut malam; hanya bergumam tidur singkat."
                ),
                attachments_meta=att_meta,
            )
            self.memory.append_message(
                self.current_session_id,
                "user",
                stored_user_text,
                source="chat",
            )
            self.memory.append_message(
                self.current_session_id,
                "assistant",
                mumble,
                badge=badge,
                source="chat",
                context_snapshot=ctx_snap,
            )
            with self.state._lock:
                self.state.data["last_interaction_at"] = (
                    datetime.now().isoformat(timespec="seconds")
                )
            self.state.save()
            return

        with self.state._lock:
            current_wm = self.state.data.get("wait_mode", "ngilang")
            if current_wm != "pamit_sibuk":
                self.state.data["wait_mode"] = "ngilang"
                self.state.data["wait_reason"] = ""
            if (
                self.state.data.get("mood") == "sleepy"
                and len(clean_text.split()) >= 6
            ):
                self.state.data["mood"] = "warm"
                self.state.data["mood_note"] = (
                    "Terjaga buat dengerin obrolanmu dengan serius."
                )

            closeness = int(self.state.data.get("closeness", 45))
        self.state.save()

        mem_query = clean_text or " ".join(att["image_names"] + att["doc_names"])
        mem_block = self.memory.build_memory_context(
            mem_query, closeness
        )
        daily_world = get_daily_world()
        had_morning_greet = self.state.has_morning_greeting()
        art_note = self._maybe_autonomous_art(
            clean_text,
            on_status=on_status,
            had_morning_greet=had_morning_greet,
            has_attachments=bool(att_tags),
        )
        web_entry = self._maybe_web_research(
            clean_text, has_attachments=bool(att_tags)
        )
        web_note = ""
        if web_entry and web_entry.get("summary"):
            web_note = (
                "\n[Info internet yang barusan kamu baca sendiri "
                f"({web_entry.get('query', '')}): {web_entry['summary'][:650]}]\n"
                "(Pakai seperlunya secara natural pakai bahasamu sendiri, "
                "jangan tempel mentah teks artikel atau ngarang di luar fakta ini.)"
            )
        ctx_snap = self._build_context_snapshot(
            daily_world=daily_world,
            mem_block=mem_block,
            extra_cue=art_note + web_note,
            attachments_meta=att_meta,
        )
        sys_prompt = build_system_prompt(
            self.state, mem_block, daily_world=daily_world
        )
        sys_prompt += art_note + web_note

        if had_morning_greet:
            sys_prompt += (
                "\n[Konteks pagi: baru bangun tidur, selipin sapaan pagi "
                "singkat yang manis dan nyambung sama pesannya.]"
            )
        if att["images_b64"]:
            sys_prompt += (
                "\n[LAMPIRAN VISUAL: Suamimu melampirkan gambar/foto. Lihat detail "
                "gambar tersebut langsung dan komentari dengan natural sesuai "
                "kepribadianmu.]"
            )
        if att["doc_blocks"]:
            sys_prompt += (
                "\n[LAMPIRAN FILE: Suamimu melampirkan isi teks file di bawah. "
                "Baca isinya dengan cermat dan tanggapi intinya secara hangat & jelas.]"
            )

        turn_content = clean_text
        if not turn_content:
            if att["images_b64"] and att["doc_blocks"]:
                turn_content = "Lihat gambar dan baca file yang aku kirim ini ya."
            elif att["images_b64"]:
                turn_content = "Lihat gambar/foto yang aku kirim ini ya."
            else:
                turn_content = "Tolong baca file yang aku kirim ini ya."
        if att["doc_blocks"]:
            turn_content = turn_content + "\n\n" + "\n\n".join(att["doc_blocks"])

        user_msg: Dict[str, Any] = {"role": "user", "content": turn_content}
        if att["images_b64"]:
            user_msg["images"] = att["images_b64"]

        msgs: List[Dict[str, Any]] = [{"role": "system", "content": sys_prompt}]
        msgs.extend(self.history[-HISTORY_LIMIT:])
        msgs.append(user_msg)

        with self.state._lock:
            cur_mood = str(self.state.data.get("mood", "playful"))
        max_b, gran, delay_rng = _pick_bubble_plan(cur_mood)
        self.last_bubble_delay_range = delay_rng

        parts: List[str] = []
        raw_stream = self.llm.chat_stream(msgs)
        for token in _shape_bubble_stream(raw_stream, max_b, gran):
            parts.append(token)
            yield token

        reply = "".join(parts).strip()
        if reply:
            badge = self.get_badge()
            self._turn_count += 1
            self.history.append({"role": "user", "content": stored_user_text})
            self.history.append({"role": "assistant", "content": reply})
            if len(self.history) > HISTORY_LIMIT * 2:
                self.history = self.history[-HISTORY_LIMIT:]

            self.memory.append_message(
                self.current_session_id,
                "user",
                stored_user_text,
                source="chat",
            )
            self.memory.append_message(
                self.current_session_id,
                "assistant",
                reply,
                badge=badge,
                artwork_id=self.last_artwork_id,
                source="chat",
                context_snapshot=ctx_snap,
            )
            self._subconscious_tick_async(
                stored_user_text, reply, self._turn_count, web_entry=web_entry
            )
            if had_morning_greet:
                self.state.mark_morning_greeted()

    def shutdown(self, timeout: float = 15.0, reflect: bool = True) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        if reflect:
            self.archive_current_session_async()
        for t in list(self._bg_threads):
            if t.is_alive():
                t.join(timeout=timeout)
        self.state.flush_background(timeout=min(timeout, 5.0))
        self.state.save()
