import random
import threading
from datetime import datetime
from pathlib import Path
from typing import Iterable, List, Optional, Set

from PySide6.QtCore import QMimeData, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QDragEnterEvent, QDropEvent, QImage, QKeyEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from shina_core.attachments import classify_attachment, save_clipboard_image
from shina_core.engine import ShinaEngine
from shina_core.llm import CancelToken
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
    next_bubble_ready = Signal()
    chunk_ready = Signal(str)
    finished_turn = Signal(int, str, str)

    def __init__(
        self,
        engine: ShinaEngine,
        text: str = "",
        idle_mode: bool = False,
        morning_mode: bool = False,
        bubble_delay_range: Optional[tuple[float, float]] = None,
        max_bubbles: int = 10,
        attachments: Optional[List[str]] = None,
    ) -> None:
        super().__init__()
        self._engine = engine
        self._text = text
        self._idle_mode = idle_mode
        self._morning_mode = morning_mode
        self._bubble_delay_range = bubble_delay_range
        self._max_bubbles = max(1, int(max_bubbles))
        self._attachments = list(attachments or [])
        self._cancel_token = CancelToken()
        self._thread = threading.Thread(
            target=self._run,
            name="ShinaStreamWorker",
            daemon=True,
        )

    @property
    def is_idle(self) -> bool:
        return self._idle_mode or self._morning_mode

    def start(self) -> None:
        _ACTIVE_WORKERS.add(self)
        self._thread.start()

    def isRunning(self) -> bool:
        return self._thread.is_alive()

    def cancel(self, timeout: float = 0.8) -> None:
        self._cancel_token.cancel()
        if self._thread.is_alive():
            self._thread.join(timeout=timeout)

    def _pump_stream_bubbles(
        self, stream: Iterable[str], is_idle: bool
    ) -> bool:
        """Alirkan token ke UI sambil memecah \\n\\n menjadi maks 3 gelembung berjeda."""
        pending = ""
        bubble_idx = 0
        waiting_next = False
        idle_opened = False
        has_emitted_in_bubble = False

        def emit_text(text: str) -> None:
            nonlocal idle_opened, has_emitted_in_bubble
            if not text:
                return
            if is_idle and not idle_opened:
                if not text.strip():
                    return
                idle_opened = True
                self.idle_bubble_ready.emit(self._engine.get_badge())
            self.chunk_ready.emit(text)
            if text.strip():
                has_emitted_in_bubble = True

        def open_next_bubble() -> bool:
            nonlocal bubble_idx, waiting_next, has_emitted_in_bubble
            lo, hi = self._bubble_delay_range or getattr(
                self._engine, "last_bubble_delay_range", (0.55, 0.85)
            )
            delay = random.uniform(lo, hi) if hi > 0 else 0.0
            if delay > 0 and self._cancel_token.wait(delay):
                return False
            self.next_bubble_ready.emit()
            bubble_idx += 1
            waiting_next = False
            has_emitted_in_bubble = False
            return True

        for tok in stream:
            if self._cancel_token.is_set():
                return False
            pending += tok

            while pending:
                if waiting_next:
                    if not pending.strip():
                        pending = ""
                        break
                    pending = pending.lstrip()
                    if not open_next_bubble():
                        return False

                if bubble_idx < (self._max_bubbles - 1) and "\n\n" in pending:
                    before, after = pending.split("\n\n", 1)
                    if not has_emitted_in_bubble and not before.strip():
                        pending = after.lstrip()
                        continue
                    emit_text(before.rstrip())
                    has_emitted_in_bubble = False
                    waiting_next = True
                    pending = after.lstrip()
                    continue

                if bubble_idx < (self._max_bubbles - 1) and pending.endswith("\n"):
                    head = pending[:-1]
                    if head and (has_emitted_in_bubble or head.strip()):
                        emit_text(head)
                    pending = "\n"
                    break

                if not has_emitted_in_bubble:
                    if not pending.strip():
                        break
                    pending = pending.lstrip("\n")
                emit_text(pending)
                pending = ""

        if self._cancel_token.is_set():
            return False
        if pending.strip():
            if waiting_next and not open_next_bubble():
                return False
            emit_text(pending.strip() if waiting_next else pending.rstrip())
        return True

    def _run(self) -> None:
        try:
            if self._morning_mode:
                stream = self._engine.morning_greeting_stream(
                    cancel_token=self._cancel_token
                )
                try:
                    ok = self._pump_stream_bubbles(stream, is_idle=True)
                finally:
                    stream.close()
                if ok and not self._cancel_token.is_set():
                    self.finished_turn.emit(0, "", "")
                return

            if self._idle_mode:
                stream = self._engine.idle_followup_stream(
                    cancel_token=self._cancel_token
                )
                try:
                    ok = self._pump_stream_bubbles(stream, is_idle=True)
                finally:
                    stream.close()
                if ok and not self._cancel_token.is_set():
                    self.finished_turn.emit(0, "", "")
                return

            def on_st(s: str) -> None:
                if not self._cancel_token.is_set():
                    self.chunk_ready.emit(s)

            stream = self._engine.chat_stream(
                self._text,
                on_status=on_st,
                attachments=self._attachments,
            )
            try:
                ok = self._pump_stream_bubbles(stream, is_idle=False)
            finally:
                stream.close()

            if not ok or self._cancel_token.is_set():
                return
            art_id = int(self._engine.last_artwork_id or 0)
            art_title = self._engine.last_artwork_title
            self.finished_turn.emit(art_id, art_title, "")
        except Exception as exc:
            if not self._cancel_token.is_set():
                self.finished_turn.emit(0, "", str(exc))
        finally:
            _ACTIVE_WORKERS.discard(self)


class ChatInputBox(QPlainTextEdit):
    """Kotak ketik multi-baris: Enter kirim pesan, Shift+Enter baris baru."""

    textEdited = Signal(str)
    returnPressed = Signal()
    imagePasted = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._programmatic = False
        self.setTabChangesFocus(True)
        self.document().setDocumentMargin(2)
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.setFixedHeight(44)
        self.textChanged.connect(self._on_text_changed)

    def text(self) -> str:
        return self.toPlainText()

    def clear(self) -> None:
        self._programmatic = True
        try:
            super().clear()
        finally:
            self._programmatic = False
        self._sync_height()

    def _on_text_changed(self) -> None:
        self._sync_height()
        if not self._programmatic:
            self.textEdited.emit(self.toPlainText())

    def _sync_height(self) -> None:
        lines = max(1, int(round(self.document().size().height())))
        line_h = max(18, self.fontMetrics().lineSpacing())
        vis_lines = min(5, lines)
        target_h = 44 + (vis_lines - 1) * line_h
        if self.height() != target_h:
            self.setFixedHeight(target_h)
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded
            if lines > 5
            else Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._sync_height()

    def canInsertFromMimeData(self, source: QMimeData) -> bool:
        if source.hasImage():
            return True
        return super().canInsertFromMimeData(source)

    def insertFromMimeData(self, source: QMimeData) -> None:
        if source.hasImage():
            img = source.imageData()
            if isinstance(img, QImage) and not img.isNull():
                saved = save_clipboard_image(img)
                if saved:
                    self.imagePasted.emit(saved)
                    return
        super().insertFromMimeData(source)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & (
                Qt.KeyboardModifier.ShiftModifier
                | Qt.KeyboardModifier.AltModifier
            ):
                self.insertPlainText("\n")
                return
            self.returnPressed.emit()
            return
        super().keyPressEvent(event)


class MainWindow(QMainWindow):
    def __init__(
        self, engine: Optional[ShinaEngine] = None
    ) -> None:
        super().__init__()
        self.engine = engine or ShinaEngine()
        self._worker: Optional[StreamWorker] = None
        self._idle_bubble_open: bool = False
        self._pending_attachments: List[str] = []
        self.setAcceptDrops(True)
        self.setWindowTitle("Yumina Shina")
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
        QTimer.singleShot(650, self._maybe_morning_greeting)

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

        self._attach_strip = QFrame()
        self._attach_strip.setStyleSheet(
            "QFrame {"
            " background: #141828;"
            " border-top: 1px solid #1f2438;"
            "}"
        )
        self._attach_lay = QHBoxLayout(self._attach_strip)
        self._attach_lay.setContentsMargins(16, 6, 16, 4)
        self._attach_lay.setSpacing(6)
        self._attach_lay.addStretch(1)
        self._attach_strip.hide()
        c_lay.addWidget(self._attach_strip)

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

        self.btn_attach = QPushButton("📎")
        self.btn_attach.setFixedSize(44, 44)
        self.btn_attach.setToolTip(
            "Lampirkan gambar (Vision) atau file teks/kode/PDF ringan"
        )
        self.btn_attach.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_attach.setStyleSheet(
            "QPushButton {"
            " background: #1b2032; color: #c7d1f5;"
            " border: 1px solid #2a314d; border-radius: 12px;"
            " font-size: 16px;"
            "}"
            "QPushButton:hover { background: #262d47; border-color: #ff7597; }"
            "QPushButton:disabled { color: #5c647d; }"
        )
        self.btn_attach.clicked.connect(self._on_pick_attachments)
        blay.addWidget(self.btn_attach, 0, Qt.AlignmentFlag.AlignBottom)

        self.inp = ChatInputBox()
        self.inp.setPlaceholderText(
            "Ketik pesan ke Yumina Shina... (Shift+Enter baris baru)"
        )
        self.inp.setStyleSheet(
            "QPlainTextEdit {"
            " background: #1b2032; color: #f2f5ff;"
            " border: 1px solid #2a314d; border-radius: 12px;"
            " padding: 7px 14px; font-size: 13.5px;"
            "}"
            "QPlainTextEdit:focus { border: 1px solid #ff7597; }"
            "QPlainTextEdit:disabled { color: #6e7691; }"
        )
        self.inp.textEdited.connect(self._on_user_typing)
        self.inp.returnPressed.connect(self._on_send)
        self.inp.imagePasted.connect(lambda p: self._add_attachments([p]))
        blay.addWidget(self.inp, 1)

        self.btn_send = QPushButton("Kirim")
        self.btn_send.setFixedHeight(44)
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
        blay.addWidget(self.btn_send, 0, Qt.AlignmentFlag.AlignBottom)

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

    def _preempt_idle_worker(self) -> None:
        if not (
            self._worker
            and self._worker.isRunning()
            and self._worker.is_idle
        ):
            return
        worker = self._worker
        self._worker = None
        for sig in (
            worker.idle_bubble_ready,
            worker.next_bubble_ready,
            worker.chunk_ready,
            worker.finished_turn,
        ):
            try:
                sig.disconnect()
            except RuntimeError:
                pass
        worker.cancel(timeout=0.5)
        if self._idle_bubble_open:
            self.chat.discard_open_shina_bubbles()
            self._idle_bubble_open = False
        self._set_busy(False)
        self._sync_avatar()

    def _on_user_typing(self, txt: str) -> None:
        if txt.strip():
            if (
                self._worker
                and self._worker.isRunning()
                and self._worker.is_idle
                and not self._idle_bubble_open
            ):
                self._preempt_idle_worker()
            if (
                self._idle_timer.isActive()
                and self._idle_timer.remainingTime() < 25000
            ):
                self._idle_timer.start(25000)

    def _on_idle_timeout(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        if self.inp.text().strip() or self._pending_attachments:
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
        self._set_busy(True, lock_input=False)
        self._worker = StreamWorker(
            self.engine, "", idle_mode=True
        )
        self._worker.idle_bubble_ready.connect(
            self._on_idle_bubble_ready
        )
        self._worker.next_bubble_ready.connect(
            self._on_next_bubble_ready
        )
        self._worker.chunk_ready.connect(
            self.chat.append_shina_token
        )
        self._worker.finished_turn.connect(self._on_done)
        self._worker.start()

    def _maybe_morning_greeting(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        if (
            self.stack.currentIndex() != 0
            or self.inp.text().strip()
            or self._pending_attachments
        ):
            return
        if not self.engine.has_pending_morning_greeting():
            return
        self._idle_bubble_open = False
        self._set_busy(True, lock_input=False)
        self._worker = StreamWorker(
            self.engine, "", morning_mode=True
        )
        self._worker.idle_bubble_ready.connect(
            self._on_idle_bubble_ready
        )
        self._worker.next_bubble_ready.connect(
            self._on_next_bubble_ready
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

    def _on_next_bubble_ready(self) -> None:
        if self._idle_bubble_open:
            self.chat.start_shina_bubble(
                self.engine.get_badge(), continuation=True
            )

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
            self.lbl_title.setText("Koleksi Karya Yumina Shina")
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
        if (
            self._worker
            and self._worker.isRunning()
            and not self._worker.is_idle
        ):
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
            if self._worker.is_idle:
                self._preempt_idle_worker()
            else:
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
            asleep = bool(self.engine.state.data.get("is_asleep", False))
        self.avatar.set_status(
            mood,
            self.engine.get_badge(),
            self.engine.format_now(),
            asleep=asleep,
        )

    def _set_busy(self, busy: bool, lock_input: bool = True) -> None:
        locked = busy and lock_input
        self.inp.setEnabled(not locked)
        self.btn_attach.setEnabled(not locked)
        self.btn_send.setEnabled(not locked)
        self.btn_new.setEnabled(not locked)
        self.btn_history.setEnabled(not locked)
        if locked:
            self.inp.setPlaceholderText("Yumina Shina lagi mengetik...")
        else:
            self.inp.setPlaceholderText(
                "Ketik pesan ke Yumina Shina... (Shift+Enter baris baru)"
            )
            if not busy and self.stack.currentIndex() == 0:
                self.inp.setFocus()

    def _on_new_session(self) -> None:
        if self._worker and self._worker.isRunning():
            if self._worker.is_idle:
                self._preempt_idle_worker()
            else:
                return
        self.engine.new_session()
        self.stack.setCurrentIndex(0)
        self.chat.clear_bubbles()
        self.chat.add_notice(
            "Obrolan baru dimulai — ingatan & hati Yumina Shina tetap nyambung"
        )
        self._refresh_artworks_badge()
        self._refresh_header_title()
        self._sync_avatar()
        self._schedule_next_idle()
        self.inp.setFocus()

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for u in event.mimeData().urls():
                if u.isLocalFile() and classify_attachment(Path(u.toLocalFile())) != "unsupported":
                    event.acceptProposedAction()
                    return
        super().dragEnterEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        if event.mimeData().hasUrls():
            paths = [
                u.toLocalFile()
                for u in event.mimeData().urls()
                if u.isLocalFile()
            ]
            if paths:
                self._add_attachments(paths)
                event.acceptProposedAction()
                return
        super().dropEvent(event)

    def _on_pick_attachments(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self,
            "Lampirkan Gambar atau Dokumen",
            "",
            "Semua Lampiran (*.png *.jpg *.jpeg *.webp *.bmp *.gif *.txt *.md *.py *.json *.yaml *.yml *.toml *.csv *.log *.pdf *.html *.css *.js *.ts *.sql *.sh);;"
            "Gambar (*.png *.jpg *.jpeg *.webp *.bmp *.gif);;"
            "Dokumen & Kode (*.txt *.md *.py *.pdf *.json *.csv *.log *.yaml *.yml *.sh)",
        )
        if files:
            self._add_attachments(files)

    def _add_attachments(self, paths: List[str]) -> None:
        for raw in paths:
            p = Path(raw)
            if not p.is_file():
                continue
            kind = classify_attachment(p)
            if kind == "unsupported":
                self.chat.add_notice(f"Format belum didukung: {p.name}")
                continue
            resolved = str(p.resolve())
            if resolved in self._pending_attachments:
                continue
            same_kind = sum(
                1 for item in self._pending_attachments
                if classify_attachment(Path(item)) == kind
            )
            if same_kind >= 2:
                lbl = "gambar" if kind == "image" else "dokumen"
                self.chat.add_notice(f"Maksimal 2 {lbl} per pesan ya.")
                continue
            self._pending_attachments.append(resolved)
        self._refresh_attachment_strip()

    def _remove_attachment(self, path_str: str) -> None:
        self._pending_attachments = [
            item for item in self._pending_attachments if item != path_str
        ]
        self._refresh_attachment_strip()

    def _clear_attachments(self) -> None:
        self._pending_attachments.clear()
        self._refresh_attachment_strip()

    def _refresh_attachment_strip(self) -> None:
        while self._attach_lay.count() > 1:
            sub = self._attach_lay.takeAt(0)
            if sub.widget():
                sub.widget().deleteLater()
        if not self._pending_attachments:
            self._attach_strip.hide()
            return
        for idx, p_str in enumerate(self._pending_attachments):
            p = Path(p_str)
            icon = "🖼️" if classify_attachment(p) == "image" else "📄"
            short = p.name if len(p.name) <= 22 else p.name[:19] + "…"
            chip = QPushButton(f"{icon} {short}  ✕")
            chip.setCursor(Qt.CursorShape.PointingHandCursor)
            chip.setStyleSheet(
                "QPushButton {"
                " background: #222842; color: #dfe6ff;"
                " border: 1px solid #353e63; border-radius: 8px;"
                " padding: 4px 10px; font-size: 11.5px;"
                "}"
                "QPushButton:hover { background: #33253a; border-color: #ff7597; }"
            )
            chip.clicked.connect(
                lambda _c=False, target=p_str: self._remove_attachment(target)
            )
            self._attach_lay.insertWidget(idx, chip)
        self._attach_strip.show()

    def _on_send(self) -> None:
        if self._worker and self._worker.isRunning():
            if self._worker.is_idle:
                self._preempt_idle_worker()
            else:
                return
        raw_txt = self.inp.text().replace("\r\n", "\n")
        txt = "\n".join(line.rstrip() for line in raw_txt.split("\n")).strip()
        atts = list(self._pending_attachments)
        if not txt and not atts:
            return
        self._idle_timer.stop()
        if self.stack.currentIndex() != 0:
            self.stack.setCurrentIndex(0)
            self._refresh_artworks_badge()
        self.inp.clear()
        self._clear_attachments()
        img_paths = [
            p for p in atts if classify_attachment(Path(p)) == "image"
        ]
        doc_names = [
            Path(p).name for p in atts if classify_attachment(Path(p)) == "document"
        ]
        self.chat.add_user_bubble(txt, image_paths=img_paths, doc_names=doc_names)
        self._sync_avatar()
        self.chat.start_shina_bubble(self.engine.get_badge())
        self._idle_bubble_open = True
        self._set_busy(True, lock_input=True)

        self._worker = StreamWorker(
            self.engine, txt, idle_mode=False, attachments=atts
        )
        self._worker.next_bubble_ready.connect(
            self._on_next_bubble_ready
        )
        self._worker.chunk_ready.connect(
            self.chat.append_shina_token
        )
        self._worker.finished_turn.connect(self._on_done)
        self._worker.start()

    def _maybe_morning_greeting(self) -> None:
        if self._worker and self._worker.isRunning():
            return
        if (
            self.stack.currentIndex() != 0
            or self.inp.text().strip()
            or self._pending_attachments
        ):
            return
        if not self.engine.has_pending_morning_greeting():
            return
        self._idle_bubble_open = False
        self._set_busy(True, lock_input=False)
        self._worker = StreamWorker(
            self.engine, "", morning_mode=True
        )
        self._worker.idle_bubble_ready.connect(
            self._on_idle_bubble_ready
        )
        self._worker.next_bubble_ready.connect(
            self._on_next_bubble_ready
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
        self._worker = None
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
        self.hide()
        if self._worker and self._worker.isRunning():
            for sig in (
                self._worker.idle_bubble_ready,
                self._worker.next_bubble_ready,
                self._worker.chunk_ready,
                self._worker.finished_turn,
            ):
                try:
                    sig.disconnect()
                except RuntimeError:
                    pass
            self._worker.cancel(timeout=0.8)
        self.engine.shutdown(timeout=8.0)
        super().closeEvent(event)
