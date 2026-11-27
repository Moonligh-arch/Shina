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

CONVERSATION_DATASET_PATH = (
    DATASET_DIR
    / "conversation_dataset.jsonl"
)


class TrainingDatasetBuilder:

    def __init__(
        self,
        database_path=DATABASE_PATH,
        dataset_path=CONVERSATION_DATASET_PATH
    ):
        self.database_path = Path(database_path)
        self.dataset_path = Path(dataset_path)

    def _load_conversations(self):
        connection = sqlite3.connect(
            self.database_path
        )

        connection.row_factory = sqlite3.Row

        try:
            rows = connection.execute("""
                SELECT
                    id,
                    session_id,
                    role,
                    content,
                    created_at
                FROM conversation_archive
                ORDER BY id ASC
            """).fetchall()

        finally:
            connection.close()

        return rows

    def _group_by_session(self, rows):

        sessions = {}

        for row in rows:

            session_id = row["session_id"]

            if session_id not in sessions:
                sessions[session_id] = []

            sessions[session_id].append(
                row
            )

        return sessions

    def build_conversation_dataset(self):

        rows = self._load_conversations()

        sessions = self._group_by_session(
            rows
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

            for session_id, messages in sessions.items():

                if not messages:
                    continue

                conversation_messages = []

                for message in messages:

                    conversation_messages.append({
                        "role": message["role"],
                        "content": message["content"]
                    })

                example = {
                    "messages": conversation_messages,
                    "metadata": {
                        "source": "conversation_archive",
                        "session_id": session_id,
                        "message_count": len(messages),
                        "first_message_id": messages[0]["id"],
                        "last_message_id": messages[-1]["id"],
                        "created_at_first": messages[0]["created_at"],
                        "created_at_last": messages[-1]["created_at"]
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
            "source_messages": len(rows),
            "conversation_examples": examples_written
        }