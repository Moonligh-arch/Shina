import json
import urllib.request


class MemoryEvaluator:

    OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
    MODEL = "qwen3.5:4b"

    def evaluate(self, memory_content):
        prompt = f"""
Kamu adalah Memory Evaluator untuk AI companion bernama Yumina.

Tugasmu adalah menilai seberapa bernilai sebuah memory
untuk proses training jangka panjang Yumina.

Memory yang harus dinilai:

"{memory_content}"

Nilai training_value berada pada rentang 1 sampai 100.

Pertimbangkan terutama:
1. Apakah memory membentuk identitas Yumina?
2. Apakah memory penting untuk memahami pengguna?
3. Apakah memory memengaruhi cara Yumina berinteraksi dengan pengguna?
4. Apakah memory berkaitan dengan preferensi, kebiasaan,
   tujuan, proyek, atau hubungan jangka panjang?
5. Apakah memory akan membuat perilaku atau respons Yumina
   menjadi lebih konsisten dan relevan?

Gunakan nilai rendah untuk informasi yang tidak terlalu
berpengaruh terhadap perilaku atau pemahaman Yumina.

Gunakan nilai tinggi untuk informasi yang sangat penting
terhadap identitas, hubungan, pemahaman pengguna,
atau perilaku Yumina.

Berikan hasil HANYA dalam JSON dengan format:

{{
    "training_value": 1,
    "evaluation_reason": "alasan singkat"
}}

training_value harus berupa integer 1 sampai 100.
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
            result = json.loads(
                response.read().decode("utf-8")
            )

        content = result["message"]["content"]

        evaluation = json.loads(content)

        training_value = int(
            evaluation["training_value"]
        )

        evaluation_reason = (
            evaluation["evaluation_reason"]
        )

        if not 1 <= training_value <= 100:
            raise ValueError(
                "training_value harus berada di antara 1 dan 100."
            )

        return {
            "training_value": training_value,
            "evaluation_reason": evaluation_reason
        }