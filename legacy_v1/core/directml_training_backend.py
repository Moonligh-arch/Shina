import json

import torch
import torch_directml

from .training_backend import TrainingBackend


class DirectMLTrainingBackend(TrainingBackend):
    """
    Prototype TrainingBackend menggunakan PyTorch + DirectML.

    Backend membaca conversation dataset Yumina dalam format JSONL
    dan menjalankan training neural network sederhana berdasarkan
    statistik setiap conversation example.

    Ini masih prototype backend.
    Belum merupakan training LLM / Qwen.
    """

    def __init__(self):
        self.device = torch_directml.device()

    def _load_dataset(self, dataset_path):
        """
        Membaca dataset JSONL dan memvalidasi struktur dasarnya.
        """

        examples = []

        with open(
            dataset_path,
            "r",
            encoding="utf-8",
        ) as file:

            for line_number, line in enumerate(file, start=1):

                line = line.strip()

                if not line:
                    continue

                try:
                    example = json.loads(line)
                except json.JSONDecodeError as error:
                    raise ValueError(
                        f"Dataset JSONL invalid pada baris "
                        f"{line_number}: {error}"
                    ) from error

                if not isinstance(example, dict):
                    raise ValueError(
                        f"Example pada baris {line_number} "
                        "harus berupa dictionary."
                    )

                messages = example.get("messages")

                if not isinstance(messages, list):
                    raise ValueError(
                        f"Example pada baris {line_number} "
                        "tidak memiliki field 'messages' yang valid."
                    )

                if len(messages) == 0:
                    raise ValueError(
                        f"Example pada baris {line_number} "
                        "tidak boleh memiliki messages kosong."
                    )

                for message in messages:

                    if not isinstance(message, dict):
                        raise ValueError(
                            f"Message pada baris {line_number} "
                            "harus berupa dictionary."
                        )

                    if "role" not in message:
                        raise ValueError(
                            f"Message pada baris {line_number} "
                            "tidak memiliki field 'role'."
                        )

                    if "content" not in message:
                        raise ValueError(
                            f"Message pada baris {line_number} "
                            "tidak memiliki field 'content'."
                        )

                examples.append(example)

        if not examples:
            raise ValueError(
                "Dataset tidak memiliki example yang valid."
            )

        return examples

    def train(
        self,
        dataset_path,
        output_path,
        model_base,
    ):
        """
        Membaca dataset Yumina lalu menjalankan prototype training.

        Model prototype mempelajari hubungan sederhana antara:

            jumlah message dalam conversation
                         ?
                  total karakter

        Ini BUKAN training LLM.

        Tujuannya hanya memastikan:

            JSONL
              ?
            dataset loader
              ?
            tensor
              ?
            DirectML
              ?
            training
              ?
            artifact

        bekerja sebagai satu pipeline.
        """

        # ----------------------------------------------------
        # 1. Load dataset
        # ----------------------------------------------------

        examples = self._load_dataset(
            dataset_path
        )

        print(
            f"Loaded dataset examples: {len(examples)}"
        )

        # ----------------------------------------------------
        # 2. Ubah dataset menjadi data numerik
        # ----------------------------------------------------

        inputs = []
        targets = []

        for example in examples:

            messages = example["messages"]

            message_count = len(messages)

            character_count = sum(
                len(message["content"])
                for message in messages
            )

            inputs.append(
                [float(message_count)]
            )

            targets.append(
                [float(character_count)]
            )

        x = torch.tensor(
            inputs,
            dtype=torch.float32,
            device=self.device,
        )

        y = torch.tensor(
            targets,
            dtype=torch.float32,
            device=self.device,
        )

        # ----------------------------------------------------
        # 3. Model
        # ----------------------------------------------------

        model = torch.nn.Linear(
            1,
            1,
        ).to(self.device)

        loss_function = torch.nn.MSELoss()

        optimizer = torch.optim.SGD(
            model.parameters(),
            lr=0.00001,
        )

        # ----------------------------------------------------
        # 4. Training
        # ----------------------------------------------------

        epochs = 1000

        for _ in range(epochs):

            prediction = model(x)

            loss = loss_function(
                prediction,
                y,
            )

            optimizer.zero_grad()

            loss.backward()

            optimizer.step()

        # ----------------------------------------------------
        # 5. Simpan artifact
        # ----------------------------------------------------

        state_dict = {
            key: value.detach().cpu()
            for key, value in model.state_dict().items()
        }

        torch.save(
            state_dict,
            output_path,
        )

        # ----------------------------------------------------
        # 6. Return sesuai kontrak TrainingBackend
        # ----------------------------------------------------

        return {
            "model_path": output_path,
            "model_base": model_base,
            "dataset_path": dataset_path,
            "example_count": len(examples),
        }
