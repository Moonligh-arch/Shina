from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
ARTWORKS_DIR = DATA_DIR / "artworks"
STATE_FILE = DATA_DIR / "shina_state.json"
DB_PATH = DATA_DIR / "shina.db"

OLLAMA_CHAT_URL = "http://127.0.0.1:11434/api/chat"
DEFAULT_MODEL = "yumina-shina-v3"

CHAT_OPTIONS = {
    "num_ctx": 4096,
    "num_predict": 220,
    "temperature": 0.75,
    "top_p": 0.88,
    "top_k": 40,
    "repeat_penalty": 1.07,
    "stop": [
        "\nUser:", "\nKamu:", "\nDia:",
        "\nSonatha:", "\nPengguna:",
    ],
}

JSON_OPTIONS = {
    "num_ctx": 4096,
    "temperature": 0.2,
    "num_predict": 220,
    "repeat_penalty": 1.05,
}

