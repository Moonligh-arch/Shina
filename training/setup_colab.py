import subprocess
import sys

pkgs = [
    "unsloth[colab-new] @ git+https://github.com/unslothai/unsloth.git",
    "datasets",
    "huggingface_hub",
]
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", *pkgs])
subprocess.check_call([
    sys.executable, "-m", "pip", "install", "-q", "--no-deps",
    "xformers", "trl", "peft", "accelerate", "bitsandbytes",
])
print("OK: Unsloth & dependensi terpasang. Restart kernel sebelum mulai training.", flush=True)
