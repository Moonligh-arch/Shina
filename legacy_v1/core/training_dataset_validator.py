import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

TRAINING_DIR = PROJECT_ROOT / "data" / "training"

CONVERSATION_DATASET_PATH = (
    TRAINING_DIR / "conversation_dataset.jsonl"
)

MEMORY_DATASET_PATH = (
    TRAINING_DIR / "memory_dataset.jsonl"
)


class TrainingDatasetValidator:

    def __init__(
        self,
        conversation_dataset_path=CONVERSATION_DATASET_PATH,
        memory_dataset_path=MEMORY_DATASET_PATH
    ):
        self.conversation_dataset_path = Path(
            conversation_dataset_path
        )

        self.memory_dataset_path = Path(
            memory_dataset_path
        )

    # ==================================================
    # CONVERSATION VALIDATION
    # ==================================================

    def _validate_conversation(
        self,
        example,
        line_number
    ):
        errors = []

        if not isinstance(example, dict):
            return [
                f"Line {line_number}: "
                "dataset example bukan object."
            ]

        messages = example.get("messages")

        if not isinstance(messages, list):
            errors.append(
                f"Line {line_number}: "
                "'messages' harus berupa list."
            )
            return errors

        if not messages:
            errors.append(
                f"Line {line_number}: "
                "'messages' kosong."
            )

        for index, message in enumerate(messages):

            if not isinstance(message, dict):
                errors.append(
                    f"Line {line_number}, "
                    f"message {index}: "
                    "message harus berupa object."
                )
                continue

            role = message.get("role")
            content = message.get("content")

            if role not in {
                "user",
                "assistant",
                "system"
            }:
                errors.append(
                    f"Line {line_number}, "
                    f"message {index}: "
                    f"role tidak valid: {role}"
                )

            if (
                not isinstance(content, str)
                or not content.strip()
            ):
                errors.append(
                    f"Line {line_number}, "
                    f"message {index}: "
                    "content kosong atau tidak valid."
                )

        metadata = example.get("metadata")

        if not isinstance(metadata, dict):
            errors.append(
                f"Line {line_number}: "
                "'metadata' harus berupa object."
            )
        else:

            if not metadata.get("session_id"):
                errors.append(
                    f"Line {line_number}: "
                    "session_id tidak ditemukan."
                )

            if metadata.get("message_count") != len(
                messages
            ):
                errors.append(
                    f"Line {line_number}: "
                    "message_count tidak sesuai."
                )

        return errors

    # ==================================================
    # MEMORY VALIDATION
    # ==================================================

    def _validate_memory(
        self,
        example,
        line_number
    ):
        errors = []

        if not isinstance(example, dict):
            return [
                f"Line {line_number}: "
                "dataset example bukan object."
            ]

        source = example.get("source")

        if source not in {
            "memory",
            "expired_memory"
        }:
            errors.append(
                f"Line {line_number}: "
                f"source tidak valid: {source}"
            )

        memory = example.get("memory")

        if not isinstance(memory, dict):
            errors.append(
                f"Line {line_number}: "
                "'memory' harus berupa object."
            )
            return errors

        required_fields = [
            "id",
            "content",
            "category",
            "importance",
            "layer"
        ]

        for field in required_fields:

            if field not in memory:
                errors.append(
                    f"Line {line_number}: "
                    f"memory.{field} tidak ditemukan."
                )

        content = memory.get("content")

        if (
            not isinstance(content, str)
            or not content.strip()
        ):
            errors.append(
                f"Line {line_number}: "
                "memory.content kosong atau tidak valid."
            )

        if source == "expired_memory":

            training = example.get("training")

            if not isinstance(training, dict):
                errors.append(
                    f"Line {line_number}: "
                    "'training' wajib untuk "
                    "expired_memory."
                )
            else:

                if "id" not in training:
                    errors.append(
                        f"Line {line_number}: "
                        "training.id tidak ditemukan."
                    )

                if "training_value" not in training:
                    errors.append(
                        f"Line {line_number}: "
                        "training_value tidak ditemukan."
                    )

                else:

                    value = training[
                        "training_value"
                    ]

                    if not isinstance(value, int):
                        errors.append(
                            f"Line {line_number}: "
                            "training_value harus integer."
                        )

                    elif not 0 <= value <= 100:
                        errors.append(
                            f"Line {line_number}: "
                            "training_value harus "
                            "berada di antara 0 dan 100."
                        )

        return errors

    # ==================================================
    # FILE VALIDATION
    # ==================================================

    def _validate_file(
        self,
        path,
        validator
    ):
        errors = []
        examples = 0

        if not path.exists():
            return {
                "exists": False,
                "examples": 0,
                "errors": [
                    f"File tidak ditemukan: {path}"
                ]
            }

        with path.open(
            "r",
            encoding="utf-8"
        ) as file:

            for line_number, line in enumerate(
                file,
                start=1
            ):

                if not line.strip():
                    continue

                try:
                    example = json.loads(line)

                except json.JSONDecodeError as error:
                    errors.append(
                        f"Line {line_number}: "
                        f"JSON tidak valid: {error}"
                    )
                    continue

                examples += 1

                errors.extend(
                    validator(
                        example,
                        line_number
                    )
                )

        return {
            "exists": True,
            "examples": examples,
            "errors": errors
        }

    # ==================================================
    # PUBLIC VALIDATION
    # ==================================================

    def validate(self):

        conversation = self._validate_file(
            self.conversation_dataset_path,
            self._validate_conversation
        )

        memory = self._validate_file(
            self.memory_dataset_path,
            self._validate_memory
        )

        all_errors = (
            conversation["errors"]
            + memory["errors"]
        )

        result = {
            "conversation": {
                "exists": conversation["exists"],
                "examples": conversation["examples"],
                "errors": conversation["errors"]
            },

            "memory": {
                "exists": memory["exists"],
                "examples": memory["examples"],
                "errors": memory["errors"]
            },

            "summary": {
                "total_examples": (
                    conversation["examples"]
                    + memory["examples"]
                ),

                "total_errors": len(
                    all_errors
                ),

                "valid": (
                    conversation["exists"]
                    and memory["exists"]
                    and len(all_errors) == 0
                )
            }
        }

        return result
    