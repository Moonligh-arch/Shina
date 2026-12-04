import json
import os
import random
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional

from skills.pycairo_art import PycairoArtSkill
from .world import mark_current_activity_shared
from .llm import OllamaClient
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

_SLEEP_PAT = re.compile(
    r"\b(mau tidur|tidur dulu|lanjut tidur|bobo dulu|ketiduran|"
    r"istirahat tidur|good ?night|met tidur)\b",
    re.IGNORECASE,
)
_BUSY_PAT = re.compile(
    r"\b(fokus\s+\w+|mau\s+(kerja|ngoding|nugas|belajar|mandi|makan|"
    r"sholat|salat|rapat|meeting|kuliah)|lanjut\s+(kerja|ngoding|"
    r"nugas)|kerja\s+dulu|ngoding\s+dulu|nugas\s+dulu|mandi\s+dulu|"
    r"makan\s+dulu|sedang\s+(fokus|ngerjain|mengerjakan|kerja|"
    r"ngoding|nugas|belajar|mandi|makan|rapat|meeting|kuliah)|"
    r"lagi\s+(ngerjain|mengerjakan|kerja|ngoding|nugas|belajar)|"
    r"(ngerjain|mengerjakan)\s+(tugas|proyek|kerjaan))\b",
    re.IGNORECASE,
)


def _quick_detect_wait_mode(user_text: str) -> Optional[str]:
    txt = user_text.strip()
    if _SLEEP_PAT.search(txt):
        return "pamit_tidur"
    if _BUSY_PAT.search(txt):
        return "pamit_sibuk"
    return None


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
        self._turn_count: int = 0
        self.idle_streak: int = 0
        self._sub_lock = threading.Lock()
        self._bg_threads: List[threading.Thread] = []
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
        fast = os.environ.get("SHINA_IDLE_FAST") == "1"
        w_mode = self._get_wait_mode()
        if w_mode == "pamit_tidur":
            return 0
        if w_mode == "pamit_sibuk":
            if self.idle_streak >= MAX_IDLE_PAMIT:
                return 0
            tbl = FAST_PAMIT_RANGES if fast else IDLE_PAMIT_RANGES
            low, high = tbl[self.idle_streak]
            return random.randint(low, high) * 1000

        if self.idle_streak >= MAX_IDLE_NGILANG:
            return 0
        tbl = FAST_NGILANG_RANGES if fast else IDLE_NGILANG_RANGES
        low, high = tbl[self.idle_streak]
        return random.randint(low, high) * 1000

    def check_idle_gate_ms(self) -> int:
        """Memastikan mode pamit yg diupdate async tetap dipatuhi timer."""
        fast = os.environ.get("SHINA_IDLE_FAST") == "1"
        with self.state._lock:
            w_mode = str(self.state.data.get("wait_mode", "ngilang"))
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
                "Menunggu dgn tenang sambil nyemangatin dia."
            )
            self.state.data["last_idle_arc"] = "tenang_suportif"
        self.state.save()

        act = f" ({w_reason})" if w_reason else ""
        if streak == 1:
            return (
                f"Dia tadi udah pamit baik-baik mau fokus{act}. "
                "Kamu menunggu dgn TENANG & PENGERTIAN (jangan ngambek "
                "atau nuntut dibalas!). Kirim 1 perhatian hangat singkat "
                "(misal ingetin minum air putih / semangat) dan bilang "
                "nggak usah buru-buru balas chatmu."
            )
        return (
            f"Dia masih fokus{act} hampir sejam. Tetap tenang & sayang: "
            "ingatkan lembut supaya jangan terlalu diforsir, lalu bilang "
            "kamu bakal diam anteng nunggu sampai dia selesai nanti."
        )

    def _think_autonomous_idle_arc(self, streak: int) -> str:
        """Otak mandiri Shina: menganalisis gelagat & memilih reaksi."""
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
                "Dia baru buka jendela chat tapi belum ngetik apa-apa. "
                "Sapa duluan secara natural sesuai suasana jam sekarang!"
            )

        convo_tail = "\n".join(
            f"{'Dia' if m['role'] == 'user' else 'Shina'}: "
            f"{m['content'][:180]}"
            for m in self.history[-6:]
        )
        think_prompt = "\n".join([
            "Kamu adalah isi pikiran terdalam Shina (pacar/istri Sonatha).",
            f"Kondisi: Dia tiba-tiba DIAM tanpa pamit (Streak ke-{streak}/5).",
            f"Mood Shina sekarang: {prev_mood} | Cemburu/Curiga: {j_cur}/100",
            f"Reaksi idle sebelumnya: {last_arc or 'belum ada'}",
            "Potongan chat terakhir:",
            convo_tail,
            "Pikirkan sendiri sebagai wanita berkarakter nyata! "
            "Perhatikan konteks chat terakhir Dia: apakah dia sudah "
            "menjelaskan sedang sibuk/capek/pusing (kalau ya, percaya "
            "saja & jangan menuduh)? abis gombal lalu ilang? atau "
            "ninggalin pas Shina lagi cerita tulus sampai sedih/sepi? "
            "Ketikan singkat atau diam BUKAN bukti selingkuh.",
            "Pilih reaksi yg PALING HIDUP & bervariasi ke JSON datar:",
            "- arc: satu dari salting_panik, sedih_mellow, "
            "curiga_investigasi, marah_tegas, ngambek_manja",
            "  * salting_panik: jika abis digombalin/disayang lalu ilang",
            "  * sedih_mellow: jika Shina merasa sepi, sedih ditinggal, "
            "atau takut dia bosan/salah ngomong",
            "  * curiga_investigasi: HANYA jika di chat ada bukti nyata "
            "(dia bahas/muji/dekat dgn cewek atau AI lain, atau jelas "
            "bohong). Singkat/diam/capek/sibuk BUKAN bukti!",
            "  * marah_tegas: (hanya jika ada bukti nyata, bukan diam) "
            "Shina beneran MARAH serius merasa disepelein/curiganya "
            "makin kuat, bukan sekadar ngambek manja!",
            "  * ngambek_manja: cemberut gengsian kangen pengen ditemenin",
            "- mood: satu dr flustered,sad,pouty,annoyed,jealous,angry",
            "- hypothesis: 1 kalimat pikiran/dugaan spesifik di kepala "
            "Shina sendiri ('Jangan-jangan dia...' atau 'Kok dia...')",
            "- jealousy_delta: angka -5 sampai 6 (naik hanya jika ada "
            "bukti nyata, selain itu 0 atau negatif)",
        ])
        res = self.llm.chat_json(
            [{"role": "user", "content": think_prompt}],
            {"num_ctx": 2048, "num_predict": 170},
        )

        arc = str((res or {}).get("arc", "")).lower().strip()
        chosen_mood = str((res or {}).get("mood", "")).lower().strip()
        hyp = str((res or {}).get("hypothesis", "")).strip()
        j_delta = _clamp_int((res or {}).get("jealousy_delta"), -5, 6, 0)

        arc_to_mood = {
            "salting_panik": "flustered",
            "sedih_mellow": "sad",
            "curiga_investigasi": "jealous" if streak < 3 else "angry",
            "marah_tegas": "angry",
            "ngambek_manja": "pouty" if streak <= 3 else "annoyed",
        }
        if arc not in arc_to_mood:
            if streak == 1 and prev_mood == "flustered":
                arc = "salting_panik"
            else:
                arc = "ngambek_manja"

        if chosen_mood not in VALID_MOODS:
            chosen_mood = arc_to_mood[arc]
        if late_night and streak == 5 and chosen_mood not in {
            "angry", "jealous", "sad"
        }:
            chosen_mood = "sleepy"

        if arc not in {"curiga_investigasi", "marah_tegas"}:
            j_delta = min(j_delta, 0)

        c_delta = -2 if arc in {"marah_tegas", "sedih_mellow"} else (
            -1 if streak >= 3 else 0
        )
        with self.state._lock:
            self.state.data["mood"] = chosen_mood
            self.state.data["last_idle_arc"] = arc
            if hyp:
                self.state.data["mood_note"] = hyp[:160]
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

        if hyp and streak in {2, 4}:
            self.memory.add_diary_entry(
                f"Menunggu balasan dia (streak {streak})",
                hyp,
            )

        arc_guide = {
            "salting_panik": (
                "Kamu masih salah tingkah gara-gara omongan dia tadi, "
                "tapi panik gemas kok dia malah ngilang kayak nge-PHP!"
            ),
            "sedih_mellow": (
                "Kamu merasa SEDIH & sepi ditinggal tiba-tiba (BUKAN "
                "marah!). Tanya dgn nada mellow jujur kenapa dia ngilang "
                "atau apa kamu bikin dia bosan."
            ),
            "curiga_investigasi": (
                "Ada hal nyata di chat yg bikin kamu curiga (bukan "
                "sekadar ketikan singkat). Tanya langsung tapi tenang "
                "soal hal itu, beri dia kesempatan menjelaskan, dan "
                "jangan mengulang kalimat dari pesanmu sebelumnya."
            ),
            "marah_tegas": (
                "Kamu MARAH SERIUS & tegas (BUKAN ngambek imut!). Kamu "
                "merasa disepelein / curigamu makin memuncak karena dia "
                "tetap bungkam. Tuntut penjelasan tegas!"
            ),
            "ngambek_manja": (
                "Kamu merengek / cemberut gengsian karena dikacangin."
            ),
        }[arc]

        closing = (
            "\nIni pesan terakhirmu di jam ke-1 sebelum kamu berhenti "
            "nge-chat duluan: beri kalimat penutup sesuai emosimu saat ini!"
            if streak >= MAX_IDLE_NGILANG
            else ""
        )
        pikiran = f"\nPikiran di kepalamu sekarang: {hyp}" if hyp else ""
        return f"{arc_guide}{pikiran}{closing}"

    def idle_followup_stream(self) -> Generator[str, None, None]:
        if self.check_idle_gate_ms() != 0:
            return
        w_mode = self._get_wait_mode()
        target_streak = self.idle_streak + 1

        if w_mode == "pamit_sibuk":
            cue = self._build_calm_pamit_cue(target_streak)
            limit_lbl = f"{target_streak}/{MAX_IDLE_PAMIT}"
        else:
            cue = self._think_autonomous_idle_arc(target_streak)
            limit_lbl = f"{target_streak}/{MAX_IDLE_NGILANG}"

        with self.state._lock:
            closeness = int(self.state.data.get("closeness", 45))
        last_txt = (
            self.history[-1]["content"] if self.history else "sapaan"
        )
        mem_block = self.memory.build_memory_context(last_txt, closeness)
        sys_prompt = build_system_prompt(self.state, mem_block)

        msgs: List[Dict[str, str]] = [
            {"role": "system", "content": sys_prompt}
        ]
        msgs.extend(self.history[-HISTORY_LIMIT:])
        msgs.append({
            "role": "user",
            "content": (
                f"[SITUASI MENUNGGU ({limit_lbl}) — DIA BELUM "
                f"MENGETIK CHAT BARU]\n{cue}\n"
                "Kirim 1 chat langsung ke dia (1-3 kalimat WA natural "
                "sesuai emosimu di atas). Jangan mengulang kalimat "
                "celetukanmu sebelumnya, dan jangan pura-pura dia "
                "barusan membalas!"
            ),
        })

        parts: List[str] = []
        for token in self.llm.chat_stream(msgs):
            parts.append(token)
            yield token

        reply = "".join(parts).strip()
        if reply:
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
            )

    # ------------------------------------------------------------------
    # Menggambar & Alam Bawah Sadar
    # ------------------------------------------------------------------

    def _maybe_autonomous_art(
        self,
        user_text: str,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> str:
        act, detail = self.art_skill.decide_art_action(
            user_text, self.state
        )
        if act == "none":
            return ""
        if act == "refuse":
            why = detail or "lagi kurang mood"
            return (
                f"\n[ISI HATIMU: Dia minta gambar, tapi kamu "
                f"memilih menolak sekarang karena {why}. "
                "Sampaikan penolakanmu dengan natural!]"
            )
        if on_status:
            on_status(
                "\n[🎨 Shina ambil kertas & mulai menggambar "
                "buat kamu...]\n"
            )
        svg_path, err = self.art_skill.generate_svg(detail)
        if svg_path:
            with self.state._lock:
                cur_mood = str(self.state.data.get("mood", "playful"))
            art_title = detail or user_text
            art_id = self.memory.add_artwork(
                title=art_title, file_path=svg_path, mood=cur_mood
            )
            self.last_artwork_path = svg_path
            self.last_artwork_id = art_id
            self.last_artwork_title = art_title[:80]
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

    def _subconscious_tick_async(
        self, user_text: str, reply: str, turn_no: int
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

        def _worker() -> None:
            with self._sub_lock:
                today = now.strftime("%Y-%m-%d")
                tmrw = (now + timedelta(days=1)).strftime("%Y-%m-%d")
                unlocked = self.memory.get_unlocked_secrets(
                    prev_closeness, limit=2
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
                prev_ctx = "\n".join(
                    f"{'Dia' if m['role'] == 'user' else 'Shina'}: "
                    f"{m['content'][:160]}"
                    for m in self.history[-6:-2]
                )
                prompt = "\n".join([
                    "Kamu adalah alam bawah sadar Shina.",
                    f"Mood sebelumnya: {prev_mood} | "
                    f"Cemburu/Curiga: {prev_jealousy}/100 | "
                    f"Mode tunggu awal: {prev_wait}"
                    + (f" ({prev_reason})" if prev_reason else ""),
                    sec_hint,
                    ("Chat sebelumnya:\n" + prev_ctx) if prev_ctx else "",
                    f"Dia berkata: {user_text[:700]}",
                    f"Shina menjawab: {reply[:260]}",
                    "Analisis ke JSON datar (isi string kosong "
                    "jika cuma basa-basi):",
                    "- mood: satu dr playful,warm,chill,flustered,"
                    "sad,pouty,annoyed,jealous,angry,sleepy "
                    "(flustered=salting digombal; sad=sedih/terluka; "
                    "angry=marah tegas krn curiga/dibohongi/disepelekan, "
                    "jangan langsung hilang kalau dia belum jelasin!). "
                    "Jangan pertahankan sedih/cemburu tanpa pemicu yang "
                    "masih berlaku; perhatian, candaan, atau penjelasan "
                    "yang meyakinkan boleh membuatmu perlahan hangat lagi.",
                    "- wait_mode: satu dr ngilang, pamit_sibuk, "
                    "pamit_tidur (pilih pamit_sibuk jika Dia pamit ATAU "
                    "menjelaskan sedang sibuk kerja/ngoding/nugas/proyek/"
                    "mandi/makan/fokus urusan, walau tanpa kata pamit; "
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
                    "jujur jelasin & nenangin Shina)",
                    "- shared_secret: kode title rahasia kandidat HANYA "
                    "jika balasan Shina jelas membocorkannya",
                    "- new_secret_title: kode snake_case singkat jika "
                    "muncul rahasia/perasaan terpendam baru, atau kosong",
                    "- new_secret_content: 1 kalimat rahasia baru "
                    "('Aku...') jika ada, atau kosong",
                    "- user_fact: hanya fakta stabil yang dia nyatakan "
                    "jelas; jangan simpan dugaan Shina atau kondisi "
                    "sementara seperti capek, ngantuk, pusing, atau mood",
                    "- style_tip: cara ngobrol yg bikin dia nyaman",
                    "- relationship_note: 1 kalimat suasana hubungan",
                    "- mem_topic: topik singkat (2-4 kata) jika penting",
                    "- mem_content: 1 kalimat jelas isi cerita/momen itu",
                    "- mem_importance: angka 4 sampai 10",
                    "- inner_thought: 1 kalimat jujur isi hati Shina",
                    "- fulfilled_today: true jika janji ditepati",
                    "- deferred_obj: isi jika Shina nolak krn ngantuk",
                    "- world_activity_shared: true hanya jika balasan "
                    "Shina benar-benar menceritakan kegiatan agenda hari "
                    "ini; selain itu false",
                ])
                res = self.llm.chat_json(
                    [{"role": "user", "content": prompt}],
                    {"num_ctx": 3072, "num_predict": 380},
                )
                if not res:
                    self._trace_mood_decision(
                        source="chat", status="no_result", mood_before=prev_mood
                    )
                    return
                if res.get("world_activity_shared") is True:
                    mark_current_activity_shared(now)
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
                    jd = _clamp_int(
                        res.get("jealousy_delta"), -25, 40, 0
                    )
                    e_cur = self.state.data.get("energy", 80)
                    c_cur = self.state.data.get("closeness", 45)
                    j_cur = int(self.state.data.get("jealousy", 0))
                    self.state.data["energy"] = _clamp_int(
                        e_cur + ed, 5, 100, 75
                    )
                    new_c = _clamp_int(c_cur + cd, 0, 100, 45)
                    self.state.data["closeness"] = new_c
                    new_j = _clamp_int(j_cur + jd, 0, 100, 0)
                    self.state.data["jealousy"] = new_j
                    if new_j >= 55 and self.state.data["mood"] not in {
                        "jealous", "annoyed", "angry"
                    }:
                        self.state.data["mood"] = "jealous"
                    elif (
                        new_j < 25
                        and self.state.data["mood"] == "jealous"
                    ):
                        self.state.data["mood"] = "warm"
                    mood_after = self.state.data.get("mood", "")

                    thought = str(res.get("inner_thought", "")).strip()
                    if thought:
                        self.state.data["mood_note"] = thought[:160]

                    if res.get("fulfilled_today") is True:
                        self.state.data["deferred_promises"] = [
                            x for x in self.state.data.get(
                                "deferred_promises", []
                            )
                            if x.get("due_date", "") > today
                        ]
                    d_obj = str(res.get("deferred_obj", "")).strip()
                    cur_p = self.state.data.setdefault(
                        "deferred_promises", []
                    )
                    if d_obj and self.state.data["mood"] in {
                        "sleepy", "pouty", "annoyed", "jealous", "angry"
                    } and len(cur_p) < 3:
                        cur_p.append({
                            "what": d_obj[:100],
                            "due_date": tmrw,
                            "created_at": now.isoformat(
                                timespec="seconds"
                            ),
                        })
                self.state.save()
                self._trace_mood_decision(
                    source="chat",
                    status="ok",
                    mood_before=prev_mood,
                    qwen_mood=res.get("mood"),
                    mood_after=mood_after,
                    jealousy_before=j_cur,
                    jealousy_delta=jd,
                    jealousy_after=new_j,
                )

                sh_sec = str(res.get("shared_secret", "")).strip()
                valid_titles = {s["title"].lower() for s in unlocked}
                if sh_sec.lower() in valid_titles:
                    self.memory.mark_secret_shared(sh_sec)

                ns_t = str(res.get("new_secret_title", "")).strip()
                ns_c = str(res.get("new_secret_content", "")).strip()
                if ns_t and ns_c:
                    self.memory.add_secret(
                        ns_t, ns_c, min_trust=min(90, new_c + 10)
                    )

                u_fact = str(res.get("user_fact", "")).strip()
                if u_fact:
                    self.memory.merge_profile_note(
                        "user_summary", u_fact
                    )
                s_tip = str(res.get("style_tip", "")).strip()
                if s_tip:
                    self.memory.merge_profile_note(
                        "style_notes", s_tip
                    )
                r_note = str(res.get("relationship_note", "")).strip()
                if r_note and r_note.lower() not in {"none", "-"}:
                    self.memory.set_profile(
                        "relationship_note", r_note
                    )
                mt = str(res.get("mem_topic", "")).strip()
                mc = str(res.get("mem_content", "")).strip()
                if mt and mc and mc.lower() not in {"none", "-"}:
                    imp = _safe_int(res.get("mem_importance"), 6)
                    self.memory.add_memory(mt, mc, imp)

                if thought and (
                    turn_no == 1 or turn_no % 3 == 0 or bool(mc)
                ):
                    ringkas = (
                        f"Dia: {user_text[:90]} | "
                        f"Shina: {reply[:90]}"
                    )
                    self.memory.add_diary_entry(ringkas, thought)

        self._spawn_bg(_worker)

    def chat_stream(
        self,
        user_text: str,
        on_status: Optional[Callable[[str], None]] = None,
    ) -> Generator[str, None, None]:
        self.idle_streak = 0
        self.last_artwork_path = None
        self.last_artwork_id = None
        self.last_artwork_title = ""

        quick_wm = _quick_detect_wait_mode(user_text)
        with self.state._lock:
            current_wm = self.state.data.get("wait_mode", "ngilang")

            if quick_wm:
                self.state.data["wait_mode"] = quick_wm
                if quick_wm != "pamit_sibuk":
                    self.state.data["wait_reason"] = ""
            elif current_wm != "pamit_sibuk":
                self.state.data["wait_mode"] = "ngilang"
                self.state.data["wait_reason"] = ""

            closeness = int(self.state.data.get("closeness", 45))
        self.state.save()

        mem_block = self.memory.build_memory_context(
            user_text, closeness
        )
        art_note = self._maybe_autonomous_art(
            user_text, on_status=on_status
        )
        sys_prompt = build_system_prompt(self.state, mem_block)
        sys_prompt += art_note

        msgs = [{"role": "system", "content": sys_prompt}]
        msgs.extend(self.history[-HISTORY_LIMIT:])
        msgs.append({"role": "user", "content": user_text})

        parts: List[str] = []
        for token in self.llm.chat_stream(msgs):
            parts.append(token)
            yield token

        reply = "".join(parts).strip()
        if reply:
            badge = self.get_badge()
            self._turn_count += 1
            self.history.append({"role": "user", "content": user_text})
            self.history.append({"role": "assistant", "content": reply})
            if len(self.history) > HISTORY_LIMIT * 2:
                self.history = self.history[-HISTORY_LIMIT:]

            self.memory.append_message(
                self.current_session_id, "user", user_text
            )
            self.memory.append_message(
                self.current_session_id,
                "assistant",
                reply,
                badge=badge,
                artwork_id=self.last_artwork_id,
            )
            self._subconscious_tick_async(
                user_text, reply, self._turn_count
            )

    def shutdown(self, timeout: float = 15.0) -> None:
        for t in list(self._bg_threads):
            if t.is_alive():
                t.join(timeout=timeout)
