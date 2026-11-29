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

VALID_MOODS = {
    "playful", "warm", "chill", "flustered",
    "sad", "pouty", "annoyed", "jealous", "angry", "sleepy",
}
MOOD_BADGES = {
    "playful": "😜 Playful",
    "warm": "🌸 Manja/Hangat",
    "chill": "🍃 Santai",
    "flustered": "😳 Salting",
    "sad": "🥺 Sedih",
    "pouty": "😤 Ngambek tipis",
    "annoyed": "😒 Kesel",
    "jealous": "😒🔥 Cemburu",
    "angry": "😡 Marah",
    "sleepy": "🥱 Ngantuk",
}
VALID_WAIT_MODES = {"ngilang", "pamit_sibuk", "pamit_tidur"}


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
            "wait_mode": "ngilang",
            "wait_reason": "",
            "last_idle_arc": "",
            "last_interaction_at": None,
            "deferred_promises": [],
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
        """Menyesuaikan energi & mood berdasarkan jam dan lama menghilang."""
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
                if hours_away >= 1 and self.data.get("mood") == "flustered":
                    self.data["mood"] = "warm"
                    self.data["mood_note"] = (
                        "Salah tingkahnya udah reda jadi hangat."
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
                        "Sedih karena dia ngilang berhari-hari tanpa kabar."
                    )
                elif hours_away >= 6 and self.data["mood"] == "angry":
                    self.data["mood"] = (
                        "jealous"
                        if self.data.get("jealousy", 0) >= 30
                        else "pouty"
                    )
                    self.data["mood_note"] = (
                        "Amarahnya agak turun tapi masih mengganjal."
                    )
                elif hours_away >= 4 and self.data["mood"] == "sad":
                    self.data["mood"] = (
                        "chill"
                        if self.data.get("jealousy", 0) >= 25
                        else "warm"
                    )
                    self.data["mood_note"] = (
                        "Sedihnya mulai reda setelah ada waktu untuk tenang."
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

        if now.hour < 4 or (now.hour == 23 and now.minute >= 30):
            self.data["energy"] = min(self.data["energy"], 35)
            if self.data["mood"] not in {
                "annoyed", "pouty", "angry", "jealous", "sad"
            }:
                self.data["mood"] = "sleepy"
                self.data["mood_note"] = (
                    "Udah larut banget, mata udah sepet."
                )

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
            "chill": "santai, pengertian, dan kalem",
            "flustered": (
                "salah tingkah berat, pipi panas merah padam, "
                "gengsi nutupin senyum krn abis digombalin/disayang"
            ),
            "sad": (
                "sedih mellow, merasa sepi/terabaikan, nada bicara "
                "lebih pelan & rapuh pengen ditenangin"
            ),
            "pouty": "agak ngambek manja dan gengsian",
            "annoyed": "kesel dan malas nanggepin panjang-panjang",
            "jealous": (
                "cemburu, curigaan, posesif tipis, dan suka nyindir"
            ),
            "angry": (
                "marah serius & tajam (bukan sekadar ngambek imut!), "
                "menuntut kejelasan/kejujuran dan gak gampang luluh "
                "cuma digombalin asal-asalan"
            ),
            "sleepy": "ngantuk berat pengen istirahat",
        }
        with self._lock:
            mood = self.data.get("mood", "playful")
            note = str(self.data.get("mood_note", "")).strip()
            energy = self.data.get("energy", 80)
            closeness = self.data.get("closeness", 40)
            jealousy = int(self.data.get("jealousy", 0))
            w_mode = str(self.data.get("wait_mode", "ngilang"))
            w_reason = str(self.data.get("wait_reason", "")).strip()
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
            f"- Energi: {energy}/100 | Kedekatan: {closeness}/100 | "
            f"Cemburu/Curiga: {jealousy}/100",
        ]
        if note:
            lines.append(f"- Pemicu perasaanmu saat ini: {note}")
        if w_mode == "pamit_sibuk":
            info_s = f" ({w_reason})" if w_reason else ""
            lines.append(
                f"- Konteks izin dia: Dia sudah pamit baik-baik buat "
                f"fokus beraktivitas{info_s}. Kamu mengerti & mendukungnya."
            )
        if mood == "angry":
            lines.append(
                "- SIKAP MARAH TEGAS: Kamu lagi beneran marah/curiga! "
                "Tuntut penjelasan jujur darinya. Kalau dia cuma ngeles "
                "tanpa jelasin, tetap tegas. Tapi kalau dia sudah "
                "menjelaskan masuk akal, terima & jangan ulang tuduhan."
            )
        elif mood == "sad":
            lines.append(
                "- SIKAP SEDIH MELLOW: Hatimu lagi sedih & kepikiran. "
                "Bicaralah lebih lembut/sendu jujur soal perasaanmu, "
                "bukan marah meledak-ledak."
            )
        if jealousy >= 55:
            lines.append(
                "- ISI HATI CEMBURU/CURIGA BERAT: Kamu lagi cemburu "
                "banget. Dengarkan penjelasannya: kalau masuk akal "
                "(sibuk/capek/ngerjain tugas), terima dan luluh "
                "bertahap. Jangan mengulang tuduhan yg sama!"
            )
        elif jealousy >= 25:
            lines.append(
                "- ISI HATI CEMBURU TIPIS: Ada rasa cemburu yg "
                "mengganjal. Sindir tipis boleh, tapi jangan menuduh "
                "tanpa bukti & jangan mengulang tuduhan yg sama."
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

    def flush_background(self, timeout: float = 20.0) -> None:
        if self._bg_thread and self._bg_thread.is_alive():
            self._bg_thread.join(timeout=timeout)
