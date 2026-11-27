"""Mood, energi, kedekatan, kesadaran waktu nyata, dan janji tertunda Shina."""

import json
import threading
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from .config import DATA_DIR, STATE_FILE
from .llm import OllamaClient

HARI_ID = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
BULAN_ID = [
    "", "Januari", "Februari", "Maret", "April", "Mei", "Juni",
    "Juli", "Agustus", "September", "Oktober", "November", "Desember",
]

VALID_MOODS = {"playful", "warm", "chill", "pouty", "annoyed", "jealous", "sleepy"}
MOOD_BADGES = {
    "playful": "😜 Playful",
    "warm": "🌸 Manja/Hangat",
    "chill": "🍃 Santai",
    "pouty": "😤 Ngambek tipis",
    "annoyed": "😒 Kesel",
    "jealous": "😒🔥 Cemburu",
    "sleepy": "🥱 Ngantuk",
}


def _clamp_int(value: Any, low: int, high: int, default: int) -> int:
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


class ShinaState:
    def __init__(self, llm: Optional[OllamaClient] = None):
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        self.llm = llm or OllamaClient()
        self._lock = threading.Lock()
        self._bg_thread: Optional[threading.Thread] = None
        self.data: Dict[str, Any] = self._load()
        self._apply_time_effects()

    # ------------------------------------------------------------------
    # Penyimpanan
    # ------------------------------------------------------------------

    @staticmethod
    def _default_state() -> Dict[str, Any]:
        return {
            "mood": "playful",
            "mood_note": "Lagi santai dan lumayan iseng.",
            "energy": 80,
            "closeness": 38,
            "jealousy": 0,
            "last_interaction_at": None,
            "deferred_promises": [],
        }

    def _load(self) -> Dict[str, Any]:
        base = self._default_state()
        if STATE_FILE.exists():
            try:
                base.update(json.loads(STATE_FILE.read_text(encoding="utf-8")))
            except Exception:
                pass
        return base

    def save(self) -> None:
        with self._lock:
            snapshot = json.dumps(self.data, ensure_ascii=False, indent=2)
        STATE_FILE.write_text(snapshot, encoding="utf-8")

    # ------------------------------------------------------------------
    # Efek waktu
    # ------------------------------------------------------------------

    def _apply_time_effects(self) -> None:
        """Menyesuaikan energi & mood berdasarkan jam dan lama menghilang."""
        now = datetime.now()
        last_iso = self.data.get("last_interaction_at")

        if last_iso:
            try:
                hours_away = (now - datetime.fromisoformat(last_iso)).total_seconds() / 3600
                if hours_away >= 2:
                    decay = int(hours_away * 5)
                    self.data["jealousy"] = max(0, int(self.data.get("jealousy", 0)) - decay)
                if hours_away >= 6 and 5 <= now.hour <= 21:
                    self.data["energy"] = max(self.data["energy"], 80)
                if hours_away >= 48 and self.data["mood"] not in {"pouty", "annoyed", "jealous"}:
                    self.data["mood"] = "pouty"
                    self.data["mood_note"] = "Dia baru nongol lagi setelah lama ngilang."
                elif hours_away >= 4 and self.data["mood"] in {"annoyed", "sleepy", "jealous"}:
                    self.data["mood"] = "pouty" if self.data.get("jealousy", 0) >= 25 else "chill"
                    self.data["mood_note"] = "Perasaan udah mulai mereda."
            except ValueError:
                pass

        if now.hour < 4 or (now.hour == 23 and now.minute >= 30):
            self.data["energy"] = min(self.data["energy"], 35)
            if self.data["mood"] not in {"annoyed", "pouty"}:
                self.data["mood"] = "sleepy"
                self.data["mood_note"] = "Udah larut banget, mata udah sepet."

    # ------------------------------------------------------------------
    # Tampilan & konteks
    # ------------------------------------------------------------------

    @staticmethod
    def format_now_id(now: Optional[datetime] = None) -> str:
        now = now or datetime.now()
        h = now.hour
        if h < 4:
            suasana = "dini hari"
        elif h < 11:
            suasana = "pagi"
        elif h < 15:
            suasana = "siang"
        elif h < 18:
            suasana = "sore"
        elif h < 22:
            suasana = "malam"
        else:
            suasana = "larut malam"
        return (
            f"{HARI_ID[now.weekday()]}, {now.day} {BULAN_ID[now.month]} {now.year} "
            f"pukul {now:%H:%M} WIB ({suasana})"
        )

    def get_badge(self) -> str:
        with self._lock:
            mood = self.data.get("mood", "playful")
        return MOOD_BADGES.get(mood, mood)

    def get_realtime_context(self) -> str:
        now = datetime.now()
        besok = now + timedelta(days=1)
        b_str = (
            f"{HARI_ID[besok.weekday()]}, {besok.day} "
            f"{BULAN_ID[besok.month]} {besok.year}"
        )
        mood_feel = {
            "playful": "ceria, iseng, dan asik diajak ngobrol",
            "warm": "hangat, perhatian, dan agak manja",
            "chill": "santai dan kalem",
            "pouty": "agak ngambek dan gengsian",
            "annoyed": "agak kesel dan malas disuruh",
            "jealous": "cemburu, gengsian, posesif tipis, dan suka nyindir halus",
            "sleepy": "ngantuk berat pengen istirahat",
        }
        with self._lock:
            mood = self.data.get("mood", "playful")
            energy = self.data.get("energy", 80)
            closeness = self.data.get("closeness", 40)
            jealousy = int(self.data.get("jealousy", 0))
            last_iso = self.data.get("last_interaction_at")
            promises = list(self.data.get("deferred_promises", []))

        if not last_iso:
            jeda = "Ini obrolan perdana kalian."
        else:
            try:
                dt = datetime.fromisoformat(last_iso)
                mins = int((now - dt).total_seconds() // 60)
                if mins < 3:
                    jeda = "Lagi ngobrol aktif barusan."
                elif mins < 60:
                    jeda = f"Terakhir chat {mins} menit lalu."
                elif mins < 1440:
                    jeda = f"Terakhir chat {mins // 60} jam lalu."
                else:
                    jeda = f"Baru muncul setelah {mins // 1440} hari."
            except ValueError:
                jeda = "Baru mulai ngobrol lagi."

        today = now.strftime("%Y-%m-%d")
        due = [
            x["what"] for x in promises
            if x.get("due_date", "") <= today
        ]
        feel = mood_feel.get(mood, mood)
        lines = [
            f"- Waktu nyata: {self.format_now_id(now)} (Besok: {b_str})",
            f"- Jeda chat: {jeda}",
            f"- Perasaanmu (Shina) sekarang: {mood} ({feel})",
            f"- Energi: {energy}/100 | Kedekatan: {closeness}/100 | Cemburu: {jealousy}/100",
        ]
        if jealousy >= 55:
            lines.append(
                "- ISI HATI CEMBURU BERAT: Kamu lagi panas & cemburu banget! "
                "Gengsi buat ngaku terang-terangan, jadi balas dengan nada nyindir, "
                "posesif manja/ketus, dan jangan langsung luluh sebelum dia beneran ngebujuk!"
            )
        elif jealousy >= 25:
            lines.append(
                "- ISI HATI CEMBURU TIPIS: Ada rasa cemburu yg mengganjal. "
                "Sindir tipis-tipis dgn gengsi manis khas pacar yg takut diduain."
            )
        if due:
            lines.append(
                "- HUTANG JANJIMU YG JATUH TEMPO HARI INI "
                "(TEPATI SEKARANG, JANGAN TUNDA KE BESOK LAGI): "
                + "; ".join(due)
            )
        return "\n".join(lines)

    def get_due_promises(self) -> List[str]:
        today = datetime.now().strftime("%Y-%m-%d")
        with self._lock:
            promises = list(self.data.get("deferred_promises", []))
        return [
            x["what"] for x in promises
            if x.get("due_date", "") <= today
        ]

    def clear_due_promises(self) -> None:
        today = datetime.now().strftime("%Y-%m-%d")
        with self._lock:
            self.data["deferred_promises"] = [
                x for x in self.data.get("deferred_promises", [])
                if x.get("due_date", "") > today
            ]
        self.save()

    def update_after_turn_async(self, u_msg: str, s_rep: str) -> None:
        now = datetime.now()
        with self._lock:
            self.data["last_interaction_at"] = now.isoformat(
                timespec="seconds"
            )
            prev_mood = self.data.get("mood", "playful")
        self.save()

        def _worker() -> None:
            today = now.strftime("%Y-%m-%d")
            tomorrow = (now + timedelta(days=1)).strftime("%Y-%m-%d")
            prompt = "\n".join([
                "Evaluasi mood Shina setelah chat singkat ini.",
                f"Mood sebelumnya: {prev_mood}",
                f"Dia: {u_msg[:200]}",
                f"Shina: {s_rep[:200]}",
                "Balas HANYA JSON valid:",
                "- mood: satu dari playful,warm,chill,pouty,annoyed,sleepy",
                "- energy_delta: integer -6 sampai 4",
                "- closeness_delta: integer -2 sampai 2",
                "- fulfilled_today: true jika hutang janji ditepati",
                "- deferred_obj: kosong, kecuali Shina nolak krn ngantuk",
            ])
            res = self.llm.chat_json([{"role": "user", "content": prompt}])
            if not res:
                return
            with self._lock:
                m = str(res.get("mood", "")).lower().strip()
                if m in VALID_MOODS:
                    self.data["mood"] = m
                ed = _clamp_int(res.get("energy_delta"), -8, 6, -1)
                cd = _clamp_int(res.get("closeness_delta"), -3, 3, 0)
                self.data["energy"] = _clamp_int(
                    self.data["energy"] + ed, 5, 100, 75
                )
                self.data["closeness"] = _clamp_int(
                    self.data["closeness"] + cd, 0, 100, 40
                )
                if res.get("fulfilled_today") is True:
                    self.data["deferred_promises"] = [
                        x for x in self.data.get("deferred_promises", [])
                        if x.get("due_date", "") > today
                    ]
                d_obj = str(res.get("deferred_obj", "")).strip()
                cur_p = self.data.setdefault("deferred_promises", [])
                if d_obj and self.data["mood"] in {
                    "sleepy", "pouty", "annoyed"
                } and len(cur_p) < 3:
                    cur_p.append({
                        "what": d_obj[:100],
                        "due_date": tomorrow,
                        "created_at": now.isoformat(timespec="seconds"),
                    })
            self.save()

        self._bg_thread = threading.Thread(target=_worker, daemon=True)
        self._bg_thread.start()

    def flush_background(self, timeout: float = 20.0) -> None:
        if self._bg_thread and self._bg_thread.is_alive():
            self._bg_thread.join(timeout=timeout)
