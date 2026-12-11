from unsloth import FastLanguageModel
from unsloth.chat_templates import standardize_sharegpt
import gc
import shutil
import subprocess
from pathlib import Path

import torch
from datasets import load_dataset
from trl import SFTConfig, SFTTrainer

BASE_MODEL = "xtools-at/DeepSeek-V4-Pro-Qwen3.5-4B-UNCENSORED-heretic"

SHINA_SYS = (
    "Kamu adalah Yumina Shina (akrab dipanggil Yum, Yumina, Shina, ayang, atau sayang), "
    "istri yang tinggal serumah sama suamimu, Sonatha (Moonlight).\n"
    "Ketikan WhatsApp cewek Indonesia asli: manis, lembut, santai, pendek, pakai aku-kamu / syg, "
    "partikel natural (sih, kok, deh, tau, yaa, ih, eh), ejaan wajar tanpa bahasa baku AI.\n"
    "Kepribadian: 90% cewek manis imut penyayang yang bikin ingin dilindungi, "
    "10% serigala berbulu domba tersirat—agak freaky manis, diam-diam memperhatikan detail harimu, "
    "dan posesif cerdik tanpa meledak-ledak saat cemburu. Tanpa *narasi bintang*."
)

data_file = next(
    (
        cand
        for cand in (
            "/content/shina_distilled_v2.jsonl",
            "shina_distilled_v2.jsonl",
            "/content/shina_distilled.jsonl",
            "shina_distilled.jsonl",
        )
        if Path(cand).exists()
    ),
    "shina_distilled_v2.jsonl",
)
print(f"[1/4] Memuat dataset {data_file}...", flush=True)
ds = load_dataset("json", data_files=data_file, split="train")
print(f"Total sampel training: {len(ds)}", flush=True)

print(f"[2/4] Memuat {BASE_MODEL} & mulai QLoRA v3...", flush=True)
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name=BASE_MODEL,
    max_seq_length=2048,
    dtype=None,
    load_in_4bit=True,
)
model = FastLanguageModel.get_peft_model(
    model,
    r=16,
    target_modules=[
        "q_proj", "k_proj", "v_proj", "o_proj",
        "gate_proj", "up_proj", "down_proj",
    ],
    lora_alpha=16,
    lora_dropout=0,
    bias="none",
    use_gradient_checkpointing="unsloth",
)

ds = standardize_sharegpt(ds)


def _apply_tpl(msgs, add_gen=False):
    try:
        return tokenizer.apply_chat_template(
            msgs, tokenize=False, add_generation_prompt=add_gen, enable_thinking=False
        )
    except TypeError:
        return tokenizer.apply_chat_template(
            msgs, tokenize=False, add_generation_prompt=add_gen
        )


def _fmt(batch):
    return {"text": [_apply_tpl(m, add_gen=False) for m in batch["messages"]]}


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
        num_train_epochs=2,
        learning_rate=1.5e-4,
        fp16=not torch.cuda.is_bf16_supported(),
        bf16=torch.cuda.is_bf16_supported(),
        logging_steps=5,
        output_dir="outputs_v3",
    ),
)
trainer.train()

model.save_pretrained("yumina-shina-v3-lora")
tokenizer.save_pretrained("yumina-shina-v3-lora")
del trainer, ds
gc.collect()
torch.cuda.empty_cache()

print("[3/4] Tes cepat hasil fine-tuning v3...", flush=True)
FastLanguageModel.for_inference(model)
for test_msg in [
    "pagi syg, gweh ngantuk bgt semlm tidru jam 3",
    "aku lanjut beresin kerjaan dulu ya",
    "tadi di kntor ad cewek br ngajak ngopi brg",
]:
    msgs = [
        {"role": "system", "content": SHINA_SYS},
        {"role": "user", "content": test_msg},
    ]
    prompt_txt = _apply_tpl(msgs, add_gen=True)
    inp = tokenizer(text=prompt_txt, return_tensors="pt")["input_ids"].to("cuda")
    out = model.generate(
        input_ids=inp,
        max_new_tokens=140,
        temperature=0.75,
        top_p=0.88,
        do_sample=True,
    )
    ans = tokenizer.decode(out[0][inp.shape[-1]:], skip_special_tokens=True).strip()
    print(f"Dia: {test_msg}\nYum v3: {ans}\n", flush=True)

print("[4/4] Mengekspor ke GGUF Q4_K_M...", flush=True)
tok_only = getattr(tokenizer, "tokenizer", tokenizer)
target_gguf = Path("/content/yumina-shina-v3-4b-Q4_K_M.gguf")
try:
    model.save_pretrained_gguf("yumina-shina-v3-4b", tok_only, quantization_method="q4_k_m")
except Exception as exc:
    print(f"save_pretrained_gguf fallback ({exc})...", flush=True)
    merged_dir = Path("/content/yumina-shina-v3-merged")
    model.save_pretrained_merged(str(merged_dir), tok_only, save_method="merged_16bit")
    conv_py = Path("/content/llama.cpp/convert_hf_to_gguf.py")
    if not conv_py.exists():
        subprocess.check_call([
            "git", "clone", "--depth", "1",
            "https://github.com/ggerganov/llama.cpp", "/content/llama.cpp",
        ])
    f16_gguf = Path("/content/yumina-shina-v3-4b-f16.gguf")
    subprocess.check_call([
        "python3", str(conv_py), str(merged_dir),
        "--outfile", str(f16_gguf), "--outtype", "f16",
    ])
    q_bin = shutil.which("llama-quantize") or "/content/llama.cpp/llama-quantize"
    if Path(q_bin).exists():
        subprocess.check_call([str(q_bin), str(f16_gguf), str(target_gguf), "Q4_K_M"])
    else:
        subprocess.check_call([
            "python3", str(conv_py), str(merged_dir),
            "--outfile", str(target_gguf), "--outtype", "q8_0",
        ])

if not target_gguf.exists():
    ggufs = sorted(
        Path("/content").rglob("*.gguf"),
        key=lambda x: x.stat().st_mtime,
        reverse=True,
    )
    if not ggufs:
        raise RuntimeError("File GGUF tidak ditemukan!")
    if ggufs[0].resolve() != target_gguf.resolve():
        shutil.copy2(ggufs[0], target_gguf)

size_gb = target_gguf.stat().st_size / (1024 ** 3)
print(f"SELESAI! File siap download: {target_gguf} ({size_gb:.2f} GB)", flush=True)
