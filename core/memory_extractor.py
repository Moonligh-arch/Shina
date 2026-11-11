import json
import urllib.request
import urllib.error


OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3.5:4b"


class MemoryExtractor:
    def __init__(self):
        self.model = MODEL

    def extract(self, user_message):
        prompt = f"""
Tugas kamu adalah menentukan apakah pesan pengguna
mengandung informasi yang layak disimpan sebagai memory
jangka panjang atau sementara.

Simpan informasi seperti:
- identitas pengguna
- nama atau panggilan
- preferensi yang relatif menetap
- kebiasaan penting
- proyek yang berlangsung cukup lama
- tujuan jangka panjang
- informasi yang kemungkinan berguna pada percakapan mendatang

JANGAN simpan:
- sapaan biasa
- pertanyaan biasa
- candaan
- emosi sesaat
- informasi yang hanya berlaku sebentar
- jadwal atau kejadian yang hanya berlaku dalam waktu sangat dekat
- informasi yang tidak berguna pada percakapan mendatang

Pesan pengguna:
"{user_message}"

Tentukan apakah informasi tersebut layak disimpan.

Jika tidak layak:

{{
    "should_remember": false
}}

Jika layak:

{{
    "should_remember": true,
    "content": "informasi yang diringkas secara singkat dan jelas",
    "category": "identity|preference|habit|project|goal|general",
    "importance": 1,
    "layer": "short|mid|long"
}}

Aturan layer:

short:
- informasi yang hanya relevan dalam waktu sangat dekat
- biasanya berlaku sekitar satu hari
- contoh: agenda hari ini, kondisi sementara, kebutuhan percakapan saat ini

mid:
- informasi yang relevan selama beberapa hari sampai beberapa minggu
- biasanya berkaitan dengan aktivitas atau proyek yang sedang berjalan
- contoh: tugas yang sedang dikerjakan minggu ini

long:
- informasi yang kemungkinan tetap relevan dalam jangka panjang
- identitas, preferensi menetap, kebiasaan penting, proyek jangka panjang,
  atau tujuan yang tidak cepat berubah
- contoh: nama pengguna, program studi, preferensi komunikasi

Gunakan layer berdasarkan DURASI RELEVANSI informasi,
bukan berdasarkan seberapa penting informasi tersebut.

Nilai importance:
1 = rendah
2 = cukup rendah
3 = sedang
4 = penting
5 = sangat penting

Balas HANYA dengan JSON valid.
Jangan menambahkan markdown.
Jangan menambahkan penjelasan di luar JSON.
""".strip()

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "stream": False,
            "think": False,
            "keep_alive": "5m",
            "format": "json",
            "options": {
                "num_ctx": 2048
            }
        }

        data = json.dumps(payload).encode("utf-8")

        request = urllib.request.Request(
            OLLAMA_URL,
            data=data,
            headers={
                "Content-Type": "application/json"
            },
            method="POST"
        )

        try:
            with urllib.request.urlopen(
                request,
                timeout=120
            ) as response:

                result = json.loads(
                    response.read().decode("utf-8")
                )

            message = result.get("message", {})
            content = message.get("content", "").strip()

            if not content:
                return None

            extracted = json.loads(content)

            if not extracted.get(
                "should_remember",
                False
            ):
                return None

            memory_content = extracted.get(
                "content",
                ""
            ).strip()

            if not memory_content:
                return None

            category = extracted.get(
                "category",
                "general"
            )

            importance = extracted.get(
                "importance",
                1
            )

            layer = extracted.get(
                "layer",
                "long"
            )

            try:
                importance = int(importance)
            except (TypeError, ValueError):
                importance = 1

            importance = max(
                1,
                min(5, importance)
            )

            allowed_categories = {
                "identity",
                "preference",
                "habit",
                "project",
                "goal",
                "general"
            }

            if category not in allowed_categories:
                category = "general"

            allowed_layers = {
                "short",
                "mid",
                "long"
            }

            if layer not in allowed_layers:
                layer = "long"

            return {
                "content": memory_content,
                "category": category,
                "importance": importance,
                "layer": layer
            }

        except (
            urllib.error.URLError,
            TimeoutError,
            json.JSONDecodeError
        ):
            return None

        except Exception:
            return None