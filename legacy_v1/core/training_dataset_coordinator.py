import json
from pathlib import Path


PROJECT_ROOT = (
    Path(__file__).resolve().parent.parent
)

TRAINING_DIR = (
    PROJECT_ROOT
    / "data"
    / "training"
)

CONVERSATION_DATASET_PATH = (
    TRAINING_DIR
    / "conversation_dataset.jsonl"
)

MEMORY_DATASET_PATH = (
    TRAINING_DIR
    / "memory_dataset.jsonl"
)

MANIFEST_PATH = (
    TRAINING_DIR
    / "training_manifest.json"
)


class TrainingDatasetCoordinator:

    def __init__(
        self,
        conversation_dataset_path=CONVERSATION_DATASET_PATH,
        memory_dataset_path=MEMORY_DATASET_PATH,
        manifest_path=MANIFEST_PATH
    ):
        self.conversation_dataset_path = Path(
            conversation_dataset_path
        )

        self.memory_dataset_path = Path(
            memory_dataset_path
        )

        self.manifest_path = Path(
            manifest_path
        )

    def _count_jsonl(self, path):

        if not path.exists():
            return {
                "exists": False,
                "examples": 0
            }

        count = 0

        with path.open(
            "r",
            encoding="utf-8"
        ) as file:

            for line in file:

                if line.strip():
                    count += 1

        return {
            "exists": True,
            "examples": count
        }

    def build_manifest(self):

        conversation = self._count_jsonl(
            self.conversation_dataset_path
        )

        memory = self._count_jsonl(
            self.memory_dataset_path
        )

        total_examples = (
            conversation["examples"]
            + memory["examples"]
        )

        manifest = {
            "dataset_version": 1,

            "sources": {
                "conversation": {
                    "path": str(
                        self.conversation_dataset_path
                    ),
                    "exists": conversation["exists"],
                    "examples": conversation["examples"]
                },

                "memory": {
                    "path": str(
                        self.memory_dataset_path
                    ),
                    "exists": memory["exists"],
                    "examples": memory["examples"]
                }
            },

            "summary": {
                "total_examples": total_examples,
                "ready_for_training": (
                    total_examples > 0
                    and conversation["exists"]
                    and memory["exists"]
                )
            }
        }

        self.manifest_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        with self.manifest_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            json.dump(
                manifest,
                file,
                ensure_ascii=False,
                indent=4
            )

        return manifest
    