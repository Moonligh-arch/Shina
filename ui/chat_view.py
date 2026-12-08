from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)


def split_chat_bubbles(text: str, max_bubbles: int = 10) -> List[str]:
    """Memecah teks ber-baris kosong (\\n\\n) menjadi maksimal 10 gelembung rapi."""
    parts = [p.strip() for p in text.split("\n\n") if p.strip()]
    if not parts:
        return []
    if len(parts) <= max_bubbles:
        return parts
    head = parts[: max_bubbles - 1]
    tail = "\n\n".join(parts[max_bubbles - 1 :])
    return head + [tail]


class ChatView(QScrollArea):
    open_artwork_requested = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(
            "QScrollArea { background: #0f111a; border: none; }"
        )

        self._host = QWidget()
        self._host.setStyleSheet("background: #0f111a;")
        self._vbox = QVBoxLayout(self._host)
        self._vbox.setContentsMargins(18, 18, 18, 18)
        self._vbox.setSpacing(5)
        self._vbox.addStretch(1)
        self.setWidget(self._host)

        self._cur_label: Optional[QLabel] = None
        self._cur_box: Optional[QVBoxLayout] = None
        self._cur_buf: str = ""
        self._turn_rows: List[QHBoxLayout] = []

    def _scroll_bottom(self) -> None:
        QTimer.singleShot(
            15,
            lambda: self.verticalScrollBar().setValue(
                self.verticalScrollBar().maximum()
            ),
        )

    def add_user_bubble(
        self,
        text: str,
        image_paths: Optional[List[str]] = None,
        doc_names: Optional[List[str]] = None,
    ) -> None:
        clean_txt = text.strip()
        imgs = [p for p in (image_paths or []) if Path(p).is_file()]
        docs = [d for d in (doc_names or []) if d.strip()]
        if not clean_txt and not imgs and not docs:
            return

        row = QHBoxLayout()
        row.setContentsMargins(0, 8, 0, 0)
        row.addStretch(1)

        card = QFrame()
        card.setMaximumWidth(460)
        card.setStyleSheet(
            "QFrame {"
            " background: #2c3863;"
            " border-radius: 15px;"
            " padding: 2px;"
            "}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(6)

        for img_path in imgs:
            pix = QPixmap(img_path)
            if not pix.isNull():
                scaled = pix.scaled(
                    220,
                    160,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
                pic_lbl = QLabel()
                pic_lbl.setPixmap(scaled)
                pic_lbl.setStyleSheet(
                    "border-radius: 8px; background: #1c2442; padding: 2px;"
                )
                lay.addWidget(pic_lbl)

        for doc in docs:
            doc_lbl = QLabel(f"📄 {doc}")
            doc_lbl.setStyleSheet(
                "color: #dce4ff; font-size: 12px; font-weight: 600;"
                " background: #222c50; border-radius: 7px; padding: 4px 8px;"
            )
            lay.addWidget(doc_lbl)

        if clean_txt:
            lbl = QLabel(clean_txt)
            lbl.setTextFormat(Qt.TextFormat.PlainText)
            lbl.setWordWrap(True)
            lbl.setTextInteractionFlags(
                Qt.TextInteractionFlag.TextSelectableByMouse
            )
            lbl.setStyleSheet(
                "color: #f4f6ff; font-size: 13.5px; background: none;"
            )
            lay.addWidget(lbl)

        row.addWidget(card)
        self._vbox.insertLayout(self._vbox.count() - 1, row)
        self._scroll_bottom()

    def start_shina_bubble(
        self, badge: str, continuation: bool = False
    ) -> None:
        row = QHBoxLayout()
        card = QFrame()
        card.setMaximumWidth(490)
        card.setSizePolicy(
            QSizePolicy.Policy.Preferred,
            QSizePolicy.Policy.Minimum,
        )
        card.setStyleSheet(
            "QFrame {"
            " background: #191d2d;"
            " border: 1px solid #262c43;"
            " border-radius: 15px;"
            "}"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 10, 14, 10)
        lay.setSpacing(6)

        if not continuation:
            row.setContentsMargins(0, 8, 0, 0)
            self._turn_rows = [row]
            hdr = QLabel(f"Yumina Shina  •  {badge}")
            hdr.setStyleSheet(
                "color: #ff8fab; font-size: 11px; font-weight: 600;"
                " border: none; background: none;"
            )
            lay.addWidget(hdr)
        else:
            row.setContentsMargins(0, 0, 0, 0)
            self._turn_rows.append(row)

        body = QLabel("...")
        body.setTextFormat(Qt.TextFormat.PlainText)
        body.setWordWrap(True)
        body.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
        )
        body.setStyleSheet(
            "color: #eaeeff; font-size: 13.5px;"
            " border: none; background: none;"
        )
        lay.addWidget(body)

        row.addWidget(card)
        row.addStretch(1)
        self._vbox.insertLayout(self._vbox.count() - 1, row)

        self._cur_label = body
        self._cur_box = lay
        self._cur_buf = ""
        self._scroll_bottom()

    def append_shina_token(self, token: str) -> None:
        if not self._cur_label:
            return
        self._cur_buf += token
        self._cur_label.setText(self._cur_buf.strip() or "...")
        self._scroll_bottom()

    def discard_open_shina_bubbles(self) -> None:
        for row in self._turn_rows:
            self._vbox.removeItem(row)
            while row.count():
                sub = row.takeAt(0)
                if sub.widget():
                    sub.widget().deleteLater()
            row.deleteLater()
        self._turn_rows = []
        self._cur_label = None
        self._cur_box = None
        self._cur_buf = ""

    def _attach_artwork_chip(
        self,
        box: QVBoxLayout,
        artwork_id: int,
        artwork_title: str = "",
    ) -> None:
        short = (
            (artwork_title[:30] + "…")
            if len(artwork_title) > 31
            else (artwork_title or "Karya Baru")
        )
        btn = QPushButton(f"🎨 Tersimpan di Koleksi Karya: {short}  •  Lihat")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            "QPushButton {"
            " background: #232842; color: #ff9ebb;"
            " border: 1px solid #353e63; border-radius: 9px;"
            " padding: 6px 11px; font-size: 11.5px; font-weight: 600;"
            " text-align: left;"
            "}"
            "QPushButton:hover { background: #2d3456; color: #ffc2d4; }"
        )
        btn.clicked.connect(
            lambda _c=False, aid=int(artwork_id): (
                self.open_artwork_requested.emit(aid)
            )
        )
        box.addWidget(btn)

    def finish_shina_bubble(
        self,
        artwork_id: Optional[int] = None,
        artwork_title: str = "",
    ) -> None:
        if artwork_id and self._cur_box:
            self._attach_artwork_chip(
                self._cur_box, int(artwork_id), artwork_title
            )
        self._cur_label = None
        self._cur_box = None
        self._turn_rows = []
        self._scroll_bottom()

    def load_messages(
        self, messages: List[Dict[str, Any]], fallback_badge: str
    ) -> None:
        self.clear_bubbles()
        for msg in messages:
            role = msg.get("role", "")
            content = str(msg.get("content", "")).strip()
            if not content:
                continue
            if role == "user":
                self.add_user_bubble(content)
            elif role == "assistant":
                badge = str(msg.get("badge") or fallback_badge)
                bubbles = split_chat_bubbles(content)
                art_id = msg.get("artwork_id")
                art_path = msg.get("artwork_path")
                has_valid_art = bool(
                    art_id and art_path and Path(str(art_path)).exists()
                )
                art_title = str(msg.get("artwork_title") or "")
                last_idx = len(bubbles) - 1
                for idx, chunk in enumerate(bubbles):
                    self.start_shina_bubble(badge, continuation=(idx > 0))
                    self.append_shina_token(chunk)
                    if idx == last_idx:
                        self.finish_shina_bubble(
                            artwork_id=int(art_id) if has_valid_art else None,
                            artwork_title=art_title,
                        )
        self._scroll_bottom()

    def add_notice(self, text: str) -> None:
        lbl = QLabel(text)
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl.setStyleSheet(
            "color: #7d86a3; font-size: 11.5px; padding: 4px;"
        )
        self._vbox.insertWidget(self._vbox.count() - 1, lbl)
        self._scroll_bottom()

    def clear_bubbles(self) -> None:
        self._cur_label = None
        self._cur_box = None
        self._cur_buf = ""
        self._turn_rows = []
        while self._vbox.count() > 1:
            item = self._vbox.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
            elif item.layout():
                while item.layout().count():
                    sub = item.layout().takeAt(0)
                    if sub.widget():
                        sub.widget().deleteLater()
