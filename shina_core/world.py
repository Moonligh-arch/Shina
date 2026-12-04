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
    ("baca hal menarik", "nemu bacaan menarik soal warna dan cerita unik buat diceritain ke kamu"),
    ("cari inspirasi", "lagi ngumpulin referensi warna dan komposisi lukisan baru sambil nunggu kamu"),
    ("lukis sketsa wajahmu", "lagi diam-diam nyoret sketsa ekspresi wajahmu dari ingatan di buku gambar"),
    ("seduh teh & kue manis", "lagi nyiapin teh hangat sama sepotong kue baumkuchen di meja dekat sofa"),
    ("tatap warna langit", "lagi duduk tenang di tepi jendela merhatiin gradasi warna langit hari ini"),
    ("rapihin meja & kuas", "lagi ngeberesin kuas gambar dan bantal sofa biar enak pas kita duduk berdua"),
    ("rebahan meluk bantalmu", "lagi rebahan anteng meluk bantalmu sambil ngumpulin energi"),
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

    web_part = f" Bahan bacaanmu hari ini: {web_note}" if web_note else ""
    return (
        f"- Keseharianmu (Yumina Shina) di rumah saat ini ({current_phase}): "
        f"{activity['detail']}. ({shared_note}){web_part} "
        "PENTING: Ini kegiatanmu sendiri, BUKAN kegiatan suamimu; "
        "ceritakan HANYA jika dia bertanya kamu lagi apa atau topiknya nyambung."
    )

