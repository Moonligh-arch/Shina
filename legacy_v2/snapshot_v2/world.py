"""Dunia harian simulasi Shina, dengan agenda tersimpan."""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any
from .web_search import search_web

from .config import DATA_DIR


WORLD_FILE = DATA_DIR / "shina_world.json"

ACTIVITIES = [
    ("baca hal menarik", "nemu satu hal menarik buat diceritain"),
    ("nyusun playlist", "lagi milih lagu yang cocok sama suasana hari ini"),
    ("gambar santai", "pengen bikin sketsa kecil kalau lagi ada mood"),
    ("baca cerita", "lagi menikmati cerita ringan"),
    ("beresin catatan", "lagi merapikan pikiran dan catatan kecil"),
    ("cari inspirasi", "lagi mengumpulkan ide buat kegiatan berikutnya"),
    ("istirahat sebentar", "lagi ambil waktu santai biar energinya balik"),
]

PHASES = [
    ("pagi", 0, 12),
    ("siang/sore", 12, 18),
    ("malam", 18, 24),
]


def _make_day_plan(day_key: str) -> list[dict[str, str]]:
    ordered = sorted(
        ACTIVITIES,
        key=lambda item: hashlib.sha256(
            f"{day_key}:{item[0]}".encode()
        ).hexdigest(),
    )
    return [
        {
            "phase": PHASES[index][0],
            "activity": activity,
            "detail": detail,
            "shared": False,
        }
        for index, (activity, detail) in enumerate(ordered[:3])
    ]


def _load_world() -> dict[str, Any]:
    try:
        return json.loads(WORLD_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"days": []}


def _save_world(world: dict[str, Any]) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    temp_file = WORLD_FILE.with_suffix(".tmp")
    temp_file.write_text(
        json.dumps(world, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    temp_file.replace(WORLD_FILE)


def _get_today(now: datetime) -> dict[str, Any]:
    day_key = now.strftime("%Y-%m-%d")
    world = _load_world()
    days = world.get("days", [])

    for day in days:
        if day.get("date") == day_key:
            return day

    today = {
        "date": day_key,
        "activities": _make_day_plan(day_key),
    }
    days.append(today)
    world["days"] = days[-7:]
    _save_world(world)
    return today

def mark_current_activity_shared(
    now: datetime | None = None,
) -> None:
    now = now or datetime.now()
    day_key = now.strftime("%Y-%m-%d")
    current_phase = next(
        label for label, start, end in PHASES
        if start <= now.hour < end
    )

    world = _load_world()
    day = next(
        (item for item in world.get("days", [])
         if item.get("date") == day_key),
        None,
    )
    if day is None:
        return

    for activity in day.get("activities", []):
        if activity.get("phase") == current_phase:
            activity["shared"] = True
            _save_world(world)
            return


def get_daily_world(now: datetime | None = None) -> str:
    now = now or datetime.now()
    today = _get_today(now)
    current_hour = now.hour

    current_phase = next(
        label for label, start, end in PHASES
        if start <= current_hour < end
    )
    activity = next(
        (
            item for item in today["activities"]
            if item["phase"] == current_phase
        ),
        today["activities"][-1],
    )
    agenda = "; ".join(
        f"{item['phase']}: {item['activity']}"
        for item in today["activities"]
    )
    shared_note = (
        "Kegiatan ini sudah pernah kamu ceritakan hari ini; jangan ulangi."
        if activity.get("shared")
        else "Kamu belum menceritakan kegiatan ini hari ini."
    )
    web_note = ""
    if activity["activity"] in {"baca hal menarik", "cari inspirasi"}:
        web_note = search_web(
            f"fakta menarik sains teknologi alam budaya {today['date']}"
        )

    return (
        f"- Dunia harian Shina (simulasi karakter): agenda hari ini "
        f"({today['date']}) adalah {agenda}. Kegiatan yang sesuai "
        f"waktu sekarang: {activity['detail']} {shared_note} "
        f"Anggap kegiatan yang waktunya sudah lewat sebagai cerita "
        f"hari ini, bukan sesuatu yang sedang dilakukan sekarang. "
        f"Temuan web, jika ada, adalah bahan bacaan—bukan ingatan atau "
        f"pengalamanmu sendiri: {web_note} "
        f"Ceritakan hanya kalau nyambung dengan obrolan. Jangan mengaku "
        f"melakukan tindakan nyata di perangkat atau dunia fisik."
    )

