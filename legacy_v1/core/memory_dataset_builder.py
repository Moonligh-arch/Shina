import json
import sqlite3
from pathlib import Path


DATABASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "local_ai.db"
)

DATASET_DIR = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "training"
)

MEMORY_DATASET_PATH = (
    DATASET_DIR
    / "memory_dataset.jsonl"
)


class MemoryDatasetBuilder:

    def __init__(
        self,
        database_path=DATABASE_PATH,
        dataset_path=MEMORY_DATASET_PATH
    ):
        self.database_path = Path(database_path)
        self.dataset_path = Path(dataset_path)

    def _load_memories(self):

        connection = sqlite3.connect(
            self.database_path
        )

        connection.row_factory = sqlite3.Row

        try:
            rows = connection.execute("""
                SELECT
                    id,
                    content,
                    category,
                    importance,
                    layer,
                    status,
                    created_at,
                    updated_at,
                    expires_at
                FROM memories
                ORDER BY id ASC
            """).fetchall()

        finally:
            connection.close()

        return rows

    def _load_expired_training_data(self):

        connection = sqlite3.connect(
            self.database_path
        )

        connection.row_factory = sqlite3.Row

        try:
            rows = connection.execute("""
                SELECT
                    etd.id,
                    etd.source_memory_id,
                    etd.content,
                    etd.training_value,
                    etd.status,
                    etd.created_at,
                    etd.last_trained_at,
                    etd.evaluation_reason,
                    m.category,
                    m.importance,
                    m.layer,
                    m.created_at AS memory_created_at,
                    m.updated_at AS memory_updated_at,
                    m.expires_at
                FROM expired_training_data etd
                LEFT JOIN memories m
                    ON m.id = etd.source_memory_id
                ORDER BY etd.id ASC
            """).fetchall()

        finally:
            connection.close()

        return rows

    def build_memory_dataset(self):

        memories = self._load_memories()

        expired_training_data = (
            self._load_expired_training_data()
        )

        self.dataset_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        examples_written = 0

        with self.dataset_path.open(
            "w",
            encoding="utf-8"
        ) as file:

            # ==========================================
            # ACTIVE MEMORY
            # ==========================================

            for memory in memories:

                example = {
                    "source": "memory",
                    "training_policy": "reusable",

                    "memory": {
                        "id": memory["id"],
                        "content": memory["content"],
                        "category": memory["category"],
                        "importance": memory["importance"],
                        "layer": memory["layer"],
                        "status": memory["status"],
                        "created_at": memory["created_at"],
                        "updated_at": memory["updated_at"],
                        "expires_at": memory["expires_at"]
                    }
                }

                file.write(
                    json.dumps(
                        example,
                        ensure_ascii=False
                    )
                    + "\n"
                )

                examples_written += 1

            # ==========================================
            # EXPIRED MEMORY TRAINING DATA
            # ==========================================

            for training_data in expired_training_data:

                example = {
                    "source": "expired_memory",
                    "training_policy": "training_value",

                    "memory": {
                        "id": training_data["source_memory_id"],
                        "content": training_data["content"],
                        "category": training_data["category"],
                        "importance": training_data["importance"],
                        "layer": training_data["layer"],
                        "created_at": training_data["memory_created_at"],
                        "updated_at": training_data["memory_updated_at"],
                        "expires_at": training_data["expires_at"]
                    },

                    "training": {
                        "id": training_data["id"],
                        "training_value": training_data["training_value"],
                        "status": training_data["status"],
                        "created_at": training_data["created_at"],
                        "last_trained_at": training_data["last_trained_at"],
                        "evaluation_reason": training_data["evaluation_reason"]
                    }
                }

                file.write(
                    json.dumps(
                        example,
                        ensure_ascii=False
                    )
                    + "\n"
                )

                examples_written += 1

        return {
            "dataset_path": str(
                self.dataset_path
            ),
            "active_memories": len(memories),
            "expired_training_data": len(
                expired_training_data
            ),
            "total_examples": examples_written
        }