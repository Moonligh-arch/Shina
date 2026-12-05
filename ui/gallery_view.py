import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from shina_core.state import MOOD_BADGES


def render_svg_pixmap(svg_path: Path, size: int = 200) -> QPixmap:
    renderer = QSvgRenderer(str(svg_path))
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(0xFFFFFFFF)
    if renderer.isValid():
        painter = QPainter(img)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        renderer.render(painter)
        painter.end()
    return QPixmap.fromImage(img)


def _fmt_timestamp(iso_str: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_str)
        return dt.strftime("%d/%m/%Y • %H:%M")
    except ValueError:
        return iso_str[:16]


class ArtworkPreviewDialog(QDialog):
    delete_requested = Signal(int)

    def __init__(
        self, item: Dict[str, Any], parent: Optional[QWidget] = None
    ) -> None:
        super().__init__(parent)
        self._item = item
        self._art_id = int(item["id"])
        self._svg_path = Path(item["file_path"])
        self.setWindowTitle(f"Karya Yumina Shina — {item['title']}")
        self.setModal(True)
        self.setStyleSheet("background: #121522; color: #eef2ff;")
        self.setMinimumWidth(520)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(20, 20, 20, 18)
        lay.setSpacing(12)

        title = QLabel(str(item["title"]))
        title.setWordWrap(True)
        title.setStyleSheet(
            "color: #f6f8ff; font-size: 15px; font-weight: 700;"
        )
        lay.addWidget(title)

        mood_lbl = MOOD_BADGES.get(
            str(item.get("mood", "playful")), "🌸 Ceria Polos"
        )
        meta = QLabel(
            f"Suasana saat menggambar: {mood_lbl}   •   "
            f"{_fmt_timestamp(str(item.get('created_at', '')))}"
        )
        meta.setStyleSheet("color: #9ba5c9; font-size: 12px;")
        lay.addWidget(meta)

        canvas_wrap = QFrame()
        canvas_wrap.setStyleSheet(
            "QFrame {"
            " background: #191d2e;"
            " border: 1px solid #28304d;"
            " border-radius: 14px;"
            "}"
        )
        c_lay = QVBoxLayout(canvas_wrap)
        c_lay.setContentsMargins(14, 14, 14, 14)
        c_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        img_lbl = QLabel()
        img_lbl.setPixmap(render_svg_pixmap(self._svg_path, 440))
        img_lbl.setFixedSize(448, 448)
        img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_lbl.setStyleSheet(
            "background: #ffffff; border-radius: 10px; padding: 4px;"
        )
        c_lay.addWidget(img_lbl)
        lay.addWidget(canvas_wrap)

        actions = QHBoxLayout()
        btn_export = QPushButton("Simpan SVG ke Folder...")
        btn_export.setStyleSheet(
            "QPushButton {"
            " background: #1f2640; color: #d5defa;"
            " border: 1px solid #303a5e; border-radius: 9px;"
            " padding: 7px 14px; font-size: 12.5px;"
            "}"
            "QPushButton:hover { background: #293254; }"
        )
        btn_export.clicked.connect(self._on_export)
        actions.addWidget(btn_export)

        btn_del = QPushButton("Hapus dari Koleksi")
        btn_del.setStyleSheet(
            "QPushButton {"
            " background: #331c2a; color: #ff9ebb;"
            " border: 1px solid #592a43; border-radius: 9px;"
            " padding: 7px 14px; font-size: 12.5px;"
            "}"
            "QPushButton:hover { background: #472439; }"
        )
        btn_del.clicked.connect(self._on_delete)
        actions.addWidget(btn_del)

        actions.addStretch(1)

        btn_close = QPushButton("Tutup")
        btn_close.setStyleSheet(
            "QPushButton {"
            " background: #ff6b9d; color: #ffffff;"
            " border: none; border-radius: 9px;"
            " padding: 7px 18px; font-size: 12.5px; font-weight: 600;"
            "}"
            "QPushButton:hover { background: #ff82ad; }"
        )
        btn_close.clicked.connect(self.accept)
        actions.addWidget(btn_close)
        lay.addLayout(actions)

    def _on_export(self) -> None:
        if not self._svg_path.exists():
            return
        dest, _ = QFileDialog.getSaveFileName(
            self,
            "Simpan Karya SVG Yumina Shina",
            self._svg_path.name,
            "SVG Vector (*.svg)",
        )
        if dest:
            shutil.copy2(self._svg_path, dest)

    def _on_delete(self) -> None:
        ans = QMessageBox.question(
            self,
            "Hapus Karya",
            "Yakin mau menghapus gambar ini dari koleksi karya Yumina Shina?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.delete_requested.emit(self._art_id)
            self.accept()


class GalleryView(QScrollArea):
    delete_artwork_requested = Signal(int)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self._items_by_id: Dict[int, Dict[str, Any]] = {}
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet(
            "QScrollArea { background: #0f111a; border: none; }"
        )

        self._host = QWidget()
        self._host.setStyleSheet("background: #0f111a;")
        self._root = QVBoxLayout(self._host)
        self._root.setContentsMargins(20, 18, 20, 20)
        self._root.setSpacing(14)

        hdr = QLabel(
            "Semua gambar buatan Yumina Shina tersimpan rapi di sini. "
            "Klik kartu untuk melihat ukuran penuh."
        )
        hdr.setWordWrap(True)
        hdr.setStyleSheet("color: #8f98b8; font-size: 12.5px;")
        self._root.addWidget(hdr)

        self._grid_wrap = QWidget()
        self._grid_wrap.setStyleSheet("background: transparent;")
        self._grid = QGridLayout(self._grid_wrap)
        self._grid.setContentsMargins(0, 4, 0, 0)
        self._grid.setHorizontalSpacing(16)
        self._grid.setVerticalSpacing(16)
        self._root.addWidget(self._grid_wrap)
        self._root.addStretch(1)

        self.setWidget(self._host)

    def set_artworks(self, items: List[Dict[str, Any]]) -> None:
        self._items_by_id = {int(x["id"]): x for x in items}
        while self._grid.count():
            child = self._grid.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        if not items:
            empty = QFrame()
            empty.setStyleSheet(
                "QFrame {"
                " background: #161a29;"
                " border: 1px dashed #2a3250;"
                " border-radius: 14px;"
                "}"
            )
            elay = QVBoxLayout(empty)
            elay.setContentsMargins(24, 36, 24, 36)
            lbl = QLabel(
                "🎨 Wadah karya masih kosong.\n"
                "Coba ajak Yumina Shina menggambar sesuatu saat mood-nya lagi ceria!"
            )
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(
                "color: #8b95b5; font-size: 13px; border: none;"
            )
            elay.addWidget(lbl)
            self._grid.addWidget(empty, 0, 0, 1, 2)
            return

        cols = 2
        for idx, item in enumerate(items):
            card = self._build_card(item)
            self._grid.addWidget(card, idx // cols, idx % cols)

    def _build_card(self, item: Dict[str, Any]) -> QFrame:
        art_id = int(item["id"])
        svg_path = Path(item["file_path"])
        mood_txt = MOOD_BADGES.get(
            str(item.get("mood", "playful")), "🌸 Ceria Polos"
        )

        card = QFrame()
        card.setStyleSheet(
            "QFrame {"
            " background: #171b2b;"
            " border: 1px solid #262d47;"
            " border-radius: 14px;"
            "}"
            "QFrame:hover { border: 1px solid #ff7597; }"
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(12, 12, 12, 12)
        lay.setSpacing(8)

        thumb = QLabel()
        thumb.setPixmap(render_svg_pixmap(svg_path, 200))
        thumb.setFixedSize(208, 208)
        thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        thumb.setStyleSheet(
            "background: #ffffff; border-radius: 10px;"
            " padding: 4px; border: none;"
        )
        lay.addWidget(thumb, 0, Qt.AlignmentFlag.AlignHCenter)

        title = QLabel(str(item["title"]))
        title.setWordWrap(True)
        title.setStyleSheet(
            "color: #eef2ff; font-size: 13px; font-weight: 600;"
            " border: none; background: none;"
        )
        lay.addWidget(title)

        sub = QLabel(
            f"{mood_txt}  •  {_fmt_timestamp(str(item.get('created_at', '')))}"
        )
        sub.setStyleSheet(
            "color: #8c96b8; font-size: 11px;"
            " border: none; background: none;"
        )
        lay.addWidget(sub)

        btn = QPushButton("Lihat Karya")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setStyleSheet(
            "QPushButton {"
            " background: #222842; color: #ff9ebb;"
            " border: 1px solid #323b5e; border-radius: 8px;"
            " padding: 6px 10px; font-size: 12px; font-weight: 600;"
            "}"
            "QPushButton:hover { background: #2c3457; color: #ffc2d4; }"
        )
        btn.clicked.connect(lambda _c=False, aid=art_id: self.open_preview(aid))
        lay.addWidget(btn)
        return card

    def open_preview(self, artwork_id: int) -> None:
        item = self._items_by_id.get(int(artwork_id))
        if not item:
            return
        dlg = ArtworkPreviewDialog(item, self.window())
        dlg.delete_requested.connect(self.delete_artwork_requested.emit)
        dlg.exec()
