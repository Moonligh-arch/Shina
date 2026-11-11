import sqlite3
from pathlib import Path
from datetime import datetime, timedelta
from .memory_evaluator import MemoryEvaluator
from .memory_reevaluator import MemoryReEvaluator


DATABASE_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "local_ai.db"
)


class MemoryManager:


    def create_conversation_session(
        self,
        session_id,
        title="Percakapan Baru"
    ):
        now = datetime.now().isoformat(timespec="seconds")

        with self._connect() as connection:
            connection.execute("""
                INSERT INTO conversation_sessions (
                    session_id,
                    title,
                    slot,
                    created_at,
                    updated_at
                )
                VALUES (?, ?, NULL, ?, ?)
            """, (
                session_id,
                title,
                now,
                now
            ))

            connection.commit()


    def update_conversation_session_title(
        self,
        session_id,
        title
    ):
        title = title.strip()

        if not title:
            title = "Percakapan Baru"

        now = datetime.now().isoformat(timespec="seconds")

        with self._connect() as connection:
            connection.execute("""
                UPDATE conversation_sessions
                SET title = ?,
                    updated_at = ?
                WHERE session_id = ?
            """, (
                title,
                now,
                session_id
            ))

            connection.commit()


    def get_conversation_sessions(self):
        """
        Mengambil 10 conversation room aktif.

        Return:
            [
                (
                    session_id,
                    title,
                    slot,
                    created_at,
                    updated_at
                ),
                ...
            ]
        """

        with self._connect() as connection:
            rows = connection.execute("""
                SELECT
                    session_id,
                    title,
                    slot,
                    created_at,
                    updated_at
                FROM conversation_sessions
                WHERE slot IS NOT NULL
                ORDER BY slot ASC
            """).fetchall()

        return rows


    def get_conversation_session(
        self,
        session_id
    ):
        with self._connect() as connection:
            row = connection.execute("""
                SELECT
                    session_id,
                    title,
                    slot,
                    created_at,
                    updated_at
                FROM conversation_sessions
                WHERE session_id = ?
            """, (
                session_id,
            )).fetchone()

        return row


    def promote_conversation_to_slot_one(
        self,
        session_id
    ):
        with self._connect() as connection:

            rows = connection.execute("""
                SELECT session_id, slot
                FROM conversation_sessions
                WHERE slot IS NOT NULL
                AND slot BETWEEN 1 AND 10
                ORDER BY slot DESC
            """).fetchall()

            # Room #10 keluar dari daftar aktif.
            for existing_session_id, slot in rows:
                if slot == 10:
                    connection.execute("""
                        UPDATE conversation_sessions
                        SET slot = NULL
                        WHERE session_id = ?
                    """, (
                        existing_session_id,
                    ))

            # Geser #1 -> #2, #2 -> #3, ...
            for existing_session_id, slot in rows:
                if 1 <= slot <= 9:
                    connection.execute("""
                        UPDATE conversation_sessions
                        SET slot = ?
                        WHERE session_id = ?
                    """, (
                        slot + 1,
                        existing_session_id
                    ))

            # Masukkan session baru ke #1.
            connection.execute("""
                UPDATE conversation_sessions
                SET slot = 1,
                    updated_at = ?
                WHERE session_id = ?
            """, (
                datetime.now().isoformat(timespec="seconds"),
                session_id
            ))

            connection.commit()


    def remove_conversation_session(
        self,
        session_id
    ):
        """
        Menghapus metadata room.

        Raw conversation TIDAK ikut dihapus.
        """

        with self._connect() as connection:
            cursor = connection.execute("""
                DELETE FROM conversation_sessions
                WHERE session_id = ?
            """, (
                session_id,
            ))

            connection.commit()

        return cursor.rowcount > 0


    def evaluate_expired_memory(self, memory_id):
        """
        Mengevaluasi satu memory yang sudah expired
        dan memasukkannya ke training queue.
        """

        with self._connect() as connection:

            memory = connection.execute("""
                SELECT
                    id,
                    content,
                    category,
                    importance,
                    layer,
                    status,
                    expires_at
                FROM memories
                WHERE id = ?
                AND layer IN ('short', 'mid')
                AND status = 'expired'
            """, (memory_id,)).fetchone()

            if not memory:
                return None

            existing_training = connection.execute("""
                SELECT
                    id,
                    training_value,
                    evaluation_reason,
                    status
                FROM expired_training_data
                WHERE source_memory_id = ?
                LIMIT 1
            """, (memory_id,)).fetchone()

        if existing_training:
            (
                training_data_id,
                training_value,
                evaluation_reason,
                training_status
            ) = existing_training

            return {
                "memory_id": memory_id,
                "training_data_id": training_data_id,
                "training_value": training_value,
                "evaluation_reason": evaluation_reason,
                "status": training_status,
                "already_evaluated": True
            }

        (
            memory_id,
            content,
            category,
            importance,
            layer,
            status,
            expires_at
        ) = memory

        evaluator = MemoryEvaluator()

        evaluation = evaluator.evaluate(content)

        training_value = evaluation["training_value"]
        evaluation_reason = evaluation["evaluation_reason"]

        training_data_id = self.add_expired_training_data(
            memory_id=memory_id,
            content=content,
            training_value=training_value,
            evaluation_reason=evaluation_reason
        )

        return {
            "memory_id": memory_id,
            "training_data_id": training_data_id,
            "training_value": training_value,
            "evaluation_reason": evaluation_reason,
            "status": "pending",
            "already_evaluated": False
        }


    def process_expired_memories(self):
        """
        Mengevaluasi semua memory yang sudah expired
        dan belum memiliki training data.
        """

        expired_memories = self.get_expired_memories()

        results = []

        for memory in expired_memories:
            memory_id = memory[0]

            result = self.evaluate_expired_memory(
                memory_id
            )

            if result:
                results.append(result)

        return results


    def __init__(self, database_path=DATABASE_PATH):
        self.database_path = Path(database_path)

        self.database_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        self._initialize_database()
        self._migrate_database()

    def _connect(self):
        return sqlite3.connect(self.database_path)


    def _initialize_database(self):
        with self._connect() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    content TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    importance INTEGER NOT NULL DEFAULT 1,
                    layer TEXT NOT NULL DEFAULT 'long',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    expires_at TEXT
                )
            """)
            connection.execute("""
                CREATE TABLE IF NOT EXISTS conversation_sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    slot INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS conversation_sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    slot INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS expired_training_data (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_memory_id INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    training_cycles INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    last_trained_at TEXT,
                    FOREIGN KEY (source_memory_id)
                        REFERENCES memories(id)
                )
            """)

            connection.execute("""
                CREATE UNIQUE INDEX IF NOT EXISTS
                idx_conversation_sessions_slot
                ON conversation_sessions(slot)
                WHERE slot IS NOT NULL
            """)

            connection.commit()

    def _migrate_database(self):
        with self._connect() as connection:

            columns = connection.execute("""
                PRAGMA table_info(memories)
            """).fetchall()

            column_names = {
                column[1]
                for column in columns
            }

            if "expires_at" not in column_names:
                connection.execute("""
                    ALTER TABLE memories
                    ADD COLUMN expires_at TEXT
                """)

            if "status" not in column_names:
                connection.execute("""
                    ALTER TABLE memories
                    ADD COLUMN status TEXT NOT NULL DEFAULT 'active'
                """)

            # Migration expired_training_data
            training_columns = connection.execute("""
                PRAGMA table_info(expired_training_data)
            """).fetchall()

            training_column_names = {
                column[1]
                for column in training_columns
            }

            if "training_cycles" in training_column_names:
                connection.execute("""
                    ALTER TABLE expired_training_data
                    RENAME COLUMN training_cycles TO training_value
                """)

                training_column_names.remove("training_cycles")
                training_column_names.add("training_value")

            if "evaluation_reason" not in training_column_names:
                connection.execute("""
                    ALTER TABLE expired_training_data
                    ADD COLUMN evaluation_reason TEXT
                """)

            connection.commit()

    def add_memory(
        self,
        content,
        category="general",
        importance=1,
        layer="long"
    ):
        """
        Menambahkan memory jika content belum pernah disimpan.

        Layer:
            short = memory jangka pendek
            mid   = memory jangka menengah
            long  = memory jangka panjang

        Return:
            ID memory baru jika berhasil ditambahkan.
            ID memory lama jika content sudah ada.
        """

        content = content.strip()

        if not content:
            raise ValueError(
                "Isi memory tidak boleh kosong."
            )

        allowed_layers = {
            "short",
            "mid",
            "long"
        }

        if layer not in allowed_layers:
            raise ValueError(
                "Layer memory tidak valid."
            )

        with self._connect() as connection:

            existing = connection.execute("""
                SELECT id
                FROM memories
                WHERE content = ?
                LIMIT 1
            """, (content,)).fetchone()

            if existing:
                return existing[0]

            now_datetime = datetime.now()

            if layer == "short":
                expires_at = now_datetime + timedelta(days=1)

            elif layer == "mid":
                expires_at = now_datetime + timedelta(days=7)

            else:
                expires_at = None

            now = now_datetime.isoformat(
                timespec="seconds"
            )

            if expires_at:
                expires_at = expires_at.isoformat(
                    timespec="seconds"
                )

            cursor = connection.execute("""
                INSERT INTO memories (
                content,
                category,
                importance,
                layer,
                status,
                created_at,
                updated_at,
                expires_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
            content,
            category,
            importance,
            layer,
            "active",
            now,
            now,
            expires_at
        ))

            connection.commit()

            return cursor.lastrowid

    def get_memories(self):
        """
        Mengambil seluruh memory.

        Urutan:
        1. importance terbesar
        2. ID terkecil
        """

        with self._connect() as connection:

            now = datetime.now().isoformat(
                timespec="seconds"
            )

            cursor = connection.execute("""
                SELECT
                    id,
                    content,
                    category,
                    importance,
                    layer,
                    created_at,
                    updated_at
                FROM memories
                WHERE layer = 'long'
                OR (
                        layer IN ('short', 'mid')
                        AND expires_at IS NOT NULL
                        AND expires_at > ?
                )
                ORDER BY importance DESC, id ASC
            """, (now,))

            return cursor.fetchall()

    def update_expired_memories(self):
        """
        Mengubah status memory short dan mid
        dari active menjadi expired jika
        waktu expiration sudah lewat.

        Return:
            Jumlah memory yang diubah menjadi expired.
        """

        now = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:

            cursor = connection.execute("""
                UPDATE memories
                SET status = 'expired',
                    updated_at = ?
                WHERE layer IN ('short', 'mid')
                AND status = 'active'
                AND expires_at IS NOT NULL
                AND expires_at <= ?
            """, (now, now))

            connection.commit()

            return cursor.rowcount


    def get_expired_memories(self):
        """
        Mengambil memory short dan mid
        yang sudah melewati waktu expiration.
        """

        now = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:

            cursor = connection.execute("""
                SELECT
                    id,
                    content,
                    category,
                    importance,
                    layer,
                    created_at,
                    updated_at,
                    expires_at
                FROM memories
                WHERE layer IN ('short', 'mid')
                AND status = 'expired'
                AND expires_at IS NOT NULL
                AND expires_at <= ?
                ORDER BY expires_at ASC
            """, (now,))

            return cursor.fetchall()


    def add_expired_training_data(
        self,
        memory_id,
        content,
        training_value,
        evaluation_reason
    ):
        with self._connect() as connection:

            existing = connection.execute("""
                SELECT id
                FROM expired_training_data
                WHERE source_memory_id = ?
                LIMIT 1
            """, (memory_id,)).fetchone()

            if existing:
                return existing[0]

            now = datetime.now().isoformat(timespec="seconds")

            cursor = connection.execute("""
                INSERT INTO expired_training_data (
                    source_memory_id,
                    content,
                    training_value,
                    status,
                    evaluation_reason,
                    created_at,
                    last_trained_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                memory_id,
                content,
                training_value,
                "pending",
                evaluation_reason,
                now,
                None
            ))

            connection.commit()

            return cursor.lastrowid
        

    def get_pending_training_data(self):
        """
        Mengambil seluruh data training
        yang masih berstatus pending.

        Urutan:
            1. training_value terbesar
            2. ID terkecil
        """

        with self._connect() as connection:

            cursor = connection.execute("""
                SELECT
                    id,
                    source_memory_id,
                    content,
                    training_value,
                    status,
                    created_at,
                    last_trained_at,
                    evaluation_reason
                FROM expired_training_data
                WHERE status = 'pending'
                ORDER BY training_value DESC, id ASC
            """)

            return cursor.fetchall()

    def consume_training_value(self, training_data_id):
            """
            Mengurangi training_value sebanyak 1
            setelah training berhasil.

            Jika training_value mencapai 0,
            data masuk ke tahap re-evaluation.

            Return:
                Dictionary berisi hasil perubahan.
            """

            with self._connect() as connection:

                training_data = connection.execute("""
                    SELECT
                        id,
                        training_value,
                        status
                    FROM expired_training_data
                    WHERE id = ?
                """, (training_data_id,)).fetchone()

                if not training_data:
                    return None

                (
                    training_id,
                    training_value,
                    status
                ) = training_data

                if status != "pending":
                    return {
                        "training_data_id": training_id,
                        "training_value": training_value,
                        "status": status,
                        "consumed": False
                    }

                new_training_value = training_value - 1

                now = datetime.now().isoformat(
                    timespec="seconds"
                )

                if new_training_value <= 0:

                    connection.execute("""
                        UPDATE expired_training_data
                        SET training_value = 0,
                            status = 'reevaluation_pending',
                            last_trained_at = ?
                        WHERE id = ?
                    """, (
                        now,
                        training_id
                    ))

                    new_status = "reevaluation_pending"

                else:

                    connection.execute("""
                        UPDATE expired_training_data
                        SET training_value = ?,
                            last_trained_at = ?
                        WHERE id = ?
                    """, (
                        new_training_value,
                        now,
                        training_id
                    ))

                    new_status = "pending"

                connection.commit()

                return {
                    "training_data_id": training_id,
                    "training_value": new_training_value,
                    "status": new_status,
                    "consumed": True
                }

    def reevaluate_training_data(self, training_data_id):
        """
        Melakukan re-evaluation terhadap training data
        yang sudah menghabiskan training_value.

        Jika hasilnya:
            retain = training data kembali ke pending
            delete = training data dan source memory dihapus
        """

        with self._connect() as connection:

            training_data = connection.execute("""
                SELECT
                    id,
                    source_memory_id,
                    content,
                    training_value,
                    status
                FROM expired_training_data
                WHERE id = ?
            """, (training_data_id,)).fetchone()

            if not training_data:
                return None

            (
                training_id,
                source_memory_id,
                content,
                training_value,
                status
            ) = training_data

            if status != "reevaluation_pending":
                return {
                    "training_data_id": training_id,
                    "source_memory_id": source_memory_id,
                    "training_value": training_value,
                    "status": status,
                    "reevaluated": False
                }

        reevaluator = MemoryReEvaluator()

        evaluation = reevaluator.reevaluate(
            memory_content=content,
            previous_training_value=training_value
        )

        decision = evaluation["decision"]
        new_training_value = evaluation["training_value"]
        reason = evaluation["reason"]

        with self._connect() as connection:

            if decision == "retain":

                connection.execute("""
                    UPDATE expired_training_data
                    SET
                        training_value = ?,
                        status = 'pending',
                        evaluation_reason = ?
                    WHERE id = ?
                """, (
                    new_training_value,
                    reason,
                    training_id
                ))

                connection.commit()

                return {
                    "training_data_id": training_id,
                    "source_memory_id": source_memory_id,
                    "training_value": new_training_value,
                    "status": "pending",
                    "decision": "retain",
                    "reason": reason,
                    "reevaluated": True
                }

            elif decision == "delete":

                connection.execute("""
                    DELETE FROM expired_training_data
                    WHERE id = ?
                """, (training_id,))

                connection.execute("""
                    DELETE FROM memories
                    WHERE id = ?
                """, (source_memory_id,))

                connection.commit()

                return {
                    "training_data_id": training_id,
                    "source_memory_id": source_memory_id,
                    "training_value": 0,
                    "status": "deleted",
                    "decision": "delete",
                    "reason": reason,
                    "reevaluated": True
                }

            else:
                raise ValueError(
                    f"Decision re-evaluation tidak valid: {decision}"
                )


    def archive_conversation(
        self,
        session_id,
        role,
        content
    ):
        """
        Menyimpan satu pesan percakapan
        ke conversation archive.

        Archive berbeda dengan memory:
        - Archive = raw conversation
        - Memory = informasi yang diekstrak dari conversation

        Return:
            ID archive yang baru dibuat.
        """

        session_id = session_id.strip()
        role = role.strip()
        content = content.strip()

        if not session_id:
            raise ValueError(
                "Session ID tidak boleh kosong."
            )

        if not role:
            raise ValueError(
                "Role tidak boleh kosong."
            )

        if not content:
            raise ValueError(
                "Isi conversation tidak boleh kosong."
            )

        allowed_roles = {
            "user",
            "assistant",
            "system"
        }

        if role not in allowed_roles:
            raise ValueError(
                "Role conversation tidak valid."
            )

        created_at = datetime.now().isoformat(
            timespec="seconds"
        )

        with self._connect() as connection:

            cursor = connection.execute("""
                INSERT INTO conversation_archive (
                    session_id,
                    role,
                    content,
                    created_at
                )
                VALUES (?, ?, ?, ?)
            """, (
                session_id,
                role,
                content,
                created_at
            ))

            connection.commit()

            return cursor.lastrowid


    def get_conversation_archive(
        self,
        session_id=None
    ):
        """
        Mengambil raw conversation dari archive.

        Jika session_id diberikan:
            hanya mengambil conversation
            dari session tersebut.

        Jika session_id None:
            mengambil seluruh archive.

        Urutan:
            conversation paling lama → paling baru.
        """

        with self._connect() as connection:

            if session_id is not None:

                cursor = connection.execute("""
                    SELECT
                        id,
                        session_id,
                        role,
                        content,
                        created_at
                    FROM conversation_archive
                    WHERE session_id = ?
                    ORDER BY id ASC
                """, (session_id,))

            else:

                cursor = connection.execute("""
                    SELECT
                        id,
                        session_id,
                        role,
                        content,
                        created_at
                    FROM conversation_archive
                    ORDER BY id ASC
                """)

            return cursor.fetchall()


    def delete_conversation(
        self,
        conversation_id
    ):
        """
        Menghapus satu conversation archive
        berdasarkan ID.

        Return:
            True  = berhasil dihapus
            False = tidak ditemukan.
        """

        with self._connect() as connection:

            cursor = connection.execute("""
                DELETE FROM conversation_archive
                WHERE id = ?
            """, (conversation_id,))

            connection.commit()

            return cursor.rowcount > 0


    def delete_conversation_session(
        self,
        session_id
    ):
        """
        Menghapus seluruh conversation
        dari satu session.
        """

        with self._connect() as connection:

            cursor = connection.execute("""
                DELETE FROM conversation_archive
                WHERE session_id = ?
            """, (session_id,))

            connection.commit()

            return cursor.rowcount

    def get_latest_conversation_session(self):
        """
        Mengambil session conversation paling baru.

        Return:
            session_id jika tersedia,
            None jika archive masih kosong.
        """

        with sqlite3.connect(DATABASE_PATH) as conn:
            cursor = conn.cursor()

            cursor.execute("""
                SELECT session_id
                FROM conversation_archive
                ORDER BY id DESC
                LIMIT 1
            """)

            row = cursor.fetchone()

        if row is None:
            return None

        return row[0]


    def clear_conversation_archive(self):
        """
        Menghapus seluruh raw conversation archive.
        """

        with self._connect() as connection:

            cursor = connection.execute("""
                DELETE FROM conversation_archive
            """)

            connection.commit()

            return cursor.rowcount


        # =========================================================
        # CONVERSATION SESSION MANAGEMENT
        # =========================================================

    def create_conversation_session(
            self,
            session_id,
            title="Percakapan Baru"
        ):
            """
            Membuat workspace conversation baru.

            Session baru selalu dimulai sebagai #0 temporary,
            sehingga slot disimpan sebagai NULL.
            """

            session_id = session_id.strip()

            if not session_id:
                raise ValueError(
                    "Session ID tidak boleh kosong."
                )

            title = title.strip()

            if not title:
                title = "Percakapan Baru"

            now = datetime.now().isoformat(
                timespec="seconds"
            )

            with self._connect() as connection:

                connection.execute("""
                    INSERT INTO conversation_sessions (
                        session_id,
                        title,
                        slot,
                        created_at,
                        updated_at
                    )
                    VALUES (?, ?, NULL, ?, ?)
                """, (
                    session_id,
                    title,
                    now,
                    now
                ))

                connection.commit()


    def update_conversation_session_title(
            self,
            session_id,
            title
        ):
            """
            Mengubah judul conversation.
            """

            title = title.strip()

            if not title:
                title = "Percakapan Baru"

            now = datetime.now().isoformat(
                timespec="seconds"
            )

            with self._connect() as connection:

                connection.execute("""
                    UPDATE conversation_sessions
                    SET title = ?,
                        updated_at = ?
                    WHERE session_id = ?
                """, (
                    title,
                    now,
                    session_id
                ))

                connection.commit()


    def get_conversation_sessions(self):
            """
            Mengambil maksimal 10 conversation room aktif.

            Slot:
                1 = terbaru
                10 = terlama
            """

            with self._connect() as connection:

                rows = connection.execute("""
                    SELECT
                        session_id,
                        title,
                        slot,
                        created_at,
                        updated_at
                    FROM conversation_sessions
                    WHERE slot IS NOT NULL
                    ORDER BY slot ASC
                """).fetchall()

            return rows


    def get_conversation_session(
            self,
            session_id
        ):
            """
            Mengambil metadata satu conversation session.
            """

            with self._connect() as connection:

                row = connection.execute("""
                    SELECT
                        session_id,
                        title,
                        slot,
                        created_at,
                        updated_at
                    FROM conversation_sessions
                    WHERE session_id = ?
                """, (
                    session_id,
                )).fetchone()

            return row


    def promote_conversation_to_slot_one(
            self,
            session_id
        ):
            """
            Mempromosikan #0 menjadi #1.

            Urutan:

                #1 -> #2
                #2 -> #3
                ...
                #9 -> #10

            Room #10 lama dikeluarkan dari active room.

            Raw conversation TIDAK dihapus.
            Yang dihapus hanya metadata room #10.
            """

            with self._connect() as connection:

                # -------------------------------------------------
                # 1. Cari room #10 lama.
                # -------------------------------------------------

                old_slot_10 = connection.execute("""
                    SELECT session_id
                    FROM conversation_sessions
                    WHERE slot = 10
                """).fetchone()

                # -------------------------------------------------
                # 2. Room #10 keluar dari daftar room aktif.
                #
                # Raw conversation tetap berada di
                # conversation_archive untuk kebutuhan training.
                # -------------------------------------------------

                if old_slot_10 is not None:

                    connection.execute("""
                        DELETE FROM conversation_sessions
                        WHERE session_id = ?
                    """, (
                        old_slot_10[0],
                    ))

                # -------------------------------------------------
                # 3. Geser room #1 -> #2,
                #            #2 -> #3,
                #            ...
                #            #9 -> #10.
                #
                # Dilakukan dari belakang supaya slot tidak
                # saling bertabrakan.
                # -------------------------------------------------

                rows = connection.execute("""
                    SELECT session_id, slot
                    FROM conversation_sessions
                    WHERE slot BETWEEN 1 AND 9
                    ORDER BY slot DESC
                """).fetchall()

                for existing_session_id, slot in rows:

                    connection.execute("""
                        UPDATE conversation_sessions
                        SET slot = ?
                        WHERE session_id = ?
                    """, (
                        slot + 1,
                        existing_session_id
                    ))

                # -------------------------------------------------
                # 4. Masukkan conversation baru ke #1.
                # -------------------------------------------------

                now = datetime.now().isoformat(
                    timespec="seconds"
                )

                cursor = connection.execute("""
                    UPDATE conversation_sessions
                    SET slot = 1,
                        updated_at = ?
                    WHERE session_id = ?
                """, (
                    now,
                    session_id
                ))

                if cursor.rowcount == 0:
                    raise ValueError(
                        "Conversation session tidak ditemukan."
                    )

                connection.commit()


    def get_memory_context(self):
        """
        Mengubah memory menjadi teks yang siap
        dimasukkan ke dalam system prompt AI.
        """

        memories = self.get_memories()

        if not memories:
            return "Belum ada memory tersimpan."

        lines = [
            "MEMORY PENGGUNA:"
        ]

        for memory in memories:

            (
                memory_id,
                content,
                category,
                importance,
                layer,
                created_at,
                updated_at
            ) = memory

            lines.append(
                f"- [{layer}][{category}] {content}"
            )

        return "\n".join(lines)

    def delete_memory(self, memory_id):
            """
            Menghapus satu memory berdasarkan ID.

            Jika memory memiliki expired training data,
            training data tersebut juga ikut dihapus.

            Return:
                True  = berhasil dihapus
                False = memory tidak ditemukan
            """

            with self._connect() as connection:

                # Hapus training data yang bergantung pada memory
                connection.execute("""
                    DELETE FROM expired_training_data
                    WHERE source_memory_id = ?
                """, (memory_id,))

                # Baru hapus memory
                cursor = connection.execute("""
                    DELETE FROM memories
                    WHERE id = ?
                """, (memory_id,))

                connection.commit()

                return cursor.rowcount > 0


    def clear_memories(self):
        """
        Menghapus seluruh memory beserta
        expired training data yang terkait.
        """

        with self._connect() as connection:

            # Hapus training data terlebih dahulu
            connection.execute("""
                DELETE FROM expired_training_data
            """)

            # Baru hapus seluruh memory
            connection.execute("""
                DELETE FROM memories
            """)

            connection.commit()