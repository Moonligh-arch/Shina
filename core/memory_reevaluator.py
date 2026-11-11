import json
import urllib.request


class MemoryReEvaluator:
    OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
    MODEL = "qwen3.5:4b"

    def reevaluate(self, memory_content, previous_training_value):
        prompt = f"""
Kamu adalah Memory Re-Evaluator untuk AI companion bernama Yumina.

Tugasmu adalah menilai apakah sebuah data yang sebelumnya digunakan
untuk training Yumina masih memiliki nilai untuk training di masa depan.

Data memory:
{memory_content}

Training value sebelumnya:
{previous_training_value}

Nilai data berdasarkan:
- pengaruh terhadap identitas Yumina
- pengaruh terhadap kepribadian Yumina
- pengaruh terhadap cara Yumina berinteraksi
- preferensi pengguna yang masih relevan
- informasi yang berguna untuk membentuk perilaku Yumina

Jika data masih penting:
- decision harus "retain"
- berikan training_value baru antara 1 sampai 100

Jika data sudah tidak penting:
- decision harus "delete"
- training_value harus 0

Berikan hasil HANYA dalam JSON:

{{
    "decision": "retain",
    "training_value": 50,
    "reason": "alasan singkat"
}}
"""

        payload = {
            "model": self.MODEL,
            "messages": [
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            "think": False,
            "format": "json",
            "stream": False,
            "keep_alive": "5m",
            "options": {
                "num_ctx": 2048
            }
        }

        request = urllib.request.Request(
            self.OLLAMA_URL,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json"
            },
            method="POST"
        )

        with urllib.request.urlopen(request, timeout=600) as response:
            result = json.loads(response.read().decode("utf-8"))

        content = result["message"]["content"]
        evaluation = json.loads(content)

        decision = evaluation["decision"]
        training_value = int(evaluation["training_value"])
        reason = evaluation["reason"]

        if decision not in {"retain", "delete"}:
            raise ValueError("Decision re-evaluator tidak valid.")

        if decision == "delete":
            training_value = 0

        if decision == "retain" and not 1 <= training_value <= 100:
            raise ValueError("Training value re-evaluator harus 1-100.")

        return {
            "decision": decision,
            "training_value": training_value,
            "reason": reason
        }