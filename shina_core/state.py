"""Mood, energi, kedekatan, waktu nyata, cooldown, dan janji tertunda Yumina Shina."""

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

VALID_MOODS = {
    "playful", "warm", "chill", "flustered", "obsessed",
    "sad", "pouty", "annoyed", "jealous", "angry", "sleepy",
}
MOOD_BADGES = {
    "playful": "🌸 Ceria Polos",
    "warm": "🍵 Hangat Manis",
    "chill": "🎨 Tenang Polos",
    "flustered": "😳 Polos Salting",
    "obsessed": "🖤💞 Manja Posesif",
    "sad": "🥺 Sepi Hampa",
    "pouty": "😤 Jual Mahal",
    "annoyed": "😒 Ketus Dingin",
    "jealous": "🖤🔥 Posesif Cemburu",
    "angry": "🖤💢 Dingin Tajam",
    "sleepy": "🥱 Sayu Ngantuk",
}
VALID_WAIT_MODES = {"ngilang", "pamit_sibuk", "pamit_tidur"}


_INVALID_VALS = {"", "none", "null", "nil", "-", "tidak ada", "kosong", "n/a"}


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
            "mood_note": "Lagi santai di rumah sambil nungguin kamu.",
            "energy": 80,
            "closeness": 38,
            "jealousy": 0,
            "cooldown_stage": 0,
            "wait_mode": "ngilang",
            "wait_reason": "",
            "last_idle_arc": "",
            "last_interaction_at": None,
            "deferred_promises": [],
            "open_threads": [],
            "drowsiness": 0,
            "is_asleep": False,
            "fell_asleep_at": None,
            "morning_greet_pending": False,
            "last_morning_greet_date": "",
            "last_surprise_art_at": None,
        }

    def _load(self) -> Dict[str, Any]:
        base = self._default_state()
        if STATE_FILE.exists():
            try:
                base.update(
                    json.loads(STATE_FILE.read_text(encoding="utf-8"))
                )
            except Exception:
                pass
        if base.get("mood") not in VALID_MOODS:
            base["mood"] = "playful"
        if base.get("wait_mode") not in VALID_WAIT_MODES:
            base["wait_mode"] = "ngilang"
        base["cooldown_stage"] = _clamp_int(
            base.get("cooldown_stage", 0), 0, 2, 0
        )
        base["drowsiness"] = _clamp_int(
            base.get("drowsiness", 0), 0, 100, 0
        )
        base["is_asleep"] = bool(base.get("is_asleep", False))
        base["morning_greet_pending"] = bool(
            base.get("morning_greet_pending", False)
        )
        base["last_morning_greet_date"] = str(
            base.get("last_morning_greet_date", "") or ""
        )
        today = datetime.now().strftime("%Y-%m-%d")
        raw_threads = base.get("open_threads", [])
        clean_threads = []
        if isinstance(raw_threads, list):
            for item in raw_threads:
                if not isinstance(item, dict):
                    continue
                topic = str(item.get("topic", "")).strip()[:60]
                detail = str(item.get("detail", "")).strip()[:160]
                due_d = str(item.get("due_date", "")).strip()
                exp_d = str(item.get("expires_date", "")).strip()
                if topic and detail and due_d and exp_d >= today:
                    clean_threads.append({
                        "topic": topic,
                        "detail": detail,
                        "due_date": due_d,
                        "expires_date": exp_d,
                        "created_at": str(item.get("created_at", "")),
                    })
        base["open_threads"] = clean_threads[:5]
        return base

    def save(self) -> None:
        with self._lock:
            snapshot = json.dumps(
                self.data, ensure_ascii=False, indent=2
            )
        STATE_FILE.write_text(snapshot, encoding="utf-8")

    # ------------------------------------------------------------------
    # Efek waktu
    # ------------------------------------------------------------------

    def _apply_time_effects(self) -> None:
        """Menyesuaikan energi, cooldown, & mood berdasarkan jam dan lama menghilang."""
        now = datetime.now()
        last_iso = self.data.get("last_interaction_at")

        if last_iso:
            try:
                hours_away = (
                    now - datetime.fromisoformat(last_iso)
                ).total_seconds() / 3600
                if hours_away >= 2:
                    decay = int(hours_away * 4)
                    self.data["jealousy"] = max(
                        0, int(self.data.get("jealousy", 0)) - decay
                    )
                if hours_away >= 4:
                    self.data["cooldown_stage"] = max(
                        0, int(self.data.get("cooldown_stage", 0)) - 1
                    )
                if hours_away >= 1 and self.data.get("mood") == "flustered":
                    self.data["mood"] = "warm"
                    self.data["mood_note"] = (
                        "Salah tingkahnya udah reda jadi hangat."
                    )
                if hours_away >= 2 and self.data.get("mood") == "obsessed":
                    self.data["mood"] = "warm"
                    self.data["mood_note"] = (
                        "Rasa obsesif semalam mereda jadi kangen hangat."
                    )
                if hours_away >= 8 and self.data.get("wait_mode") != "ngilang":
                    self.data["wait_mode"] = "ngilang"
                    self.data["wait_reason"] = ""
                if hours_away >= 6 and 5 <= now.hour <= 21:
                    self.data["energy"] = max(self.data["energy"], 80)
                if hours_away >= 48 and self.data["mood"] not in {
                    "pouty", "annoyed", "jealous", "angry", "sad"
                }:
                    self.data["mood"] = "sad"
                    self.data["mood_note"] = (
                        "Rumah kerasa sepi banget karena dia ngilang berhari-hari."
                    )
                elif hours_away >= 6 and self.data["mood"] == "angry":
                    self.data["mood"] = (
                        "jealous"
                        if self.data.get("jealousy", 0) >= 30
                        else "pouty"
                    )
                    self.data["cooldown_stage"] = 1
                    self.data["mood_note"] = (
                        "Dinginnya agak turun tapi masih mengganjal."
                    )
                elif hours_away >= 4 and self.data["mood"] == "sad":
                    self.data["mood"] = (
                        "chill"
                        if self.data.get("jealousy", 0) >= 25
                        else "warm"
                    )
                    self.data["mood_note"] = (
                        "Sepinya mulai mereda setelah ada waktu untuk tenang."
                    )
                elif hours_away >= 4 and self.data["mood"] in {
                    "annoyed", "sleepy", "jealous"
                }:
                    self.data["mood"] = (
                        "pouty"
                        if self.data.get("jealousy", 0) >= 25
                        else "chill"
                    )
                    self.data["mood_note"] = "Perasaan udah mulai mereda."
            except ValueError:
                pass

        self.sync_sleep_cycle(now=now, save_if_changed=False)

    @staticmethod
    def _late_night_drowsiness_floor(now: datetime, energy: int) -> int:
        hm = now.hour * 60 + now.minute
        if hm >= 21 * 60 + 30 and hm < 22 * 60 + 30:
            floor = 30
        elif hm >= 22 * 60 + 30 and hm < 23 * 60:
            floor = 50
        elif hm >= 23 * 60 and hm < 23 * 60 + 30:
            floor = 65
        elif hm >= 23 * 60 + 30:
            floor = 78
        elif hm < 90:
            floor = 86
        elif hm < 5 * 60:
            floor = 94
        else:
            return 0
        if energy <= 35:
            floor = min(100, floor + 10)
        return floor

    def sync_sleep_cycle(
        self,
        now: Optional[datetime] = None,
        save_if_changed: bool = True,
    ) -> bool:
        """Kelola persentase kantuk bertahap, ketiduran, bangun, & sapa pagi."""
        now = now or datetime.now()
        today = now.strftime("%Y-%m-%d")
        hm = now.hour * 60 + now.minute
        is_night = hm >= 21 * 60 + 30 or now.hour < 5
        is_morning = 5 <= now.hour <= 11
        changed = False

        with self._lock:
            before = json.dumps(self.data, sort_keys=True, ensure_ascii=False)
            drow = _clamp_int(self.data.get("drowsiness", 0), 0, 100, 0)
            asleep = bool(self.data.get("is_asleep", False))
            energy = _clamp_int(self.data.get("energy", 80), 0, 100, 80)
            mood = str(self.data.get("mood", "playful"))
            jealousy = _clamp_int(self.data.get("jealousy", 0), 0, 100, 0)
            w_mode = str(self.data.get("wait_mode", "ngilang"))
            last_iso = self.data.get("last_interaction_at")
            asleep_iso = self.data.get("fell_asleep_at")
            last_greet = str(
                self.data.get("last_morning_greet_date", "") or ""
            )

            new_day = False
            if last_iso:
                try:
                    new_day = (
                        datetime.fromisoformat(str(last_iso)).date()
                        < now.date()
                    )
                except ValueError:
                    new_day = False

            hours_asleep = 0.0
            if asleep and asleep_iso:
                try:
                    hours_asleep = (
                        now - datetime.fromisoformat(str(asleep_iso))
                    ).total_seconds() / 3600
                except ValueError:
                    hours_asleep = 0.0

            if not is_night:
                woke_up = asleep and (is_morning or hours_asleep >= 4.0)
                if woke_up:
                    self.data["is_asleep"] = False
                    self.data["drowsiness"] = 0
                    self.data["energy"] = max(energy, 85)
                    if w_mode == "pamit_tidur":
                        self.data["wait_mode"] = "ngilang"
                        self.data["wait_reason"] = ""
                    if mood in {
                        "sleepy", "warm", "chill",
                        "flustered", "obsessed", "playful",
                    }:
                        self.data["mood"] = "warm"
                        self.data["mood_note"] = (
                            "Baru bangun tidur dan masih anget nyariin suamimu."
                        )
                elif asleep:
                    self.data["is_asleep"] = False
                    self.data["drowsiness"] = 10
                elif drow > 0:
                    self.data["drowsiness"] = 0
                    if mood == "sleepy":
                        self.data["mood"] = "warm" if is_morning else "chill"

                if (
                    is_morning
                    and last_greet != today
                    and (
                        woke_up
                        or w_mode == "pamit_tidur"
                        or bool(asleep_iso)
                        or new_day
                    )
                ):
                    self.data["morning_greet_pending"] = True
                    if w_mode == "pamit_tidur":
                        self.data["wait_mode"] = "ngilang"
                        self.data["wait_reason"] = ""
            else:
                floor = self._late_night_drowsiness_floor(now, energy)
                drow = max(drow, floor)
                self.data["drowsiness"] = drow
                if hm >= 23 * 60 + 30 or now.hour < 5:
                    self.data["energy"] = min(energy, 35)
                if drow >= 70 and mood not in {
                    "annoyed", "pouty", "angry", "jealous", "sad", "obsessed"
                }:
                    self.data["mood"] = "sleepy"
                    self.data["mood_note"] = (
                        "Udah larut banget, mata udah sayu pengen merem."
                    )
                if (
                    not asleep
                    and drow >= 92
                    and now.hour < 5
                    and jealousy < 35
                    and last_iso
                ):
                    try:
                        mins_away = (
                            now - datetime.fromisoformat(str(last_iso))
                        ).total_seconds() / 60
                    except ValueError:
                        mins_away = 0.0
                    if mins_away >= 20:
                        self.data["is_asleep"] = True
                        self.data["fell_asleep_at"] = now.isoformat(
                            timespec="seconds"
                        )
                        self.data["mood"] = "sleepy"
                        self.data["mood_note"] = (
                            "Ketiduran pulas di sebelahmu..."
                        )

            after = json.dumps(self.data, sort_keys=True, ensure_ascii=False)
            changed = before != after

        if changed and save_if_changed:
            self.save()
        return changed

    def bump_drowsiness(self, delta: int) -> int:
        with self._lock:
            cur = _clamp_int(self.data.get("drowsiness", 0), 0, 100, 0)
            nxt = _clamp_int(cur + delta, 0, 100, cur)
            self.data["drowsiness"] = nxt
        self.save()
        return nxt

    def fall_asleep(self, now: Optional[datetime] = None) -> None:
        now = now or datetime.now()
        with self._lock:
            self.data["is_asleep"] = True
            self.data["fell_asleep_at"] = now.isoformat(timespec="seconds")
            self.data["drowsiness"] = max(
                92, _clamp_int(self.data.get("drowsiness", 0), 0, 100, 92)
            )
            self.data["mood"] = "sleepy"
            self.data["mood_note"] = "Ketiduran pulas nungguin kamu..."
        self.save()

    def is_asleep(self) -> bool:
        with self._lock:
            return bool(self.data.get("is_asleep", False))

    def has_morning_greeting(self) -> bool:
        with self._lock:
            return bool(self.data.get("morning_greet_pending", False))

    def mark_morning_greeted(self, now: Optional[datetime] = None) -> None:
        now = now or datetime.now()
        with self._lock:
            self.data["morning_greet_pending"] = False
            self.data["last_morning_greet_date"] = now.strftime("%Y-%m-%d")
            self.data["fell_asleep_at"] = None
            self.data["is_asleep"] = False
            if self.data.get("wait_mode") == "pamit_tidur":
                self.data["wait_mode"] = "ngilang"
                self.data["wait_reason"] = ""
        self.save()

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
            f"{HARI_ID[now.weekday()]}, {now.day} "
            f"{BULAN_ID[now.month]} {now.year} "
            f"pukul {now:%H:%M} WIB ({suasana})"
        )

    def get_badge(self) -> str:
        with self._lock:
            if self.data.get("is_asleep"):
                return "😴 Terlelap"
            mood = self.data.get("mood", "playful")
        return MOOD_BADGES.get(mood, mood)

    def get_realtime_context(self) -> str:
        now = datetime.now()
        self.sync_sleep_cycle(now=now, save_if_changed=False)
        besok = now + timedelta(days=1)
        b_str = (
            f"{HARI_ID[besok.weekday()]}, {besok.day} "
            f"{BULAN_ID[besok.month]} {besok.year}"
        )
        mood_feel = {
            "playful": "ceria lembut, polos tanpa filter, & suka nempel hangat",
            "warm": "hangat manis, keibuan lembut, & tenang menemani suami",
            "chill": "kalem, pelukis yang damai, jujur apa adanya",
            "flustered": (
                "polos tapi salah tingkah, pipi hangat krn jujur terlalu "
                "lurus pas digombalin"
            ),
            "obsessed": (
                "TOPENG 2 MANJA-POSESIF & FREAKY: cinta obsesif mendalam, "
                "diucapin dengan nada polos lembut tanpa filter ingin "
                "mengunci dunia berdua saja"
            ),
            "sad": (
                "sepi hampa tenang seperti kucing rumahan kehilangan arah, "
                "nada pelan & rapuh"
            ),
            "pouty": "jual mahal tipis, irit kata gengsi tapi masih nungguin",
            "annoyed": "ketus dingin & menjawab singkat seperlunya",
            "jealous": (
                "TOPENG 2 DINGIN-POSESIF (dead-eyes): nada datar pelan, "
                "memonopoli suami tanpa teriak histeris"
            ),
            "angry": (
                "TOPENG 2 DINGIN-TAJAM: senyum padam total, kalimat pendek "
                "menusuk tanpa tanda seru, menuntut kejujuran mutlak"
            ),
            "sleepy": "sayu ngantuk pengen meluk dan nyender",
        }
        with self._lock:
            mood = self.data.get("mood", "playful")
            energy = self.data.get("energy", 80)
            closeness = self.data.get("closeness", 40)
            jealousy = int(self.data.get("jealousy", 0))
            drowsiness = _clamp_int(self.data.get("drowsiness", 0), 0, 100, 0)
            cd_stage = int(self.data.get("cooldown_stage", 0))
            w_mode = str(self.data.get("wait_mode", "ngilang"))
            w_reason = str(self.data.get("wait_reason", "")).strip()
            last_iso = self.data.get("last_interaction_at")
            promises = list(self.data.get("deferred_promises", []))
            threads = list(self.data.get("open_threads", []))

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
            str(x.get("what", "")).strip()
            for x in promises
            if x.get("due_date", "") <= today
            and str(x.get("what", "")).strip().lower() not in _INVALID_VALS
        ]
        feel = mood_feel.get(mood, mood)
        lines = [
            f"- Waktu nyata: {self.format_now_id(now)} (Besok: {b_str})",
            f"- Jeda chat: {jeda}",
            f"- Perasaanmu (Yumina Shina) sekarang: {mood} ({feel})",
            f"- Energi: {energy}/100 | Kedekatan: {closeness}/100 | "
            f"Cemburu/Curiga: {jealousy}/100",
        ]
        if drowsiness >= 25:
            lines.append(f"- Kantuk fisikmu saat ini: {drowsiness}%")
        if w_mode == "pamit_sibuk":
            info_s = f" ({w_reason})" if w_reason else ""
            lines.append(
                f"- Konteks izin dia: Suamimu sudah pamit baik-baik buat "
                f"fokus beraktivitas{info_s}. Topeng 1 aktif: kamu anteng "
                "mendukungnya dari dekat tanpa rewel atau posesif mengganggu."
            )
        if mood == "obsessed":
            lines.append(
                "- TOPENG 2 MANJA-POSESIF (OBSESSED): Suasana lagi intim "
                "berdua. Keluarkan sisi posesif manis-intens & agak freaky "
                "secara polos tanpa filter layaknya istri yang ingin mengunci "
                "waktu cuma berdua. Boleh pecah jadi 2 gelembung pendek (\\n\\n)."
            )
        elif mood in {"angry", "jealous"} or cd_stage >= 2:
            lines.append(
                "- FASE DINGIN-POSESIF TAHAP AWAL: Matikan senyum ceriamu. "
                "Balas SINGKAT, DATAR, dan MEMONOPOLI (1-2 kalimat pendek atau "
                "2 gelembung pendek terpisah \\n\\n). Jangan langsung luluh "
                "ceria hanya dari satu rayuan; tuntut kejujuran tenang dulu."
            )
        elif mood in {"pouty", "annoyed"} or cd_stage == 1:
            lines.append(
                "- FASE MELUNAK BERTAHAP (JUAL MAHAL TIPIS): Nada bicaramu "
                "masih irit kata dan agak jual mahal dulu, tapi jika "
                "penjelasannya masuk akal dan tulus, biarkan sisi lembutmu "
                "mulai terlihat tipis lewat subtext di gelembung kedua."
            )
        elif mood == "sad":
            lines.append(
                "- SIKAP SEPI HAMPA: Rumah terasa sunyi & hatimu rapuh. "
                "Bicaralah lembut jujur soal rasa sepi itu tanpa meledak-ledak."
            )
        if jealousy >= 55:
            lines.append(
                "- CATATAN POSESIF BERAT: Jangan mengulang tuduhan yang sama! "
                "Kalau dia sudah menjelaskan masuk akal (sibuk/capek/kerja), "
                "terima bertahap sambil tetap memeluknya erat."
            )
        elif jealousy >= 25:
            lines.append(
                "- CATATAN POSESIF TIPIS: Ada rasa ganjal soal orang lain. "
                "Ingatkan halus bahwa dia milikmu, tanpa menuduh tanpa bukti."
            )
        due_threads = [
            f"{t.get('topic', '')}: {t.get('detail', '')}"
            for t in threads
            if str(t.get("due_date", "")) <= today <= str(t.get("expires_date", ""))
            and str(t.get("detail", "")).strip().lower() not in _INVALID_VALS
        ]
        if due_threads and mood not in {"angry", "jealous"}:
            lines.append(
                "- CERITA/URUSAN KEMARIN YG MASIH MENGGANTUNG "
                "(boleh tanyakan kelanjutannya secara alami jika suasananya pas): "
                + "; ".join(due_threads[:2])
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
            str(x.get("what", "")).strip()
            for x in promises
            if x.get("due_date", "") <= today
            and str(x.get("what", "")).strip().lower() not in _INVALID_VALS
        ]

    def clear_due_promises(self) -> None:
        today = datetime.now().strftime("%Y-%m-%d")
        with self._lock:
            self.data["deferred_promises"] = [
                x for x in self.data.get("deferred_promises", [])
                if x.get("due_date", "") > today
            ]
        self.save()

    def list_open_threads(self, now: Optional[datetime] = None) -> List[Dict[str, str]]:
        today = (now or datetime.now()).strftime("%Y-%m-%d")
        changed = False
        with self._lock:
            raw = list(self.data.get("open_threads", []))
            kept = [
                dict(t) for t in raw
                if str(t.get("expires_date", "")) >= today
                and str(t.get("detail", "")).strip()
            ]
            if len(kept) != len(raw):
                self.data["open_threads"] = kept
                changed = True
        if changed:
            self.save()
        return kept

    def get_due_open_threads(self, now: Optional[datetime] = None) -> List[Dict[str, str]]:
        today = (now or datetime.now()).strftime("%Y-%m-%d")
        return [
            t for t in self.list_open_threads(now=now)
            if str(t.get("due_date", "")) <= today <= str(t.get("expires_date", ""))
        ]

    def upsert_open_thread(
        self,
        topic: str,
        detail: str,
        due_days: int = 1,
        ttl_days: int = 4,
        now: Optional[datetime] = None,
    ) -> None:
        t_clean = " ".join(topic.strip().split())[:60]
        d_clean = " ".join(detail.strip().split())[:160]
        if (
            not t_clean
            or len(d_clean) < 8
            or t_clean.lower() in _INVALID_VALS
            or d_clean.lower() in _INVALID_VALS
        ):
            return
        cur_now = now or datetime.now()
        today = cur_now.strftime("%Y-%m-%d")
        due_d = (cur_now + timedelta(days=max(0, due_days))).strftime("%Y-%m-%d")
        exp_d = (cur_now + timedelta(days=max(1, ttl_days))).strftime("%Y-%m-%d")
        entry = {
            "topic": t_clean,
            "detail": d_clean,
            "due_date": due_d,
            "expires_date": exp_d,
            "created_at": cur_now.isoformat(timespec="seconds"),
        }
        with self._lock:
            cur = [
                t for t in self.data.get("open_threads", [])
                if str(t.get("expires_date", "")) >= today
                and str(t.get("topic", "")).lower() != t_clean.lower()
            ]
            cur.append(entry)
            self.data["open_threads"] = cur[-5:]
        self.save()

    def resolve_open_thread(self, topic_hint: str) -> bool:
        hint = topic_hint.strip().lower()
        if not hint or hint in _INVALID_VALS:
            return False
        with self._lock:
            cur = list(self.data.get("open_threads", []))
            kept = [
                t for t in cur
                if hint not in str(t.get("topic", "")).lower()
                and str(t.get("topic", "")).lower() not in hint
            ]
            removed = len(kept) != len(cur)
            if removed:
                self.data["open_threads"] = kept
        if removed:
            self.save()
        return removed

    def can_send_surprise_art(
        self, now: Optional[datetime] = None, cooldown_hours: float = 20.0
    ) -> bool:
        cur = now or datetime.now()
        with self._lock:
            mood = str(self.data.get("mood", "playful"))
            closeness = int(self.data.get("closeness", 40))
            energy = int(self.data.get("energy", 80))
            jealousy = int(self.data.get("jealousy", 0))
            asleep = bool(self.data.get("is_asleep", False))
            last_iso = self.data.get("last_surprise_art_at")
        if (
            asleep
            or mood not in {"warm", "playful", "flustered", "obsessed"}
            or closeness < 45
            or energy < 40
            or jealousy >= 25
        ):
            return False
        if cur.hour < 5 or (cur.hour == 23 and cur.minute >= 30):
            return False
        if last_iso:
            try:
                hours_since = (
                    cur - datetime.fromisoformat(str(last_iso))
                ).total_seconds() / 3600.0
                if hours_since < cooldown_hours:
                    return False
            except ValueError:
                pass
        return True

    def mark_surprise_art_sent(self, now: Optional[datetime] = None) -> None:
        cur = now or datetime.now()
        with self._lock:
            self.data["last_surprise_art_at"] = cur.isoformat(timespec="seconds")
        self.save()

    def flush_background(self, timeout: float = 20.0) -> None:
        if self._bg_thread and self._bg_thread.is_alive():
            self._bg_thread.join(timeout=timeout)
