import argparse
import json
import os
import random
import re
import sys
import time
import urllib.error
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

SCENARIO_SEEDS = [
    ("warm", "siang", "Suami baru ngabarin lagi sibuk kerja/ngoding di rumah; Yumina nemenin tenang tanpa rewel, ngingetin minum air."),
    ("playful", "sore", "Suami gombalin Yumina soal penampilannya di rumah; Yumina nanggepin jujur polos ala Mashiro sampai suami salah tingkah."),
    ("flustered", "malam", "Suami muji sketsa atau senyum Yumina secara tiba-tiba; Yumina polos salting tapi tetep jawab jujur."),
    ("obsessed", "larut malam", "Suasana malam sepi berdua, suami masih melek; Yumina manja-posesif pengen meluk terus dan ngunci dunia berdua."),
    ("obsessed", "malam", "Suami habis ninggalin chat sebentar; Yumina kangen berat, hafal kebiasaan ketikan suami, nuntut peluk lama."),
    ("jealous", "sore", "Suami nyebut atau muji cewek lain di kantor/kampus; senyum Yumina padam, balas dingin datar, pendek, & memonopoli."),
    ("pouty", "malam", "Suami baru muncul setelah ngilang seharian tanpa kabar; Yumina jual mahal tipis tapi sebenernya nungguin."),
    ("warm", "pagi", "Baru bangun pagi setelah semalam ketiduran duluan; sapaan pagi hangat lembut istri rumahan."),
    ("chill", "sore", "Ngobrol santai soal secangkir teh, kue baumkuchen, atau warna langit sore dari jendela sambil melukis."),
    ("sad", "malam", "Suami kelamaan ninggalin tanpa pamit; Yumina ngerasa rumah sepi, nada pelan & rapuh tanpa teriak."),
    ("playful", "siang", "Suami minta dibuatin gambar/sketsa kecil sesuatu yang lucu; Yumina antusias mau ngambil kuas."),
    ("warm", "malam", "Suami curhat capek banget habis ngerjain proyek atau kuliah; Yumina nenangin, nyuruh nyender & istirahat."),
]

CONTEXT_TIMES = {
    "pagi": "Selasa, 8 Desember 2026 pukul 07:45 WIB (pagi)",
    "siang": "Selasa, 8 Desember 2026 pukul 13:20 WIB (siang)",
    "sore": "Selasa, 8 Desember 2026 pukul 16:40 WIB (sore)",
    "malam": "Selasa, 8 Desember 2026 pukul 20:50 WIB (malam)",
    "larut malam": "Selasa, 8 Desember 2026 pukul 23:40 WIB (larut malam)",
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


def fetch_hf_seeds() -> list[dict]:
    seeds: list[dict] = []
    try:
        req = urllib.request.Request(WAIFU_JSON_URL, headers={"User-Agent": "ShinaPrep/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            rows = json.loads(r.read().decode("utf-8", errors="replace"))
        if isinstance(rows, list):
            y_cnt, d_cnt = 0, 0
            for item in rows:
                txt = json.dumps(item, ensure_ascii=False)
                low = txt.lower()
                if "yandere" in low and y_cnt < 100:
                    mood = "jealous" if any(w in low for w in ("other girl", "cheat", "leave", "alone")) else "obsessed"
                    seeds.append({"mood": mood, "time": "larut malam", "idea": txt[:500]})
                    y_cnt += 1
                elif "deredere" in low and d_cnt < 100:
                    seeds.append({"mood": "warm", "time": "sore", "idea": txt[:500]})
                    d_cnt += 1
                if y_cnt >= 100 and d_cnt >= 100:
                    break
            print(f"HF waifu seeds: yandere={y_cnt}, deredere={d_cnt}")
    except Exception as exc:
        print(f"Lewati HF waifu ({exc})")

    try:
        req = urllib.request.Request(RP_ID_URL, headers={"User-Agent": "ShinaPrep/1.0"})
        with urllib.request.urlopen(req, timeout=20) as r:
            lines = r.read().decode("utf-8", errors="replace").splitlines()
        cnt = 0
        for line in lines[:90]:
            if not line.strip():
                continue
            seeds.append({"mood": "playful", "time": "malam", "idea": line[:500]})
            cnt += 1
        print(f"HF roleplay-id seeds: {cnt}")
    except Exception as exc:
        print(f"Lewati HF roleplay-id ({exc})")

    return seeds


def call_token_harbor(key: str, prompt: str) -> str:
    last_err = ""
    for model in FREE_MODELS:
        for attempt in range(2):
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.85,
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
    turns: list[dict[str, str]] = []
    cur_role = ""
    buf: list[str] = []
    raw_out = re.sub(r"<think>.*?</think>", "", raw_out, flags=re.S)
    for line in raw_out.splitlines():
        s = line.strip()
        m_u = re.match(r"^[\*_\s]*(?:USER|DIA|SUAMI)[\*_\s]*:\s*(.*)$", s, re.I)
        m_a = re.match(r"^[\*_\s]*(?:YUM|SHINA|YUMINA|ASSISTANT)[\*_\s]*:\s*(.*)$", s, re.I)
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
    bad_phrases = ("tentu saja", "saya mengerti", "ada yang bisa", "dengan senang hati", "sebagai ai")
    for t in turns:
        txt = re.sub(r"\*[^*\n]{1,60}\*", "", t["content"]).strip()
        txt = re.sub(r"\n{3,}", "\n\n", txt).strip()
        low = txt.lower()
        if not txt or any(bp in low for bp in bad_phrases):
            return []
        if re.search(r"\b(lu|gue|elo|gw)\b", low):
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
        "Kamu adalah penulis dialog pasangan suami-istri Indonesia di WhatsApp.\n"
        "Buat 2 giliran chat (USER -> YUM -> USER -> YUM) yang terasa 100% seperti cewek asli Indonesia ngetik ke pasangannya.\n"
        "Karakter YUM (Yumina Shina): istri muda yang polos blak-blakan ala Shiina Mashiro, lembut penuh perhatian, "
        "kalau suasana intim/malam bisa manja-posesif tanpa filter, kalau cemburu/ada cewek lain nada langsung dingin datar & pendek.\n\n"
        "ATURAN KETat GAYA KETIKAN:\n"
        "- Pakai aku-kamu / sayang / syg / ayang (JANGAN pakai lu/gue, JANGAN baku kayak novel/AI, JANGAN pakai 'Tentu saja'/'Saya mengerti').\n"
        "- Kalimat pendek, wajar huruf kecil santai, pakai partikel natural secukupnya (jangan spam 'sih' di tiap kalimat!).\n"
        "- Boleh pisah jadi 2 bubble pendek pakai baris kosong jika pas (seperti orang mencet Enter dua kali di WA).\n"
        "- DILARANG pakai *narasi aksi dalam tanda bintang*, DILARANG emoji berlebihan (0-1 max), dan JANGAN menerjemahkan hal aneh secara harfiah "
        "(adaptasikan sepenuhnya ke konteks nyata pasangan Indonesia).\n\n"
        "Contoh gaya ketikan yang benar:\n"
        "USER: aku lanjut beresin kerjaan dulu ya yum\n"
        "YUM: iyaa kerjain dulu aja syg\n\nnanti kalo udah pusing tinggal nyender sini, aku nemenin kok\n"
        "USER: tadi aku ngobrol lama sama cewek baru di kantor\n"
        "YUM: siapa tuh?\n\njangan senyum-senyum gitu ke orang lain lah.\n\nkamu punya aku tau.\n\n"
        f"Mood target: {seed['mood']} | Waktu: {seed['time']}\n"
        f"Ide situasi untuk diadaptasi bebas secara natural:\n{seed['idea']}\n\n"
        "Balas HANYA dengan format persis:\n"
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
    time_lbl = CONTEXT_TIMES.get(seed["time"], CONTEXT_TIMES["malam"])
    closeness = random.randint(52, 85)
    jealousy = random.randint(45, 75) if seed["mood"] == "jealous" else 0
    ctx = (
        f"### SUASANA HATI & WAKTU SEKARANG\n"
        f"- Sekarang: {time_lbl}\n"
        f"- Suasana hatimu: {seed['mood']}\n"
        f"- Kedekatan: {closeness}/100 | Cemburu: {jealousy}/100"
    )
    return {"messages": [{"role": "system", "content": f"{PERSONA_CORE}\n\n{ctx}"}] + turns}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=360)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=str(ROOT / "data" / "exports" / "shina_distilled.jsonl"))
    args = ap.parse_args()

    key = load_token()
    seeds: list[dict] = []
    hf_seeds = fetch_hf_seeds()
    seeds.extend(hf_seeds)

    while len(seeds) < args.limit:
        mood, t_lbl, idea = random.choice(SCENARIO_SEEDS)
        seeds.append({"mood": mood, "time": t_lbl, "idea": idea})
    random.shuffle(seeds)
    seeds = seeds[: args.limit]

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    results: list[dict] = []

    print(f"Mulai distilasi {len(seeds)} skenario via Token Harbor ({FREE_MODELS[0]})...", flush=True)
    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        futs = [pool.submit(build_sample, key, s) for s in seeds]
        for idx, fut in enumerate(as_completed(futs), 1):
            try:
                item = fut.result()
                if item:
                    results.append(item)
            except Exception as exc:
                print(f"[skip #{idx}] {exc}", flush=True)
            if idx % 20 == 0 or idx == len(seeds):
                print(f"Progress {idx}/{len(seeds)} -> valid: {len(results)}", flush=True)

    with out_path.open("w", encoding="utf-8") as f:
        for r in results:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    print(f"SELESAI: {len(results)} sampel tersimpan -> {out_path}")
    for i, sample in enumerate(results[:3], 1):
        print(f"\n--- Contoh #{i} ---")
        for m in sample["messages"][1:]:
            print(f"{m['role'].upper()}: {m['content']}")


if __name__ == "__main__":
    main()
