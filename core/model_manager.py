import sqlite3
from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_PATH = BASE_DIR / "data" / "local_ai.db"


class ModelManager:
    """
    Mengelola model hasil training Yumina.

    Layer ini masih berupa model registry/metadata.
    Belum melakukan:
    - actual model training
    - model conversion
    - Ollama import
    - model loading
    """

    def __init__(self, database_path=DATABASE_PATH):
        self.database_path = Path(database_path)

        self._ensure_database()
        self._ensure_models_table()

    def _connect(self):
        return sqlite3.connect(self.database_path)

    def _ensure_database(self):
        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

    # ==========================================================
    # DATABASE
    # ==========================================================

    def _ensure_models_table(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS managed_models (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    candidate_id INTEGER NOT NULL UNIQUE,
                    training_run_id INTEGER NOT NULL,
                    model_name TEXT NOT NULL,
                    model_base TEXT NOT NULL,
                    model_path TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    activated_at TEXT,
                    FOREIGN KEY(candidate_id)
                        REFERENCES training_candidates(id),
                    FOREIGN KEY(training_run_id)
                        REFERENCES training_runs(id)
                )
            """)

            connection.commit()

    # ==========================================================
    # REGISTER
    # ==========================================================

    def register_committed_candidate(
        self,
        candidate_id,
        model_name
    ):
        """
        Mendaftarkan candidate yang sudah committed
        sebagai managed model.

        Candidate wajib berstatus committed.
        """

        with self._connect() as connection:

            candidate = connection.execute("""
                SELECT
                    id,
                    training_run_id,
                    model_base,
                    model_path,
                    status
                FROM training_candidates
                WHERE id = ?
            """, (
                candidate_id,
            )).fetchone()

            if candidate is None:
                raise ValueError(
                    f"Candidate tidak ditemukan: "
                    f"{candidate_id}"
                )

            (
                candidate_id,
                training_run_id,
                model_base,
                model_path,
                status
            ) = candidate

            if status != "committed":
                raise ValueError(
                    "Hanya candidate berstatus "
                    "'committed' yang boleh "
                    "didaftarkan sebagai managed model."
                )

            existing = connection.execute("""
                SELECT id
                FROM managed_models
                WHERE candidate_id = ?
            """, (
                candidate_id,
            )).fetchone()

            if existing is not None:
                raise ValueError(
                    "Candidate tersebut sudah "
                    "terdaftar sebagai managed model."
                )

            created_at = datetime.now().isoformat(
                timespec="seconds"
            )

            cursor = connection.execute("""
                INSERT INTO managed_models (
                    candidate_id,
                    training_run_id,
                    model_name,
                    model_base,
                    model_path,
                    status,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                candidate_id,
                training_run_id,
                model_name,
                model_base,
                model_path,
                "registered",
                created_at
            ))

            connection.commit()

            return cursor.lastrowid

    # ==========================================================
    # ACTIVATION
    # ==========================================================

    def activate_model(self, model_id):
        """
        Mengaktifkan managed model secara metadata.

        Belum mengubah model Ollama.
        """

        model = self.get_model(model_id)

        if model is None:
            raise ValueError(
                f"Managed model tidak ditemukan: "
                f"{model_id}"
            )

        if model[6] != "registered":
            raise ValueError(
                "Hanya model berstatus 'registered' "
                "yang boleh diaktifkan."
            )

        activated_at = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:

            connection.execute("""
                UPDATE managed_models
                SET
                    status = ?,
                    activated_at = ?
                WHERE id = ?
            """, (
                "active",
                activated_at,
                model_id
            ))

            connection.commit()

        return {
            "model_id": model_id,
            "status": "active",
            "activated_at": activated_at
        }

    # ==========================================================
    # DEACTIVATION
    # ==========================================================

    def deactivate_model(self, model_id):
        """
        Menonaktifkan managed model secara metadata.
        """

        model = self.get_model(model_id)

        if model is None:
            raise ValueError(
                f"Managed model tidak ditemukan: "
                f"{model_id}"
            )

        if model[6] != "active":
            raise ValueError(
                "Hanya model berstatus 'active' "
                "yang boleh dinonaktifkan."
            )

        with self._connect() as connection:

            connection.execute("""
                UPDATE managed_models
                SET status = ?
                WHERE id = ?
            """, (
                "inactive",
                model_id
            ))

            connection.commit()

        return {
            "model_id": model_id,
            "status": "inactive"
        }

    # ==========================================================
    # QUERY
    # ==========================================================

    def get_model(self, model_id):
        with self._connect() as connection:

            cursor = connection.execute("""
                SELECT
                    id,
                    candidate_id,
                    training_run_id,
                    model_name,
                    model_base,
                    model_path,
                    status,
                    created_at,
                    activated_at
                FROM managed_models
                WHERE id = ?
            """, (
                model_id,
            ))

            return cursor.fetchone()

    def get_all_models(self):
        with self._connect() as connection:

            cursor = connection.execute("""
                SELECT
                    id,
                    candidate_id,
                    training_run_id,
                    model_name,
                    model_base,
                    model_path,
                    status,
                    created_at,
                    activated_at
                FROM managed_models
                ORDER BY id DESC
            """)

            return cursor.fetchall()


if __name__ == "__main__":
    manager = ModelManager()

    print("=== YUMINA MODEL MANAGER ===")
    print("Model registry initialized.")
    print("Database:", DATABASE_PATH)
    print("Managed models table: READY")
