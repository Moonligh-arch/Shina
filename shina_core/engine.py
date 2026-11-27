import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, Generator, List, Optional

from skills.pycairo_art import PycairoArtSkill

from .llm import OllamaClient
from .memory import MAX_SESSIONS, ShinaMemory, _safe_int
from .persona import build_system_prompt
from .state import VALID_MOODS, ShinaState, _clamp_int

HISTORY_LIMIT = 16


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

    def _load_session_into_ram(self, session_id: int) -> List[Dict[str, Any]]:
        rows = self.memory.get_session_messages(session_id, limit=60)
        self.history = [
            {"role": r["role"], "content": r["content"]}
            for r in rows[-HISTORY_LIMIT:]
        ]
        self._turn_count = sum(1 for r in rows if r["role"] == "assistant")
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
        return self._load_session_into_ram(self.current_session_id)

    def delete_session(self, session_id: int) -> List[Dict[str, Any]]:
        self.memory.delete_session(session_id)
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
        self.last_artwork_path = None
        self.last_artwork_id = None
        self.last_artwork_title = ""
        return self.current_session_id

    def list_artworks(self) -> List[Dict[str, Any]]:
        return self.memory.list_artworks()

    def delete_artwork(self, artwork_id: int) -> None:
        self.memory.delete_artwork(artwork_id, remove_file=True)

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
            prev_jealousy = int(self.state.data.get("jealousy", 0))
        self.state.save()

        def _worker() -> None:
            with self._sub_lock:
                today = now.strftime("%Y-%m-%d")
                tmrw = (now + timedelta(days=1)).strftime("%Y-%m-%d")
                prompt = "\n".join([
                    "Kamu adalah alam bawah sadar Shina.",
                    f"Mood sebelumnya: {prev_mood} | Level cemburu: {prev_jealousy}/100",
                    f"Dia berkata: {user_text[:260]}",
                    f"Shina menjawab: {reply[:260]}",
                    "Analisis ke JSON datar (isi string kosong "
                    "jika memang cuma sapaan basa-basi):",
                    "- mood: satu dr playful,warm,chill,pouty,"
                    "annoyed,jealous,sleepy",
                    "- energy_delta: angka -6 sampai 4",
                    "- closeness_delta: angka -2 sampai 2",
                    "- jealousy_delta: angka -25 sampai 40 "
                    "(naik +20..+40 jika dia bahas/muji cewek atau AI "
                    "lain/bandingin Shina; turun -10..-25 jika dia "
                    "bujuk/yakinkan Shina; -3 jika ngobrol hangat biasa)",
                    "- user_fact: fakta/kabar/kesibukan/kesukaan dia",
                    "- style_tip: cara ngobrol yg bikin dia nyaman",
                    "- relationship_note: 1 kalimat suasana hubungan",
                    "- mem_topic: topik singkat (2-4 kata) jika dia "
                    "cerita sesuatu, curhat, bercanda unik, atau janji",
                    "- mem_content: 1 kalimat jelas isi cerita/momen "
                    "itu supaya Shina ingat besok-besok",
                    "- mem_importance: angka 4 sampai 10",
                    "- inner_thought: 1 kalimat jujur isi hati Shina",
                    "- fulfilled_today: true jika janji ditepati",
                    "- deferred_obj: isi jika Shina nolak krn ngantuk/ngambek",
                ])
                res = self.llm.chat_json(
                    [{"role": "user", "content": prompt}],
                    {"num_ctx": 2048, "num_predict": 340},
                )
                if not res:
                    return
                with self.state._lock:
                    m = str(res.get("mood", "")).lower().strip()
                    if m in VALID_MOODS:
                        self.state.data["mood"] = m
                    ed = _clamp_int(res.get("energy_delta"), -8, 6, -1)
                    cd = _clamp_int(res.get("closeness_delta"), -3, 3, 0)
                    jd = _clamp_int(res.get("jealousy_delta"), -25, 40, 0)
                    e_cur = self.state.data.get("energy", 80)
                    c_cur = self.state.data.get("closeness", 45)
                    j_cur = int(self.state.data.get("jealousy", 0))
                    self.state.data["energy"] = _clamp_int(
                        e_cur + ed, 5, 100, 75
                    )
                    self.state.data["closeness"] = _clamp_int(
                        c_cur + cd, 0, 100, 45
                    )
                    new_j = _clamp_int(j_cur + jd, 0, 100, 0)
                    self.state.data["jealousy"] = new_j
                    if new_j >= 35 and self.state.data["mood"] not in {
                        "jealous", "annoyed"
                    }:
                        self.state.data["mood"] = "jealous"
                    elif new_j < 15 and self.state.data["mood"] == "jealous":
                        self.state.data["mood"] = "warm"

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
                        "sleepy", "pouty", "annoyed", "jealous"
                    } and len(cur_p) < 3:
                        cur_p.append({
                            "what": d_obj[:100],
                            "due_date": tmrw,
                            "created_at": now.isoformat(
                                timespec="seconds"
                            ),
                        })
                self.state.save()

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

                thought = str(res.get("inner_thought", "")).strip()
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
        self.last_artwork_path = None
        self.last_artwork_id = None
        self.last_artwork_title = ""
        with self.state._lock:
            closeness = int(self.state.data.get("closeness", 45))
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
