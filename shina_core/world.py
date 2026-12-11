"""Dunia harian simulasi Shina, dengan agenda tersimpan & riset seni."""

import hashlib
import json
from datetime import datetime
from typing import Any

from .config import DATA_DIR
from .web_search import search_web_entry


WORLD_FILE = DATA_DIR / "shina_world.json"

RESEARCH_ACTIVITIES = {
    "baca hal menarik",
    "cari inspirasi",
    "riset pigmen & warna",
    "baca kisah pelukis",
}

ACTIVITIES = [
    ("baca hal menarik", "nemu bacaan menarik soal warna, alam, atau kisah unik buat diceritain ke kamu"),
    ("cari inspirasi", "lagi ngumpulin referensi warna dan komposisi lukisan baru sambil nunggu kamu"),
    ("riset pigmen & warna", "lagi nyari tahu sejarah pigmen warna langka dan teknik gradasi cahaya buat kanvas berikutnya"),
    ("baca kisah pelukis", "lagi baca catatan seniman lama tentang cara mereka menangkap suasana hujan dan senja di kanvas"),
    ("lukis sketsa wajahmu", "lagi diam-diam nyoret sketsa ekspresi wajahmu dari ingatan di buku gambar"),
    ("racik cat air & kuas", "lagi nyampur warna pastel di palet keramik dan nyiapin kertas cat air tebal"),
    ("bentang kanvas baru", "lagi merhatiin tekstur kanvas kosong di sudut ruang tengah sambil ngebayangin objek berikutnya"),
    ("gambar detail jendela", "lagi nyoret sketsa bayangan daun dan cahaya yang jatuh di lantai dekat jendela"),
    ("catat palet suasana", "lagi nulis kombinasi warna di buku sketsa buat nyimpan suasana hati hari ini"),
    ("bersihkan kuas & palet", "lagi ngerendam kuas halus di air hangat dan ngerapihin meja gambar biar siap dipakai lagi"),
    ("seduh teh & kue manis", "lagi nyiapin teh hangat sama sepotong kue baumkuchen di meja dekat sofa"),
    ("tatap warna langit", "lagi duduk tenang di tepi jendela merhatiin gradasi warna langit hari ini"),
    ("rapihin meja & bantal", "lagi ngeberesin bantal sofa dan lipatan selimut biar enak pas kita duduk berdua"),
    ("rebahan meluk bantalmu", "lagi rebahan anteng meluk bantalmu sambil ngumpulin energi"),
    ("dengar lagu tenang", "lagi muter musik akustik pelan di ruang tengah biar rumah kerasa hangat"),
    ("siapkan cokelat hangat", "lagi ngaduk cokelat hangat di dapur sambil nunggu jam istirahatmu"),
    ("rawat tanaman dekat jendela", "lagi nyiram pot kecil di ambang jendela dan merhatiin daun mudanya"),
    ("pakai kaus kebesaranmu", "lagi santai pakai kaus rumahmu yang kebesaran sambil duduk deket meja kerjamu"),
]

# Kueri publik sesuai minat seni & keseharian Yumina Shina (nol data pribadi).
SHINA_RESEARCH_TOPICS = [
    "sejarah pigmen warna biru ultramarine seni lukis",
    "teknik melukis cahaya dan bayangan impresionis",
    "fakta unik fenomena langit senja pastel dan awan",
    "inspirasi lukisan cat air suasana kafe dan hujan",
    "filosofi warna pastel dan komposisi tenang dalam lukisan",
    "kue baumkuchen sejarah dan teh hangat jepang",
    "ilustrasi botani bunga sakura dan daun musim hujan",
    "kisah pelukis menangkap suasana malam tenang di kanvas",
    "fakta menarik cahaya golden hour untuk lukisan pemandangan",
    "teknik sketsa arsitektur rumah kayu minimalis hangat",
    "keunikan kertas cat air tekstur cold press dan kuas halus",
    "simbolisme warna hangat dalam karya seni domestik",
]

PHASES = [
    ("pagi", 0, 12),
    ("siang/sore", 12, 18),
    ("malam", 18, 24),
]


def _pick_research_query(day_key: str, phase: str) -> str:
    digest = hashlib.sha256(f"{day_key}:{phase}:research".encode()).hexdigest()
    idx = int(digest[:8], 16) % len(SHINA_RESEARCH_TOPICS)
    return SHINA_RESEARCH_TOPICS[idx]


def _make_day_plan(
    day_key: str, recent_activities: set[str] | None = None
) -> list[dict[str, Any]]:
    avoid = recent_activities or set()
    ordered = sorted(
        ACTIVITIES,
        key=lambda item: (
            1 if item[0] in avoid else 0,
            hashlib.sha256(f"{day_key}:{item[0]}".encode()).hexdigest(),
        ),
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
        data = json.loads(WORLD_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"days": []}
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

    recent_acts = {
        act.get("activity", "")
        for past in days[-3:]
        for act in past.get("activities", [])
        if act.get("activity")
    }
    today: dict[str, Any] = {
        "date": day_key,
        "activities": _make_day_plan(day_key, recent_activities=recent_acts),
        "readings": {},
    }
    days.append(today)
    world["days"] = days[-14:]
    _save_world(world)
    return today


def _store_daily_reading(
    day_key: str, phase: str, entry: dict[str, Any]
) -> None:
    world = _load_world()
    day = next(
        (item for item in world.get("days", []) if item.get("date") == day_key),
        None,
    )
    if day is None:
        return
    readings = day.setdefault("readings", {})
    readings[phase] = {
        "query": entry.get("query", ""),
        "title": entry.get("title", ""),
        "summary": entry.get("summary", ""),
        "url": entry.get("url", ""),
        "text": entry.get("text", ""),
    }
    _save_world(world)


def record_world_discovery(
    topic: str, note: str, source_url: str = "", now: datetime | None = None
) -> None:
    """Simpan temuan menarik hasil browsing Shina ke agenda hari ini."""
    clean_note = " ".join(note.strip().split())[:200]
    clean_topic = " ".join(topic.strip().split())[:60]
    if not clean_note:
        return
    cur_now = now or datetime.now()
    day_key = cur_now.strftime("%Y-%m-%d")
    _get_today(cur_now)
    world = _load_world()
    day = next(
        (item for item in world.get("days", []) if item.get("date") == day_key),
        None,
    )
    if day is None:
        return
    discoveries = day.setdefault("discoveries", [])
    if any(
        str(d.get("note", "")).lower() == clean_note.lower()
        for d in discoveries
        if isinstance(d, dict)
    ):
        return
    discoveries.append({
        "topic": clean_topic or "riset bebas",
        "note": clean_note,
        "url": source_url.strip()[:240],
        "at": cur_now.isoformat(timespec="seconds"),
    })
    day["discoveries"] = discoveries[-5:]
    _save_world(world)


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
    shared_note = (
        "Kegiatan ini sudah pernah kamu ceritakan hari ini; jangan ulangi."
        if activity.get("shared")
        else "Kamu belum menceritakan kegiatan ini hari ini."
    )
    web_note = ""
    if activity["activity"] in RESEARCH_ACTIVITIES:
        saved = (today.get("readings") or {}).get(current_phase)
        if isinstance(saved, dict) and saved.get("text"):
            web_note = str(saved["text"])
        else:
            q = _pick_research_query(today["date"], current_phase)
            entry = search_web_entry(q)
            if entry:
                web_note = str(entry.get("text", ""))
                _store_daily_reading(today["date"], current_phase, entry)

    discoveries = [
        d for d in (today.get("discoveries") or [])
        if isinstance(d, dict) and d.get("note")
    ]
    disc_part = ""
    if discoveries:
        latest = discoveries[-1]
        disc_part = (
            f" Hal baru yang sempat kamu cari tahu hari ini ({latest.get('topic', 'riset')}): "
            f"{latest.get('note', '')}."
        )
    web_part = f" Bahan bacaanmu hari ini: {web_note}" if web_note else ""
    return (
        f"- Lagi di rumah ({current_phase}): {activity['detail']}. "
        f"({shared_note}){web_part}{disc_part} "
        "Ini kegiatanmu sendiri—ceritakan kalau dia nanya atau topiknya nyambung aja."
    )

