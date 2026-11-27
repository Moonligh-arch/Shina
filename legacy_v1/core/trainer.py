import json
import sqlite3
from datetime import datetime
from pathlib import Path

from .training_dataset_validator import TrainingDatasetValidator


BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = BASE_DIR / "data" / "local_ai.db"
MANIFEST_PATH = BASE_DIR / "data" / "training" / "training_manifest.json"


class Trainer:
    """
    Fondasi Yumina Trainer.

    Menangani:
    - training run
    - dataset validation
    - training preparation
    - training execution
    - candidate model
    - candidate evaluation
    - candidate commit/reject

    Belum melakukan actual model training.
    """


    def _validate_backend_result(self, result):
        """
        Memvalidasi hasil dari TrainingBackend.

        Backend wajib mengembalikan dictionary dengan field:
        - model_path
        - model_base
        - dataset_path
        """

        if not isinstance(result, dict):
            raise ValueError(
                "Hasil TrainingBackend harus berupa dictionary."
            )

        required_fields = [
            "model_path",
            "model_base",
            "dataset_path",
        ]

        for field in required_fields:
            if field not in result:
                raise ValueError(
                    f"Hasil TrainingBackend tidak memiliki field '{field}'."
                )

            if not result[field]:
                raise ValueError(
                    f"Field '{field}' pada hasil TrainingBackend tidak boleh kosong."
                )

        return result


    def execute_backend_training(
        self,
        training_run_id,
        backend,
        dataset_path,
        output_path,
        model_base,
    ):
        """
        Menjalankan training menggunakan TrainingBackend.

        Backend menangani proses training sebenarnya.
        Trainer tetap menangani lifecycle training run.
        """

        def training_callable(training_run_id):
            return backend.train(
                dataset_path=dataset_path,
                output_path=output_path,
                model_base=model_base,
            )

        result = self.execute_training(
            training_run_id,
            training_callable,
        )

        if result["status"] == "success":
            result["result"] = self._validate_backend_result(
                result["result"]
            )

        return result
    

    def __init__(
        self,
        database_path=DATABASE_PATH,
        manifest_path=MANIFEST_PATH
    ):
        self.database_path = Path(database_path)
        self.manifest_path = Path(manifest_path)

        self._ensure_database()
        self._ensure_training_runs_table()
        self._ensure_training_candidates_table()

    def _connect(self):
        return sqlite3.connect(self.database_path)

    def _ensure_database(self):
        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    # ==========================================================
    # DATABASE TABLES
    # ==========================================================

    def _ensure_training_runs_table(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS training_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    status TEXT NOT NULL,
                    dataset_version INTEGER,
                    example_count INTEGER,
                    model_base TEXT,
                    model_output TEXT,
                    error_message TEXT
                )
            """)
            connection.commit()

    def _ensure_training_candidates_table(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS training_candidates (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    training_run_id INTEGER NOT NULL,
                    model_base TEXT NOT NULL,
                    model_path TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    evaluated_at TEXT,
                    evaluation_score REAL,
                    evaluation_reason TEXT,
                    FOREIGN KEY(training_run_id)
                        REFERENCES training_runs(id)
                )
            """)
            connection.commit()

    # ==========================================================
    # TRAINING RUN
    # ==========================================================

    def start_run(
        self,
        dataset_version=None,
        example_count=None,
        model_base=None,
        model_output=None
    ):
        started_at = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:
            cursor = connection.execute("""
                INSERT INTO training_runs (
                    started_at,
                    status,
                    dataset_version,
                    example_count,
                    model_base,
                    model_output
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                started_at,
                "prepared",
                dataset_version,
                example_count,
                model_base,
                model_output
            ))

            connection.commit()

            return cursor.lastrowid

    def mark_running(self, training_run_id):
        with self._connect() as connection:
            connection.execute("""
                UPDATE training_runs
                SET status = ?
                WHERE id = ?
            """, (
                "running",
                training_run_id
            ))
            connection.commit()

    def mark_success(self, training_run_id):
        finished_at = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:
            connection.execute("""
                UPDATE training_runs
                SET
                    status = ?,
                    finished_at = ?
                WHERE id = ?
            """, (
                "success",
                finished_at,
                training_run_id
            ))
            connection.commit()

    def mark_failed(
        self,
        training_run_id,
        error_message
    ):
        finished_at = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:
            connection.execute("""
                UPDATE training_runs
                SET
                    status = ?,
                    finished_at = ?,
                    error_message = ?
                WHERE id = ?
            """, (
                "failed",
                finished_at,
                error_message,
                training_run_id
            ))
            connection.commit()

    # ==========================================================
    # DATASET
    # ==========================================================

    def load_manifest(self):
        if not self.manifest_path.exists():
            raise FileNotFoundError(
                f"Training manifest tidak ditemukan: "
                f"{self.manifest_path}"
            )

        with self.manifest_path.open(
            "r",
            encoding="utf-8"
        ) as file:
            return json.load(file)

    def validate_dataset(self):
        validator = TrainingDatasetValidator()
        return validator.validate()

    def prepare_training(
        self,
        model_base="qwen3.5:4b"
    ):
        manifest = self.load_manifest()
        validation = self.validate_dataset()

        summary = validation.get(
            "summary",
            {}
        )

        if not summary.get("valid", False):
            errors = (
                validation.get("conversation", {}).get(
                    "errors",
                    []
                )
                +
                validation.get("memory", {}).get(
                    "errors",
                    []
                )
            )

            error_message = (
                "Dataset validation gagal."
            )

            if errors:
                error_message += " " + " | ".join(errors)

            raise ValueError(error_message)

        dataset_version = manifest.get(
            "dataset_version"
        )

        example_count = summary.get(
            "total_examples",
            0
        )

        if not isinstance(dataset_version, int):
            raise ValueError(
                "dataset_version tidak valid."
            )

        if not isinstance(example_count, int):
            raise ValueError(
                "example_count tidak valid."
            )

        if example_count <= 0:
            raise ValueError(
                "Dataset kosong. Tidak ada example "
                "untuk training."
            )

        training_run_id = self.start_run(
            dataset_version=dataset_version,
            example_count=example_count,
            model_base=model_base
        )

        return {
            "training_run_id": training_run_id,
            "dataset_version": dataset_version,
            "example_count": example_count,
            "model_base": model_base,
            "status": "prepared",
            "manifest_path": str(
                self.manifest_path
            )
        }

    # ==========================================================
    # TRAINING EXECUTION
    # ==========================================================

    def execute_training(
        self,
        training_run_id,
        training_callable
    ):
        run = self.get_run(training_run_id)

        if run is None:
            raise ValueError(
                f"Training run tidak ditemukan: "
                f"{training_run_id}"
            )

        if run[3] != "prepared":
            raise ValueError(
                "Training run harus berstatus "
                "'prepared' sebelum execution."
            )

        self.mark_running(training_run_id)

        try:
            result = training_callable(
                training_run_id
            )

            self.mark_success(training_run_id)

            return {
                "training_run_id": training_run_id,
                "status": "success",
                "result": result
            }

        except Exception as error:
            self.mark_failed(
                training_run_id,
                str(error)
            )

            raise

        

    # ==========================================================
    # CANDIDATE MODEL
    # ==========================================================

    def create_candidate(
        self,
        training_run_id,
        model_base,
        model_path=None
    ):
        run = self.get_run(training_run_id)

        if run is None:
            raise ValueError(
                f"Training run tidak ditemukan: "
                f"{training_run_id}"
            )

        if run[3] != "success":
            raise ValueError(
                "Candidate hanya boleh dibuat dari "
                "training run yang berstatus 'success'."
            )

        created_at = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:
            cursor = connection.execute("""
                INSERT INTO training_candidates (
                    training_run_id,
                    model_base,
                    model_path,
                    status,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?)
            """, (
                training_run_id,
                model_base,
                model_path,
                "pending",
                created_at
            ))

            connection.commit()

            return cursor.lastrowid

    # ==========================================================
    # CANDIDATE EVALUATION
    # ==========================================================

    def evaluate_candidate(
        self,
        candidate_id,
        evaluation_callable,
        pass_score=70
    ):
        candidate = self.get_candidate(candidate_id)

        if candidate is None:
            raise ValueError(
                f"Candidate tidak ditemukan: "
                f"{candidate_id}"
            )

        if candidate[4] != "pending":
            raise ValueError(
                "Candidate harus berstatus "
                "'pending' sebelum evaluation."
            )

        result = evaluation_callable(
            candidate_id
        )

        if not isinstance(result, dict):
            raise ValueError(
                "Evaluation result harus berupa dictionary."
            )

        score = result.get("score")
        reason = result.get("reason")

        if not isinstance(
            score,
            (int, float)
        ):
            raise ValueError(
                "Evaluation score harus berupa angka."
            )

        if not 0 <= score <= 100:
            raise ValueError(
                "Evaluation score harus berada "
                "di antara 0 dan 100."
            )

        if not reason:
            reason = "Tidak ada alasan evaluasi."

        new_status = (
            "accepted"
            if score >= pass_score
            else "rejected"
        )

        evaluated_at = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:
            connection.execute("""
                UPDATE training_candidates
                SET
                    status = ?,
                    evaluated_at = ?,
                    evaluation_score = ?,
                    evaluation_reason = ?
                WHERE id = ?
            """, (
                new_status,
                evaluated_at,
                score,
                reason,
                candidate_id
            ))

            connection.commit()

        return {
            "candidate_id": candidate_id,
            "status": new_status,
            "score": score,
            "reason": reason
        }

    # ==========================================================
    # CANDIDATE COMMIT / REJECT
    # ==========================================================

    def commit_candidate(self, candidate_id):
        """
        Meng-commit candidate yang sudah accepted.

        Tahap ini BELUM mengganti file model utama.
        Kita hanya mencatat bahwa candidate telah
        resmi diterima sebagai hasil training.
        """

        candidate = self.get_candidate(candidate_id)

        if candidate is None:
            raise ValueError(
                f"Candidate tidak ditemukan: "
                f"{candidate_id}"
            )

        if candidate[4] != "accepted":
            raise ValueError(
                "Hanya candidate berstatus 'accepted' "
                "yang boleh di-commit."
            )

        candidate_path = candidate[3]
        training_run_id = candidate[1]

        with self._connect() as connection:
            connection.execute("""
                UPDATE training_candidates
                SET status = ?
                WHERE id = ?
            """, (
                "committed",
                candidate_id
            ))

            connection.execute("""
                UPDATE training_runs
                SET model_output = ?
                WHERE id = ?
            """, (
                candidate_path,
                training_run_id
            ))

            connection.commit()

        return {
            "candidate_id": candidate_id,
            "training_run_id": training_run_id,
            "status": "committed",
            "model_output": candidate_path
        }

    def discard_candidate(self, candidate_id):
        """
        Menolak/discard candidate.

        Hanya candidate berstatus:
            rejected

        yang boleh di-discard.
        """

        candidate = self.get_candidate(candidate_id)

        if candidate is None:
            raise ValueError(
                f"Candidate tidak ditemukan: "
                f"{candidate_id}"
            )

        if candidate[4] != "rejected":
            raise ValueError(
                "Hanya candidate berstatus 'rejected' "
                "yang boleh di-discard."
            )

        with self._connect() as connection:
            connection.execute("""
                UPDATE training_candidates
                SET status = ?
                WHERE id = ?
            """, (
                "discarded",
                candidate_id
            ))

            connection.commit()

        return {
            "candidate_id": candidate_id,
            "status": "discarded"
        }

    # ==========================================================
    # QUERY CANDIDATE
    # ==========================================================

    def get_candidate(self, candidate_id):
        with self._connect() as connection:
            cursor = connection.execute("""
                SELECT
                    id,
                    training_run_id,
                    model_base,
                    model_path,
                    status,
                    created_at,
                    evaluated_at,
                    evaluation_score,
                    evaluation_reason
                FROM training_candidates
                WHERE id = ?
            """, (
                candidate_id,
            ))

            return cursor.fetchone()

    def get_all_candidates(self):
        with self._connect() as connection:
            cursor = connection.execute("""
                SELECT
                    id,
                    training_run_id,
                    model_base,
                    model_path,
                    status,
                    created_at,
                    evaluated_at,
                    evaluation_score,
                    evaluation_reason
                FROM training_candidates
                ORDER BY id DESC
            """)

            return cursor.fetchall()

    # ==========================================================
    # QUERY TRAINING
    # ==========================================================

    def get_run(self, training_run_id):
        with self._connect() as connection:
            cursor = connection.execute("""
                SELECT
                    id,
                    started_at,
                    finished_at,
                    status,
                    dataset_version,
                    example_count,
                    model_base,
                    model_output,
                    error_message
                FROM training_runs
                WHERE id = ?
            """, (
                training_run_id,
            ))

            return cursor.fetchone()

    def get_all_runs(self):
        with self._connect() as connection:
            cursor = connection.execute("""
                SELECT
                    id,
                    started_at,
                    finished_at,
                    status,
                    dataset_version,
                    example_count,
                    model_base,
                    model_output,
                    error_message
                FROM training_runs
                ORDER BY id DESC
            """)

            return cursor.fetchall()


if __name__ == "__main__":
    trainer = Trainer()

    print("=== YUMINA TRAINER ===")
    print("Training backend initialized.")
    print("Database:", DATABASE_PATH)
    print("Manifest:", MANIFEST_PATH)
    print("Training runs table: READY")
    print("Training candidates table: READY")