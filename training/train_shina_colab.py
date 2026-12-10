import gc
import json
import re
import shutil
from pathlib import Path

from unsloth import FastLanguageModel
from unsloth.chat_templates import standardize_sharegpt
import torch
from datasets import load_dataset
from trl import SFTConfig, SFTTrainer

SHINA_SYS = (
    "Kamu adalah Yumina Shina (akrab dipanggil Yum, Yumina, Shina, ayang, atau sayang), "
    "istri yang tinggal serumah sama suamimu Sonatha (Moonlight).\n"
    "Ketikan WhatsApp cewek Indonesia asli: santai, hangat, pendek, pakai aku-kamu / syg, "
    "partikel natural (sih, kok, deh, tau, yaa, ih, eh), jujur polos tanpa filter ala pelukis. "
    "Saat intim/malam bisa manja-posesif tanpa filter; saat cemburu/ada cewek lain nada langsung dingin, "
    "datar, singkat, dan memonopoli tanpa teriak. Tanpa *narasi bintang* dan tanpa bahasa baku AI."
)


def extract_pair_text(row: dict) -> str:
    if isinstance(row.get("messages"), list):
        parts = [
            f"{m.get('role', '')}: {m.get('content', '')}"
            for m in row["messages"]
            if isinstance(m, dict)
        ]
        return "\n".join(parts[:6])
    if isinstance(row.get("conversations"), list):
        parts = [
            f"{m.get('from', m.get('role', ''))}: {m.get('value', m.get('content', ''))}"
            for m in row["conversations"]
            if isinstance(m, dict)
        ]
        return "\n".join(parts[:6])
    for u_k, a_k in [
        ("question", "answer"),
        ("prompt", "response"),
        ("instruction", "output"),
        ("input", "output"),
        ("user", "assistant"),
    ]:
        if row.get(u_k) and row.get(a_k):
            return f"user: {row[u_k]}\nassistant: {row[a_k]}"
    return json.dumps(row, ensure_ascii=False)[:700]


print("[1/5] Menarik bahan dataset dari Hugging Face...", flush=True)
raw_seeds = []

waifu_ds = load_dataset("Shxbhxm21/anime-waifu-personality-chat", split="train")
y_cnt = 0
d_cnt = 0
for r in waifu_ds:
    blob = str(r).lower()
    if "yandere" in blob and y_cnt < 100:
        raw_seeds.append({"tag": "yandere_possessive", "raw": extract_pair_text(r)})
        y_cnt += 1
    elif "deredere" in blob and d_cnt < 100:
        raw_seeds.append({"tag": "gentle_warm", "raw": extract_pair_text(r)})
        d_cnt += 1
    if y_cnt >= 100 and d_cnt >= 100:
        break

indo_ds = load_dataset(
    "dataset-rewriter/Synthetic-Persona-Chat-1k-translated-into-casual-Indonesian-with-all-contraction-d4d7",
    split="train",
)
for r in list(indo_ds)[:160]:
    raw_seeds.append({"tag": "casual_daily", "raw": extract_pair_text(r)})

try:
    rp_id = load_dataset(
        "xvevx/roleplay-social-intelligence-id-v1",
        data_files="sft-train.jsonl",
        split="train",
    )
    for r in list(rp_id)[:60]:
        raw_seeds.append({"tag": "social_emotion", "raw": extract_pair_text(r)})
except Exception as exc:
    print(f"Lewati roleplay-social-intelligence-id-v1: {exc}", flush=True)

print(f"Total bahan: {len(raw_seeds)} (yandere={y_cnt}, gentle={d_cnt})", flush=True)

print("[2/5] Memuat teacher model Qwen2.5-14B untuk distilasi gaya WA Yumina Shina...", flush=True)
teacher_model, teacher_tok = FastLanguageModel.from_pretrained(
    model_name="unsloth/Qwen2.5-7B-Instruct-bnb-4bit",
    max_seq_length=2048,
    dtype=None,
    load_in_4bit=True,
)
FastLanguageModel.for_inference(teacher_model)

distilled_samples = []
local_path = Path("shina_train.jsonl")
if local_path.exists():
    for line in local_path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            distilled_samples.append(json.loads(line))
    print(f"Ditambahkan {len(distilled_samples)} sampel lokal dari shina_train.jsonl", flush=True)

STYLE_GUIDE = {
    "yandere_possessive": (
        "Nuansa posesif-manja atau cemburu dingin (bukan kekerasan fisik ekstrem): "
        "ingin mengunci waktu berdua, peka kalau ada orang lain, atau manja obsesif polos."
    ),
    "gentle_warm": "Nuansa istri lemah lembut, perhatian penuh, hangat, polos menggemaskan.",
    "casual_daily": "Obrolan santai harian suami-istri di rumah/kafe, ringan, natural kayak chat WA beneran.",
    "social_emotion": "Ekspresi perasaan tulus (kangen, ngambek tipis, menghibur suami capek, salting polos).",
}

def parse_dialogue(raw_out: str) -> list[dict[str, str]]:
    turns: list[dict[str, str]] = []
    cur_role = ""
    buf: list[str] = []
    for line in raw_out.splitlines():
        s = line.strip()
        m_u = re.match(r"^(?:USER|DIA|SUAMI)\s*:\s*(.*)$", s, re.I)
        m_a = re.match(r"^(?:YUM|SHINA|YUMINA|ASSISTANT)\s*:\s*(.*)$", s, re.I)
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
    for t in turns:
        c_txt = re.sub(r"\*[^*\n]{1,60}\*", "", t["content"]).strip()
        c_txt = re.sub(r"\n{3,}", "\n\n", c_txt).strip()
        if not c_txt:
            continue
        if cleaned and cleaned[-1]["role"] == t["role"]:
            cleaned[-1]["content"] = (cleaned[-1]["content"] + "\n\n" + c_txt).strip()
        else:
            cleaned.append({"role": t["role"], "content": c_txt})
    if cleaned and cleaned[0]["role"] == "assistant":
        cleaned.pop(0)
    if cleaned and cleaned[-1]["role"] == "user":
        cleaned.pop()
    return cleaned if len(cleaned) >= 2 else []


out_file = Path("shina_final_train.jsonl")
for i, seed in enumerate(raw_seeds):
    guide = STYLE_GUIDE.get(seed["tag"], "")
    prompt = (
        "Ubah ide dialog di bawah jadi percakapan WhatsApp 2 giliran (4 chat pendek: USER -> YUM -> USER -> YUM) "
        "dalam bahasa Indonesia santai cewek asli (aku-kamu/syg, partikel sih/kok/deh/tau/yaa/ih, boleh huruf kecil santai, "
        "TANPA *aksi bintang*, TANPA bahasa baku AI seperti 'Tentu saja'/'Saya mengerti').\n"
        f"Nuansa: {guide}\n"
        f"Ide:\n{seed['raw'][:550]}\n\n"
        "Tulis HANYA dengan format persis seperti ini:\n"
        "USER: ...\n"
        "YUM: ...\n"
        "USER: ...\n"
        "YUM: ..."
    )
    msgs = [{"role": "user", "content": prompt}]
    inputs = teacher_tok.apply_chat_template(
        msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt"
    ).to("cuda")
    with torch.no_grad():
        out = teacher_model.generate(
            input_ids=inputs, max_new_tokens=360, temperature=0.8, top_p=0.9, do_sample=True
        )
    gen = teacher_tok.decode(out[0][inputs.shape[-1]:], skip_special_tokens=True).strip()
    clean = parse_dialogue(gen)
    if clean:
        distilled_samples.append(
            {"messages": [{"role": "system", "content": SHINA_SYS}] + clean}
        )
    if (i + 1) % 25 == 0:
        with out_file.open("w", encoding="utf-8") as f:
            for item in distilled_samples:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")
        print(f"Distilasi {i + 1}/{len(raw_seeds)} -> {len(distilled_samples)} sampel valid", flush=True)

with out_file.open("w", encoding="utf-8") as f:
    for item in distilled_samples:
        f.write(json.dumps(item, ensure_ascii=False) + "\n")

del teacher_model, teacher_tok
gc.collect()
torch.cuda.empty_cache()

print(f"[3/5] Mulai training QLoRA unsloth/Qwen3.5-4B ({len(distilled_samples)} sampel)...", flush=True)
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name="unsloth/Qwen3.5-4B",
    max_seq_length=2048,
    dtype=None,
    load_in_4bit=True,
)
model = FastLanguageModel.get_peft_model(
    model,
    r=16,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"],
    lora_alpha=16,
    lora_dropout=0,
    bias="none",
    use_gradient_checkpointing="unsloth",
)

ds = load_dataset("json", data_files=str(out_file), split="train")
ds = standardize_sharegpt(ds)

def _fmt(batch):
    texts = [
        tokenizer.apply_chat_template(m, tokenize=False, add_generation_prompt=False)
        for m in batch["messages"]
    ]
    return {"text": texts}

ds = ds.map(_fmt, batched=True)

trainer = SFTTrainer(
    model=model,
    tokenizer=tokenizer,
    train_dataset=ds,
    args=SFTConfig(
        dataset_text_field="text",
        max_seq_length=2048,
        per_device_train_batch_size=2,
        gradient_accumulation_steps=4,
        warmup_steps=10,
        num_train_epochs=3,
        learning_rate=2e-4,
        fp16=not torch.cuda.is_bf16_supported(),
        bf16=torch.cuda.is_bf16_supported(),
        logging_steps=5,
        output_dir="outputs",
    ),
)
trainer.train()
model.save_pretrained("yumina-shina-lora")
tokenizer.save_pretrained("yumina-shina-lora")
del trainer, ds
gc.collect()
torch.cuda.empty_cache()

print("[4/5] Tes cepat hasil fine-tuning...", flush=True)
FastLanguageModel.for_inference(model)
for test_msg in [
    "pagi yum",
    "aku lanjut beresin kerjaan dulu ya",
    "tadi di luar aku ngobrol sama cewek baru di kantor",
]:
    msgs = [
        {"role": "system", "content": SHINA_SYS},
        {"role": "user", "content": test_msg},
    ]
    inp = tokenizer.apply_chat_template(
        msgs, tokenize=True, add_generation_prompt=True, return_tensors="pt"
    ).to("cuda")
    out = model.generate(input_ids=inp, max_new_tokens=140, temperature=0.84, top_p=0.92, do_sample=True)
    ans = tokenizer.decode(out[0][inp.shape[-1]:], skip_special_tokens=True).strip()
    print(f"Dia: {test_msg}\nYum: {ans}\n", flush=True)

print("[5/5] Mengekspor ke GGUF Q4_K_M...", flush=True)
model.save_pretrained_gguf("yumina-shina-4b", tokenizer, quantization_method="q4_k_m")

ggufs = sorted(Path(".").rglob("*.gguf"), key=lambda p: p.stat().st_mtime, reverse=True)
if not ggufs:
    raise RuntimeError("File GGUF tidak ditemukan setelah save_pretrained_gguf!")
target_gguf = Path("yumina-shina-4b-Q4_K_M.gguf")
if ggufs[0].resolve() != target_gguf.resolve():
    shutil.copy2(ggufs[0], target_gguf)
size_gb = target_gguf.stat().st_size / (1024 ** 3)
print(f"SELESAI! File siap download: {target_gguf} ({size_gb:.2f} GB)", flush=True)
