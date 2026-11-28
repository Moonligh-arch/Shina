import threading
from datetime import datetime
from typing import Optional, Set

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from shina_core.engine import ShinaEngine
from .avatar_canvas import AvatarCanvas
from .chat_view import ChatView
from .gallery_view import GalleryView

_ACTIVE_WORKERS: Set["StreamWorker"] = set()


def _short_date(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str)
        now = datetime.now()
        if dt.date() == now.date():
            return dt.strftime("%H:%M")
        return dt.strftime("%d/%m")
    except ValueError:
        return ""


class StreamWorker(QObject):
    idle_bubble_ready = Signal(str)
    chunk_ready = Signal(str)
    finished_turn = Signal(int, str, str)

    def __init__(
        self,
        engine: ShinaEngine,
        text: str = "",
        idle_mode: bool = False,
    ) -> None:
        super().__init__()
        self._engine = engine
        self._text = text
        self._idle_mode = idle_mode
        self._cancelled = threading.Event()
        self._thread = threading.Thread(
            target=self._run,
            name="ShinaStreamWorker",
            daemon=True,
        )

    def start(self) -> None:
        _ACTIVE_WORKERS.add(self)
        self._thread.start()

    def isRunning(self) -> bool:
        return self._thread.is_alive()

    def cancel(self, timeout: float = 0.8) -> None:
        self._cancelled.set()
        if self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def _run(self) -> None:
        try:
            if self._idle_mode:
                stream = self._engine.idle_followup_stream()
                started = False
                try:
                    for tok in stream:
                        if self._cancelled.is_set():
                            break
                        if not started:
                            started = True
                            self.idle_bubble_ready.emit(
                                self._engine.get_badge()
                            )
                        self.chunk_ready.emit(tok)
                finally:
                    stream.close()
                if not self._cancelled.is_set():
                    self.finished_turn.emit(0, "", "")
                return

            def on_st(s: str) -> None:
                if not self._cancelled.is_set():
                    self.chunk_ready.emit(s)

            stream = self._engine.chat_stream(
                self._text, on_status=on_st
            )
            try:
                for tok in stream:
                    if self._cancelled.is_set():
                        break
                    self.chunk_ready.emit(tok)
            finally:
                stream.close()

            if self._cancelled.is_set():
                return
            art_id = int(self._engine.last_artwork_id or 0)
            art_title = self._engine.last_artwork_title
            self.finished_turn.emit(art_id, art_title, "")
        except Exception as exc:
            if not self._cancelled.is_set():
                self.finished_turn.emit(0, "", str(exc))
        finally:
            _ACTIVE_WORKERS.discard(self)


class MainWindow(QMainWindow):
    def __init__(
        self, engine: Optional[ShinaEngine] = None
    ) -> None:
        super().__init__()
        self.engine = engine or ShinaEngine()
        self._worker: Optional[StreamWorker] = None
        self._idle_bubble_open: bool = False
        self.setWindowTitle("Shina")
        self.resize(980, 640)
        self.setMinimumSize(780, 500)
        self._build_ui()
        self._sync_avatar()
        self._refresh_artworks_badge()
        self._load_active_session_ui()

        self._sync_timer = QTimer(self)
        self._sync_timer.timeout.connect(self._sync_avatar)
        self._sync_timer.start(2500)

        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._on_idle_timeout)
        self._schedule_next_idle()

    def _build_ui(self) -> None:
        root = QWidget()
        root.setStyleSheet("background: #0f111a;")
        self.setCentralWidget(root)

        split = QHBoxLayout(root)
        split.setContentsMargins(0, 0, 0, 0)
        split.setSpacing(0)

        self.avatar = AvatarCanvas()
        self.avatar.setFixedWidth(310)
        split.addWidget(self.avatar)

        sep = QFrame()
        sep.setFixedWidth(1)
        sep.setStyleSheet("background: #1f2438;")
        split.addWidget(sep)

        right = QWidget()
        rlay = QVBoxLayout(right)
        rlay.setContentsMargins(0, 0, 0, 0)
        rlay.setSpacing(0)

        top = QFrame()
        top.setFixedHeight(52)
        top.setStyleSheet(
            "QFrame {"
            " background: #131624;"
            " border-bottom: 1px solid #1f2438;"
            "}"
        )
        tlay = QHBoxLayout(top)
        tlay.setContentsMargins(16, 0, 16, 0)
        tlay.setSpacing(8)

        self.btn_history = QPushButton("🕘 Riwayat")
        self.btn_history.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_history.setStyleSheet(
            "QPushButton {"
            " background: #1d2236; color: #d5defa;"
            " border: 1px solid #2b324d; border-radius: 8px;"
            " padding: 5px 11px; font-size: 12px; font-weight: 600;"
            "}"
            "QPushButton:hover { background: #262d47; }"
        )
        self.btn_history.clicked.connect(self._show_history_menu)
        tlay.addWidget(self.btn_history)

        self.lbl_title = QLabel("Obrolan Baru")
        self.lbl_title.setStyleSheet(
            "color: #dce2f7; font-size: 13px;"
            " font-weight: 600; border: none; padding-left: 4px;"
        )
        tlay.addWidget(self.lbl_title, 1)

        self.btn_gallery = QPushButton("🎨 Koleksi Karya (0)")
        self.btn_gallery.setCursor(Qt.CursorShape.PointingHandCursor)
        self._apply_gallery_btn_style(active=False)
        self.btn_gallery.clicked.connect(self._toggle_gallery_view)
        tlay.addWidget(self.btn_gallery)

        self.btn_new = QPushButton("+ Obrolan Baru")
        self.btn_new.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_new.setStyleSheet(
            "QPushButton {"
            " background: #1d2236; color: #b8c2e0;"
            " border: 1px solid #2b324d; border-radius: 8px;"
            " padding: 5px 12px; font-size: 12px;"
            "}"
            "QPushButton:hover { background: #262d47; color: #eef2ff; }"
        )
        self.btn_new.clicked.connect(self._on_new_session)
        tlay.addWidget(self.btn_new)
        rlay.addWidget(top)

        self.stack = QStackedWidget()

        chat_page = QWidget()
        c_lay = QVBoxLayout(chat_page)
        c_lay.setContentsMargins(0, 0, 0, 0)
        c_lay.setSpacing(0)

        self.chat = ChatView()
        self.chat.open_artwork_requested.connect(
            self._open_artwork_in_gallery
        )
        c_lay.addWidget(self.chat, 1)

        bar = QFrame()
        bar.setStyleSheet(
            "QFrame {"
            " background: #131624;"
            " border-top: 1px solid #1f2438;"
            "}"
        )
        blay = QHBoxLayout(bar)
        blay.setContentsMargins(16, 12, 16, 12)
        blay.setSpacing(10)

        self.inp = QLineEdit()
        self.inp.setPlaceholderText("Ketik pesan ke Shina...")
        self.inp.setStyleSheet(
            "QLineEdit {"
            " background: #1b2032; color: #f2f5ff;"
            " border: 1px solid #2a314d; border-radius: 12px;"
            " padding: 10px 14px; font-size: 13.5px;"
            "}"
            "QLineEdit:focus { border: 1px solid #ff7597; }"
            "QLineEdit:disabled { color: #6e7691; }"
        )
        self.inp.textEdited.connect(self._on_user_typing)
        self.inp.returnPressed.connect(self._on_send)
        blay.addWidget(self.inp, 1)

        self.btn_send = QPushButton("Kirim")
        self.btn_send.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_send.setStyleSheet(
            "QPushButton {"
            " background: #ff6b9d; color: #ffffff;"
            " border: none; border-radius: 12px;"
            " padding: 10px 20px; font-size: 13.5px;"
            " font-weight: 600;"
            "}"
            "QPushButton:hover { background: #ff82ad; }"
            "QPushButton:disabled { background: #3a3f58; }"
        )
        self.btn_send.clicked.connect(self._on_send)
        blay.addWidget(self.btn_send)

        c_lay.addWidget(bar)
        self.stack.addWidget(chat_page)

        self.gallery = GalleryView()
        self.gallery.delete_artwork_requested.connect(
            self._on_delete_artwork
        )
        self.stack.addWidget(self.gallery)

        rlay.addWidget(self.stack, 1)
        split.addWidget(right, 1)

    def _schedule_next_idle(self) -> None:
        self._idle_timer.stop()
        delay_ms = self.engine.next_idle_delay_ms()
        if delay_ms > 0:
            self._idle_timer.start(delay_ms)

    def _on_user_typing(self, txt: str) -> None:
        if not txt.strip() or not self._idle_timer.isActive():
            return
        if self._idle_timer.remainingTime() < 25000:
            self._idle_timer.start(25000)

    def _on_idle_timeout(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        if self.inp.text().strip():
            self._idle_timer.start(25000)
            return
        if self.stack.currentIndex() != 0:
            self._idle_timer.start(20000)
            return

        gate_ms = self.engine.check_idle_gate_ms()
        if gate_ms < 0:
            return
        if gate_ms > 0:
            self._idle_timer.start(gate_ms)
            return

        self._idle_bubble_open = False
        self._set_busy(True)
        self._worker = StreamWorker(
            self.engine, "", idle_mode=True
        )
        self._worker.idle_bubble_ready.connect(
            self._on_idle_bubble_ready
        )
        self._worker.chunk_ready.connect(
            self.chat.append_shina_token
        )
        self._worker.finished_turn.connect(self._on_done)
        self._worker.start()

    def _on_idle_bubble_ready(self, badge: str) -> None:
        self._idle_bubble_open = True
        self._sync_avatar()
        self.chat.start_shina_bubble(badge)

    def _apply_gallery_btn_style(self, active: bool) -> None:
        if active:
            self.btn_gallery.setStyleSheet(
                "QPushButton {"
                " background: #ff6b9d; color: #ffffff;"
                " border: none; border-radius: 8px;"
                " padding: 5px 12px; font-size: 12px; font-weight: 600;"
                "}"
                "QPushButton:hover { background: #ff82ad; }"
            )
        else:
            self.btn_gallery.setStyleSheet(
                "QPushButton {"
                " background: #221d33; color: #ff9ebb;"
                " border: 1px solid #3c2d52; border-radius: 8px;"
                " padding: 5px 12px; font-size: 12px; font-weight: 600;"
                "}"
                "QPushButton:hover { background: #2e2545; }"
            )

    def _refresh_header_title(self) -> None:
        in_gallery = self.stack.currentIndex() == 1
        if in_gallery:
            self.lbl_title.setText("Koleksi Karya Shina")
            return
        sess = self.engine.memory.get_session(
            self.engine.current_session_id
        )
        title = str(sess["title"]) if sess else "Obrolan Pribadi"
        self.lbl_title.setText(title)

    def _refresh_artworks_badge(self) -> None:
        items = self.engine.list_artworks()
        in_gallery = self.stack.currentIndex() == 1
        if in_gallery:
            self.btn_gallery.setText("💬 Kembali ke Chat")
        else:
            self.btn_gallery.setText(
                f"🎨 Koleksi Karya ({len(items)})"
            )
        self._apply_gallery_btn_style(active=in_gallery)
        if in_gallery:
            self.gallery.set_artworks(items)

    def _load_active_session_ui(self) -> None:
        msgs = self.engine.get_current_messages()
        self.chat.load_messages(msgs, self.engine.get_badge())
        self._refresh_header_title()

    def _show_history_menu(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        menu = QMenu(self)
        menu.setStyleSheet(
            "QMenu {"
            " background: #171b2b; color: #e4e9fc;"
            " border: 1px solid #2b3352; border-radius: 10px;"
            " padding: 6px;"
            "}"
            "QMenu::item {"
            " padding: 8px 14px; border-radius: 6px; font-size: 12.5px;"
            "}"
            "QMenu::item:selected {"
            " background: #272f4a; color: #ff9ebb;"
            "}"
            "QMenu::separator {"
            " height: 1px; background: #252c45; margin: 5px 4px;"
            "}"
        )
        hdr_act = menu.addAction("Riwayat Percakapan (Maks 5 Sesi)")
        hdr_act.setEnabled(False)
        menu.addSeparator()

        sessions = self.engine.list_sessions()
        if not sessions:
            empty_act = menu.addAction("Belum ada riwayat tersimpan")
            empty_act.setEnabled(False)
        else:
            for s in sessions:
                sid = int(s["id"])
                is_cur = sid == self.engine.current_session_id
                mark = "● " if is_cur else "   "
                t_str = _short_date(str(s.get("updated_at", "")))
                cnt = int(s.get("msg_count", 0))
                suffix = (
                    f"  ({cnt // 2} chat • {t_str})"
                    if cnt else "  (baru)"
                )
                act = menu.addAction(f"{mark}{s['title']}{suffix}")
                act.triggered.connect(
                    lambda _c=False, target=sid: (
                        self._on_switch_session(target)
                    )
                )

        pos = self.btn_history.mapToGlobal(
            self.btn_history.rect().bottomLeft()
        )
        menu.exec(pos)

    def _on_switch_session(self, session_id: int) -> None:
        if self._worker and self._worker.isRunning():
            return
        msgs = self.engine.switch_session(session_id)
        self.stack.setCurrentIndex(0)
        self.chat.load_messages(msgs, self.engine.get_badge())
        self._refresh_artworks_badge()
        self._refresh_header_title()
        self._schedule_next_idle()
        self.inp.setFocus()

    def _toggle_gallery_view(self) -> None:
        if self.stack.currentIndex() == 0:
            self.gallery.set_artworks(self.engine.list_artworks())
            self.stack.setCurrentIndex(1)
        else:
            self.stack.setCurrentIndex(0)
            self.inp.setFocus()
        self._refresh_artworks_badge()
        self._refresh_header_title()

    def _open_artwork_in_gallery(self, artwork_id: int) -> None:
        self.gallery.set_artworks(self.engine.list_artworks())
        self.stack.setCurrentIndex(1)
        self._refresh_artworks_badge()
        self._refresh_header_title()
        self.gallery.open_preview(artwork_id)

    def _on_delete_artwork(self, artwork_id: int) -> None:
        self.engine.delete_artwork(artwork_id)
        self._refresh_artworks_badge()
        if self.stack.currentIndex() == 0:
            self._load_active_session_ui()

    def _sync_avatar(self) -> None:
        with self.engine.state._lock:
            mood = str(self.engine.state.data.get("mood", "warm"))
        self.avatar.set_status(
            mood,
            self.engine.get_badge(),
            self.engine.format_now(),
        )

    def _set_busy(self, busy: bool) -> None:
        self.inp.setEnabled(not busy)
        self.btn_send.setEnabled(not busy)
        self.btn_new.setEnabled(not busy)
        self.btn_history.setEnabled(not busy)
        if busy:
            self.inp.setPlaceholderText("Shina lagi mengetik...")
        else:
            self.inp.setPlaceholderText("Ketik pesan ke Shina...")
            if self.stack.currentIndex() == 0:
                self.inp.setFocus()

    def _on_new_session(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        self.engine.new_session()
        self.stack.setCurrentIndex(0)
        self.chat.clear_bubbles()
        self.chat.add_notice(
            "Obrolan baru dimulai — ingatan & hati Shina tetap nyambung"
        )
        self._refresh_artworks_badge()
        self._refresh_header_title()
        self._sync_avatar()
        self._schedule_next_idle()
        self.inp.setFocus()

    def _on_send(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        txt = self.inp.text().strip()
        if not txt:
            return
        self._idle_timer.stop()
        if self.stack.currentIndex() != 0:
            self.stack.setCurrentIndex(0)
            self._refresh_artworks_badge()
        self.inp.clear()
        self.chat.add_user_bubble(txt)
        self._sync_avatar()
        self.chat.start_shina_bubble(self.engine.get_badge())
        self._idle_bubble_open = True
        self._set_busy(True)

        self._worker = StreamWorker(
            self.engine, txt, idle_mode=False
        )
        self._worker.chunk_ready.connect(
            self.chat.append_shina_token
        )
        self._worker.finished_turn.connect(self._on_done)
        self._worker.start()

    def _on_done(
        self, art_id: int, art_title: str, err: str
    ) -> None:
        if err and self._idle_bubble_open:
            self.chat.append_shina_token(
                f"\n[Koneksi terputus: {err}]"
            )
        if self._idle_bubble_open:
            self.chat.finish_shina_bubble(
                artwork_id=art_id if art_id > 0 else None,
                artwork_title=art_title,
            )
        self._idle_bubble_open = False
        self._set_busy(False)
        self._refresh_artworks_badge()
        self._refresh_header_title()
        self._sync_avatar()
        self._schedule_next_idle()

    def closeEvent(self, event) -> None:
        self._sync_timer.stop()
        self._idle_timer.stop()
        self.avatar.hide()
        if self._worker and self._worker.isRunning():
            try:
                self._worker.idle_bubble_ready.disconnect()
                self._worker.chunk_ready.disconnect()
                self._worker.finished_turn.disconnect()
            except RuntimeError:
                pass
            self._worker.cancel(timeout=0.8)
        self.engine.shutdown(timeout=1.5)
        super().closeEvent(event)
