import json
import sys
import uuid
import urllib.request
import urllib.error

from PySide6.QtCore import QThread, Signal
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QTextEdit,
    QLineEdit,
    QPushButton,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
)

from core.memory import MemoryManager
from core.memory_extractor import MemoryExtractor


OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
MODEL = "qwen3.5:4b"


class OllamaWorker(QThread):

    finished = Signal(str)
    error = Signal(str)

    def __init__(self, messages):
        super().__init__()

        self.messages = messages

    def run(self):

        try:

            payload = {
                "model": MODEL,
                "messages": self.messages,
                "stream": False,
                "think": False,
                "keep_alive": "5m",
                "options": {
                    "num_ctx": 4096
                },
            }

            data = json.dumps(
                payload
            ).encode("utf-8")

            request = urllib.request.Request(
                OLLAMA_URL,
                data=data,
                headers={
                    "Content-Type": "application/json"
                },
                method="POST",
            )

            with urllib.request.urlopen(
                request,
                timeout=600
            ) as response:

                result = json.loads(
                    response.read().decode(
                        "utf-8"
                    )
                )

            message = result.get(
                "message",
                {}
            )

            answer = message.get(
                "content",
                ""
            ).strip()

            if not answer:

                self.error.emit(
                    "Ollama tidak mengembalikan jawaban."
                )

                return

            self.finished.emit(
                answer
            )

        except urllib.error.URLError as e:

            self.error.emit(
                f"Gagal terhubung ke Ollama.\n\n{e}"
            )

        except TimeoutError:

            self.error.emit(
                "Request ke Qwen terlalu lama "
                "dan mengalami timeout."
            )

        except Exception as e:

            self.error.emit(
                f"Terjadi error:\n\n{e}"
            )


class MemoryWorker(QThread):

    saved = Signal(str)
    finished = Signal()

    def __init__(self, user_message):

        super().__init__()

        self.user_message = user_message

    def run(self):

        try:

            extractor = MemoryExtractor()

            result = extractor.extract(
                self.user_message
            )

            if result is None:
                return

            memory = MemoryManager()

            memory_id = memory.add_memory(
                content=result["content"],
                category=result["category"],
                importance=result["importance"],
                layer=result["layer"]
            )

            self.saved.emit(
                f"Memory tersimpan #{memory_id}: "
                f"{result['content']}"
            )

        except Exception:

            # Memory tidak boleh membuat
            # chat utama gagal.
            pass

        finally:

            self.finished.emit()


class MainWindow(QMainWindow):

    def __init__(self):

        super().__init__()

        self.setWindowTitle(
            "Local AI"
        )

        self.resize(
            900,
            600
        )

        # =====================================================
        # MEMORY
        # =====================================================

        self.memory = MemoryManager()

        # =====================================================
        # SESSION
        # =====================================================

        # Session ini adalah workspace #0.
        self.session_id = str(
            uuid.uuid4()
        )

        # False = #0 temporary
        # True  = sedang membuka #1 - #10
        self.is_saved_session = False

        self.messages = []

        # #0 belum menjadi room aktif.
        self.memory.create_conversation_session(
            self.session_id
        )

        # =====================================================
        # WORKERS
        # =====================================================

        self.worker = None
        self.memory_worker = None

        # =====================================================
        # CENTRAL WIDGET
        # =====================================================

        central_widget = QWidget()

        self.setCentralWidget(
            central_widget
        )

        main_layout = QHBoxLayout(
            central_widget
        )

        # =====================================================
        # SIDEBAR
        # =====================================================

        sidebar_layout = QVBoxLayout()

        self.new_chat_button = QPushButton(
            "+ Percakapan Baru"
        )

        self.conversation_list = QListWidget()

        sidebar_layout.addWidget(
            self.new_chat_button
        )

        sidebar_layout.addWidget(
            self.conversation_list
        )

        sidebar_widget = QWidget()

        sidebar_widget.setLayout(
            sidebar_layout
        )

        sidebar_widget.setFixedWidth(
            230
        )

        main_layout.addWidget(
            sidebar_widget
        )

        # =====================================================
        # CHAT AREA
        # =====================================================

        chat_layout = QVBoxLayout()

        self.chat_area = QTextEdit()

        self.chat_area.setReadOnly(
            True
        )

        self.chat_area.setPlaceholderText(
            "Percakapan baru..."
        )

        chat_layout.addWidget(
            self.chat_area
        )

        # =====================================================
        # INPUT
        # =====================================================

        self.input_box = QLineEdit()

        self.input_box.setPlaceholderText(
            "Tulis pesan..."
        )

        self.send_button = QPushButton(
            "Kirim"
        )

        input_layout = QHBoxLayout()

        input_layout.addWidget(
            self.input_box
        )

        input_layout.addWidget(
            self.send_button
        )

        chat_layout.addLayout(
            input_layout
        )

        chat_widget = QWidget()

        chat_widget.setLayout(
            chat_layout
        )

        main_layout.addWidget(
            chat_widget
        )

        # =====================================================
        # EVENTS
        # =====================================================

        self.send_button.clicked.connect(
            self.send_message
        )

        self.input_box.returnPressed.connect(
            self.send_message
        )

        self.new_chat_button.clicked.connect(
            self.new_conversation
        )

        self.conversation_list.itemClicked.connect(
            self.open_conversation
        )

        # =====================================================
        # LOAD SIDEBAR
        # =====================================================

        self.refresh_conversation_list()

        self.input_box.setFocus()

    # =========================================================
    # SYSTEM PROMPT
    # =========================================================

    def build_system_prompt(self):

        memory_context = (
            self.memory.get_memory_context()
        )

        return f"""
Kamu adalah Local AI milik pengguna.

Gunakan memory pengguna berikut sebagai
informasi jangka panjang.

{memory_context}

Gunakan memory tersebut secara natural
ketika memang relevan dengan percakapan.

Jangan menyebut atau menjelaskan isi memory
kecuali pengguna memang menanyakannya.

Jawablah secara natural dan conversational.
""".strip()

    # =========================================================
    # CONVERSATION TITLE
    # =========================================================

    def generate_conversation_title(
        self,
        text
    ):

        title = " ".join(
            text.strip().split()
        )

        if len(title) > 35:

            title = (
                title[:35].rstrip()
                + "..."
            )

        if not title:

            title = "Percakapan Baru"

        return title

    # =========================================================
    # REFRESH SIDEBAR
    # =========================================================

    def refresh_conversation_list(self):

        self.conversation_list.clear()

        sessions = (
            self.memory.get_conversation_sessions()
        )

        for (
            session_id,
            title,
            slot,
            created_at,
            updated_at
        ) in sessions:

            item = QListWidgetItem(
                f"#{slot}  {title}"
            )

            item.setData(
                256,
                session_id
            )

            self.conversation_list.addItem(
                item
            )

    # =========================================================
    # ARCHIVE RAW CONVERSATION
    # =========================================================

    def archive_message(
        self,
        role,
        content
    ):

        try:

            self.memory.archive_conversation(
                session_id=self.session_id,
                role=role,
                content=content
            )

        except Exception as e:

            print(
                "[Conversation Archive Error]",
                e
            )

    # =========================================================
    # PROMOTE #0 -> #1
    # =========================================================

    def promote_current_conversation(self):

        # Kalau sedang membuka room #1-#10,
        # tidak ada #0 yang perlu dipromosikan.
        if self.is_saved_session:
            return

        # Kalau belum ada pesan,
        # jangan membuat room kosong.
        if not self.messages:
            return

        first_user_message = None

        for message in self.messages:

            if message["role"] == "user":

                first_user_message = (
                    message["content"]
                )

                break

        if first_user_message is None:
            return

        title = (
            self.generate_conversation_title(
                first_user_message
            )
        )

        self.memory.update_conversation_session_title(
            self.session_id,
            title
        )

        self.memory.promote_conversation_to_slot_one(
            self.session_id
        )

        self.is_saved_session = True

        self.refresh_conversation_list()

    # =========================================================
    # NEW CONVERSATION
    # =========================================================

    def new_conversation(self):

        # Jika sedang berada di #0 dan sudah ngobrol,
        # masukkan #0 ke #1.
        self.promote_current_conversation()

        # Jika sedang membuka room lama,
        # langsung buat workspace #0 baru.
        self.session_id = str(
            uuid.uuid4()
        )

        self.is_saved_session = False

        self.messages = []

        self.memory.create_conversation_session(
            self.session_id
        )

        self.chat_area.clear()

        self.conversation_list.clearSelection()

        self.input_box.clear()

        self.input_box.setFocus()

    # =========================================================
    # OPEN PREVIOUS CONVERSATION
    # =========================================================

    def open_conversation(
        self,
        item
    ):

        session_id = item.data(
            256
        )

        if not session_id:
            return

        rows = (
            self.memory.get_conversation_archive(
                session_id
            )
        )

        self.session_id = session_id

        self.is_saved_session = True

        self.messages = []

        self.chat_area.clear()

        for row in rows:

            (
                _id,
                _session_id,
                role,
                content,
                created_at
            ) = row

            if role not in {
                "user",
                "assistant"
            }:
                continue

            self.messages.append({
                "role": role,
                "content": content
            })

            if role == "user":

                self.chat_area.append(
                    f"<b>Sonatha:</b> {content}"
                )

            elif role == "assistant":

                self.chat_area.append(
                    f"<b>Qwen:</b> {content}"
                )

        self.input_box.setFocus()

    # =========================================================
    # SEND MESSAGE
    # =========================================================

    def send_message(self):

        text = (
            self.input_box.text()
            .strip()
        )

        if not text:
            return

        if (
            self.worker is not None
            and self.worker.isRunning()
        ):
            return

        # =====================================================
        # DISPLAY USER
        # =====================================================

        self.chat_area.append(
            f"<b>Sonatha:</b> {text}"
        )

        self.input_box.clear()

        # =====================================================
        # ARCHIVE USER
        # =====================================================

        self.archive_message(
            role="user",
            content=text
        )

        # =====================================================
        # UPDATE TEMPORARY TITLE
        # =====================================================

        if not self.is_saved_session:

            title = (
                self.generate_conversation_title(
                    text
                )
            )

            self.memory.update_conversation_session_title(
                self.session_id,
                title
            )

        # =====================================================
        # BUILD CONTEXT
        # =====================================================

        system_prompt = (
            self.build_system_prompt()
        )

        messages = [
            {
                "role": "system",
                "content": system_prompt
            }
        ]

        messages.extend(
            self.messages
        )

        messages.append({
            "role": "user",
            "content": text
        })

        # =====================================================
        # UI STATE
        # =====================================================

        self.input_box.setEnabled(
            False
        )

        self.send_button.setEnabled(
            False
        )

        self.new_chat_button.setEnabled(
            False
        )

        self.send_button.setText(
            "Berpikir..."
        )

        # =====================================================
        # QWEN WORKER
        # =====================================================

        self.worker = OllamaWorker(
            messages
        )

        self.worker.finished.connect(
            lambda answer,
            user_message=text:
                self.handle_response(
                    user_message,
                    answer
                )
        )

        self.worker.error.connect(
            self.handle_error
        )

        self.worker.start()

    # =========================================================
    # RESPONSE
    # =========================================================

    def handle_response(
        self,
        user_message,
        answer
    ):

        # =====================================================
        # DISPLAY ANSWER
        # =====================================================

        self.chat_area.append(
            f"<b>Yumina:</b> {answer}"
        )

        # =====================================================
        # ARCHIVE ASSISTANT
        # =====================================================

        self.archive_message(
            role="assistant",
            content=answer
        )

        # =====================================================
        # SAVE SESSION CONTEXT
        # =====================================================

        self.messages.append({
            "role": "user",
            "content": user_message
        })

        self.messages.append({
            "role": "assistant",
            "content": answer
        })

        # =====================================================
        # AUTO MEMORY
        # =====================================================

        self.start_memory_extraction(
            user_message
        )

        # =====================================================
        # REFRESH SIDEBAR
        # =====================================================

        if self.is_saved_session:

            self.refresh_conversation_list()

        # =====================================================
        # UI READY
        # =====================================================

        self.finish_request()

    # =========================================================
    # MEMORY EXTRACTION
    # =========================================================

    def start_memory_extraction(
        self,
        user_message
    ):

        if (
            self.memory_worker is not None
            and self.memory_worker.isRunning()
        ):
            return

        self.memory_worker = MemoryWorker(
            user_message
        )

        self.memory_worker.saved.connect(
            self.handle_memory_saved
        )

        self.memory_worker.start()

    # =========================================================
    # MEMORY STATUS
    # =========================================================

    def handle_memory_saved(
        self,
        message
    ):

        self.chat_area.append(
            f"<small><i>🧠 {message}</i></small>"
        )

    # =========================================================
    # ERROR
    # =========================================================

    def handle_error(
        self,
        error_message
    ):

        self.chat_area.append(
            f"<b>Error:</b> {error_message}"
        )

        self.finish_request()

    # =========================================================
    # FINISH REQUEST
    # =========================================================

    def finish_request(self):

        self.input_box.setEnabled(
            True
        )

        self.send_button.setEnabled(
            True
        )

        self.new_chat_button.setEnabled(
            True
        )

        self.send_button.setText(
            "Kirim"
        )

        self.input_box.setFocus()
    # =========================================================
    # APP CLOSE
    # =========================================================

    def closeEvent(self, event):

        # Jika sedang berada di #0 dan sudah memiliki
        # percakapan, simpan #0 menjadi #1 sebelum
        # aplikasi benar-benar ditutup.
        self.promote_current_conversation()

        event.accept()

def main():

    app = QApplication(
        sys.argv
    )

    window = MainWindow()

    window.show()

    sys.exit(
        app.exec()
    )


if __name__ == "__main__":

    main()