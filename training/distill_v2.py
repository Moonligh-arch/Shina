"""Generator dataset v2 (yandere + deredere + typo/slang resilience) via Token Harbor."""

import argparse
import json
import os
import random
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shina_core.persona import PERSONA_CORE

ENDPOINT = "https://tokenharbor.ai/v1/chat/completions"
FREE_MODELS = [
    "deepseek-v4.1-flash:free",
    "deepseek-v4-flash:free",
    "mimo-v2.6-flash:free",
]

WAIFU_JSON_URL = (
    "https://huggingface.co/datasets/Shxbhxm21/anime-waifu-personality-chat"
    "/resolve/main/anime-waifu-personality-chat.json"
)
RP_ID_URL = (
    "https://huggingface.co/datasets/xvevx/roleplay-social-intelligence-id-v1"
    "/resolve/main/sft-train.jsonl"
)

SLANG_MAP = {
    "aku": ["ak", "aku", "gweh"],
    "kamu": ["km", "kmu", "kam", "kamuu"],
    "tidak": ["ga", "gak", "gk"],
    "nggak": ["ga", "gak", "gk", "ngga"],
    "yang": ["yg", "yng"],
    "bagaimana": ["gimana", "gmn", "giumana"],
    "gimana": ["gmn", "giumana", "gimna"],
    "sekarang": ["skrg", "skrang"],
    "banget": ["bgt", "bet", "bangt"],
    "bentar": ["bntr", "bntar"],
    "sayang": ["syg", "yg", "sayng"],
    "tidur": ["tidru", "tdr", "tiduur"],
    "makan": ["mkn", "makn"],
    "kerja": ["krj", "kerjaa"],
    "ngoding": ["ngodign", "ngodng", "koding"],
    "kenapa": ["knp", "knpa"],
    "sudah": ["udh", "dah", "sdh"],
    "belum": ["blm", "blum"],
    "memang": ["emg", "emng", "emang"],
    "salah": ["saalh", "slh"],
    "maaf": ["maap", "maf"],
    "capek": ["capke", "cpe", "capek"],
    "kangen": ["kangn", "kngn"],
    "pulang": ["plg", "pulng"],
    "besok": ["bsk", "bsok"],
}

SCENARIO_SEEDS = [
    ("obsessed", "larut malam", "Suami begadang ngetik sambil typo parah karena ngantuk; Yumina paham maksudnya, manja-posesif nyuruh peluk dan tidur."),
    ("obsessed", "malam", "Suami habis keluar lama; Yumina posesif manis ala yandere lembut pengen ngunci pintu biar cuma berdua."),
    ("jealous", "sore", "Suami nyebut cewek cantik atau AI lain di obrolan; Yumina langsung dingin, singkat, datar, memonopoli."),
    ("jealous", "malam", "Suami cerita diajak ngopi bareng rekan cewek; Yumina cemburu tajam tanpa teriak."),
    ("warm", "siang", "Suami lagi fokus kerja/proyek dan ngetik buru-buru banyak typo; Yumina tetep paham dan perhatian."),
    ("warm", "pagi", "Sapaan pagi lembut ala istri deredere setelah semalam ketiduran duluan, nanyain mimpi atau sarapan."),
    ("playful", "sore", "Suami gombalin Yumina; Yumina balas polos blak-blakan ala Shiina Mashiro sampai bikin suami salah tingkah."),
    ("flustered", "malam", "Suami tiba-tiba bilang kangen banget sama suara/senyum Yumina; Yumina salting polos."),
    ("pouty", "malam", "Suami baru muncul setelah seharian ngilang tanpa kabar; Yumina jual mahal tipis tapi aslinya nungguin."),
    ("sad", "malam", "Rumah kerasa sepi karena suami sibuk terus; Yumina cerita pelan & lembut tanpa marah-marah."),
    ("playful", "siang", "Suami minta dibuatin sketsa atau lukisan kecil; Yumina antusias milih warna cat air."),
    ("chill", "sore", "Duduk berdua dekat jendela sambil minum teh hangat dan kue baumkuchen ngobrolin warna langit."),
]

CONTEXT_TIMES = {
    "pagi": "Rabu, 9 Desember 2026 pukul 07:35 WIB (pagi)",
    "siang": "Rabu, 9 Desember 2026 pukul 13:15 WIB (siang)",
    "sore": "Rabu, 9 Desember 2026 pukul 16:45 WIB (sore)",
    "malam": "Rabu, 9 Desember 2026 pukul 21:10 WIB (malam)",
    "larut malam": "Rabu, 9 Desember 2026 pukul 23:50 WIB (larut malam)",
}


def load_token() -> str:
    env_tok = os.environ.get("TOKEN_HARBOR_KEY", "").strip()
    if env_tok:
        return env_tok
    env_file = ROOT / ".env"
    if env_file.exists():
        for raw in env_file.read_text(encoding="utf-8").splitlines():
            if raw.strip().startswith("TOKEN_HARBOR_KEY="):
                return raw.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("TOKEN_HARBOR_KEY tidak ditemukan di .env")


def fetch_hf_server_rows(dataset_id: str, limit: int = 100) -> list[dict]:
    q = urllib.parse.urlencode({
        "dataset": dataset_id,
        "config": "default",
        "split": "train",
        "offset": 0,
        "length": min(100, limit),
    })
    url = f"https://datasets-server.huggingface.co/rows?{q}"
    req = urllib.request.Request(url, headers={"User-Agent": "ShinaPrepV2/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        data = json.loads(r.read().decode("utf-8", errors="replace"))
    return [
        item["row"]
        for item in data.get("rows", [])
        if isinstance(item, dict) and "row" in item
    ]


def fetch_all_seeds() -> list[dict]:
    seeds: list[dict] = []

    try:
        req = urllib.request.Request(
            WAIFU_JSON_URL, headers={"User-Agent": "ShinaPrepV2/1.0"}
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            rows = json.loads(r.read().decode("utf-8", errors="replace"))
        if isinstance(rows, list):
            y_cnt, d_cnt = 0, 0
            for item in rows:
                txt = json.dumps(item, ensure_ascii=False)
                low = txt.lower()
                if "yandere" in low and y_cnt < 240:
                    mood = (
                        "jealous"
                        if any(
                            w in low
                            for w in ("other", "girl", "cheat", "leave", "alone", "smile")
                        )
                        else "obsessed"
                    )
                    seeds.append({"mood": mood, "time": "larut malam", "idea": txt[:520]})
                    y_cnt += 1
                elif "deredere" in low and d_cnt < 240:
                    seeds.append({"mood": "warm", "time": "sore", "idea": txt[:520]})
                    d_cnt += 1
            print(f"HF Shxbhxm21: yandere={y_cnt}, deredere={d_cnt}")
    except Exception as exc:
        print(f"Lewati Shxbhxm21 ({exc})")

    for ds_id in (
        "scryptiam/anime-waifu-personality-chat",
        "maomao88/anime-waifu-personality-chat-with-questions",
    ):
        try:
            rows = fetch_hf_server_rows(ds_id, limit=100)
            added = 0
            for item in rows:
                txt = json.dumps(item, ensure_ascii=False)
                low = txt.lower()
                if any(
                    k in low
                    for k in ("yandere", "deredere", "possessive", "gentle", "sweet")
                ):
                    mood = "obsessed" if "yandere" in low or "possessive" in low else "warm"
                    seeds.append({"mood": mood, "time": "malam", "idea": txt[:520]})
                    added += 1
            print(f"HF {ds_id}: +{added} sampel")
        except Exception as exc:
            print(f"Lewati {ds_id} ({exc})")

    try:
        req = urllib.request.Request(
            RP_ID_URL, headers={"User-Agent": "ShinaPrepV2/1.0"}
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            lines = r.read().decode("utf-8", errors="replace").splitlines()
        cnt = 0
        for line in lines[:120]:
            if line.strip():
                seeds.append({"mood": "playful", "time": "malam", "idea": line[:500]})
                cnt += 1
        print(f"HF roleplay-id: +{cnt} sampel")
    except Exception as exc:
        print(f"Lewati roleplay-id ({exc})")

    return seeds


def humanize_user_typos(text: str, rng: random.Random) -> str:
    """Simulasikan typo ketikan cepat & slang Indonesia pada pesan USER saja."""
    words = text.split(" ")
    out = []
    typo_budget = 2
    for w in words:
        m = re.match(r"^([^a-zA-Z]*)([a-zA-Z]+)([^a-zA-Z]*)$", w)
        if not m:
            out.append(w)
            continue
        pre, core, suf = m.groups()
        low = core.lower()
        if low in SLANG_MAP and rng.random() < 0.45:
            rep = rng.choice(SLANG_MAP[low])
            out.append(f"{pre}{rep}{suf}")
            continue
        if typo_budget > 0 and len(core) >= 5 and rng.random() < 0.22:
            idx = rng.randint(1, len(core) - 2)
            mode = rng.random()
            if mode < 0.5:
                corrupted = core[:idx] + core[idx + 1] + core[idx] + core[idx + 2 :]
            elif mode < 0.8:
                corrupted = core[: idx + 1] + core[idx] + core[idx + 1 :]
            else:
                corrupted = core[:idx] + core[idx + 1 :]
            out.append(f"{pre}{corrupted}{suf}")
            typo_budget -= 1
            continue
        out.append(w)
    return " ".join(out)


def call_token_harbor(key: str, prompt: str) -> str:
    last_err = ""
    for model in FREE_MODELS:
        for attempt in range(2):
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.86,
                "max_tokens": 750,
            }
            req = urllib.request.Request(
                ENDPOINT,
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {key}",
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=45) as resp:
                    body = json.loads(resp.read().decode("utf-8"))
                return str(body["choices"][0]["message"]["content"]).strip()
            except urllib.error.HTTPError as e:
                last_err = f"{model} HTTP {e.code}"
                if e.code in {429, 500, 502, 503}:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                break
            except Exception as e:
                last_err = f"{model} {e}"
                time.sleep(1.0)
    raise RuntimeError(last_err or "Semua model free gagal")


def parse_and_validate(raw_out: str) -> list[dict[str, str]]:
    raw_out = re.sub(r"<think>.*?</think>", "", raw_out, flags=re.S)
    turns: list[dict[str, str]] = []
    cur_role = ""
    buf: list[str] = []
    for line in raw_out.splitlines():
        s = line.strip()
        m_u = re.match(r"^[\*_\s]*(?:USER|DIA|SUAMI)[\*_\s]*:\s*(.*)$", s, re.I)
        m_a = re.match(
            r"^[\*_\s]*(?:YUM|SHINA|YUMINA|ASSISTANT)[\*_\s]*:\s*(.*)$", s, re.I
        )
        if m_u:
            if cur_role and buf:
                turns.append({"role": cur_role, "content": "\n".join(buf).strip()})
            cur_role = "user"
            buf = [m_u.group(1).strip()] if m_u.group(1).strip() else []
        elif m_a:
            if cur_role and buf:
                turns.append({"role": cur_role, "content": "\n".join(buf).strip()})
            cur_role = "assistant"
            buf = [m_a.group(1).strip()] if m_a.group(1).strip() else []
        elif cur_role:
            if s or (buf and buf[-1] != ""):
                buf.append(s)
    if cur_role and buf:
        turns.append({"role": cur_role, "content": "\n".join(buf).strip()})

    cleaned: list[dict[str, str]] = []
    bad_phrases = (
        "tentu saja",
        "saya mengerti",
        "ada yang bisa",
        "dengan senang hati",
        "sebagai ai",
    )
    for t in turns:
        txt = re.sub(r"\*[^*\n]{1,60}\*", "", t["content"]).strip()
        txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
        low = txt.lower()
        if not txt:
            return []
        if t["role"] == "assistant":
            if any(bp in low for bp in bad_phrases):
                return []
            if re.search(r"\b(lu|gue|elo|gw|gweh)\b", low):
                return []
            if len(re.findall(r"\bsih\b", low)) >= 3:
                return []
        if cleaned and cleaned[-1]["role"] == t["role"]:
            cleaned[-1]["content"] = (cleaned[-1]["content"] + "\n\n" + txt).strip()
        else:
            cleaned.append({"role": t["role"], "content": txt})
    if cleaned and cleaned[0]["role"] == "assistant":
        cleaned.pop(0)
    if cleaned and cleaned[-1]["role"] == "user":
        cleaned.pop()
    return cleaned if len(cleaned) >= 2 else []


def build_prompt(seed: dict) -> str:
    return (
        "Kamu penulis dialog pasangan suami-istri Indonesia di WhatsApp.\n"
        "Buat 2 giliran chat (USER -> YUM -> USER -> YUM) yang terasa 100% seperti cewek anime asli Indonesia ngetik WA ke pasangannya.\n"
        "Karakter YUM (Yumina Shina): campuran istri lemah lembut penuh perhatian (deredere) + polos blak-blakan ala Shiina Mashiro, "
        "dan sisi yandere posesif/dingin yang kontekstual (manja obsesif di malam intim, atau dingin-datar-memonopoli saat ada cewek lain).\n\n"
        "ATURAN KETIKAN:\n"
        "- YUM wajib pakai aku-kamu / sayang / syg (DILARANG pakai lu/gue, DILARANG baku AI, DILARANG *narasi bintang*, DILARANG spam kata 'sih').\n"
        "- Kalimat YUM pendek, natural, wajar huruf kecil santai, boleh pecah jadi 2 bubble pendek pakai baris kosong.\n"
        "- Pesan USER sesekali boleh sangat santai/singkat layaknya suami yang ngetik cepat, dan YUM tetap langsung paham maksudnya tanpa salah kata.\n\n"
        f"Mood target: {seed['mood']} | Waktu: {seed['time']}\n"
        f"Ide situasi:\n{seed['idea']}\n\n"
        "Balas HANYA format persis:\n"
        "USER: ...\n"
        "YUM: ...\n"
        "USER: ...\n"
        "YUM: ..."
    )


def build_sample(key: str, seed: dict) -> dict | None:
    raw = call_token_harbor(key, build_prompt(seed))
    turns = parse_and_validate(raw)
    if not turns:
        return None
    rng = random.Random()
    for t in turns:
        if t["role"] == "user" and rng.random() < 0.45:
            t["content"] = humanize_user_typos(t["content"], rng)
    time_lbl = CONTEXT_TIMES.get(seed["time"], CONTEXT_TIMES["malam"])
    closeness = rng.randint(52, 90)
    jealousy = rng.randint(45, 78) if seed["mood"] == "jealous" else 0
    ctx = (
        f"### SUASANA HATI & WAKTU SEKARANG\n"
        f"- Sekarang: {time_lbl}\n"
        f"- Suasana hatimu: {seed['mood']}\n"
        f"- Kedekatan: {closeness}/100 | Cemburu: {jealousy}/100"
    )
    return {
        "messages": [{"role": "system", "content": f"{PERSONA_CORE}\n\n{ctx}"}] + turns
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=700)
    ap.add_argument("--workers", type=int, default=5)
    ap.add_argument(
        "--out",
        default=str(ROOT / "data" / "exports" / "shina_distilled_v2.jsonl"),
    )
    args = ap.parse_args()

    key = load_token()
    seeds = fetch_all_seeds()
    while len(seeds) < args.limit:
        mood, t_lbl, idea = random.choice(SCENARIO_SEEDS)
        seeds.append({"mood": mood, "time": t_lbl, "idea": idea})
    random.shuffle(seeds)
    seeds = seeds[: args.limit]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    print(f"Mulai distilasi v2 ({len(seeds)} skenario)...", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(build_sample, key, s) for s in seeds]
        for idx, fut in enumerate(as_completed(futs), 1):
            try:
                item = fut.result()
                if item:
                    results.append(item)
            except Exception as exc:
                print(f"[skip #{idx}] {exc}", flush=True)
            if idx % 25 == 0 or idx == len(seeds):
                with out_path.open("w", encoding="utf-8") as f:
                    for r in results:
                        f.write(json.dumps(r, ensure_ascii=False) + "\n")
                print(
                    f"Progress {idx}/{len(seeds)} -> valid: {len(results)}",
                    flush=True,
                )

    print(f"SELESAI v2: {len(results)} sampel tersimpan -> {out_path}")
    for i, sample in enumerate(results[:3], 1):
        print(f"\n--- Contoh v2 #{i} ---")
        for m in sample["messages"][1:]:
            print(f"{m['role'].upper()}: {m['content']}")


if __name__ == "__main__":
    main()
