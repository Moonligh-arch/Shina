import math
import random
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor, QFont, QLinearGradient, QPainter,
    QPainterPath, QPen, QPolygonF, QRadialGradient,
)
from PySide6.QtWidgets import QWidget

AURA = {
    "playful": "#ff5d9e",
    "warm": "#ff8fab",
    "chill": "#b88cff",
    "flustered": "#ff4d88",
    "obsessed": "#d91e6b",
    "sad": "#6d8bfa",
    "pouty": "#ff9666",
    "annoyed": "#ef476f",
    "jealous": "#ff3b6b",
    "angry": "#e6194b",
    "sleepy": "#8e82fe",
}


class AvatarCanvas(QWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setMinimumWidth(300)
        self._mood = "playful"
        self._badge = "🌸 Ceria Polos"
        self._clock = ""
        self._talking = False
        self._asleep = False
        self._phase = 0.4
        self._talk_p = 0.0
        self._blink = 0
        self._next_blink = 32
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(100)

    def set_status(
        self, mood: str, badge: str, clock: str, asleep: bool = False
    ) -> None:
        self._mood = mood if mood in AURA else "playful"
        self._badge = badge
        self._clock = clock
        self._asleep = bool(asleep)
        self.update()

    def set_talking(self, _active: bool) -> None:
        return

    def showEvent(self, ev) -> None:
        if not self._timer.isActive():
            self._timer.start(42 if self._talking else 100)
        super().showEvent(ev)

    def hideEvent(self, ev) -> None:
        self._timer.stop()
        super().hideEvent(ev)

    def _tick(self) -> None:
        win = self.window()
        if win and win.isMinimized():
            return
        if self._asleep:
            self._phase += 0.05
            self._blink = 0
            self.update()
            return
        if self._talking:
            self._phase += 0.09
            self._talk_p += 0.62
        else:
            self._phase += 0.12
        if self._blink > 0:
            self._blink -= 1
        else:
            self._next_blink -= 1
            if self._next_blink <= 0:
                self._blink = 2 if not self._talking else 3
                self._next_blink = (
                    random.randint(44, 76)
                    if self._mood == "obsessed"
                    else random.randint(25, 54)
                )
        self.update()

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = float(self.width()), float(self.height())

        bg = QLinearGradient(0, 0, 0, h)
        bg.setColorAt(0.0, QColor("#1c1629"))
        bg.setColorAt(1.0, QColor("#0f111a"))
        p.fillRect(QRectF(0, 0, w, h), bg)

        ac = QColor(AURA.get(self._mood, "#ff5d9e"))
        bob_amp = 1.4 if self._mood == "sad" else 2.6
        bob = math.sin(self._phase) * bob_amp
        if self._talking:
            bob -= abs(math.sin(self._talk_p)) * 3.4
        sway = math.sin(self._phase - 0.7) * (
            1.8 if self._mood == "sad" else 3.0
        )

        cx = w * 0.5
        cy = (h - 108) * 0.49 + 12 + bob

        glow = QRadialGradient(QPointF(cx, cy - 6), 162)
        c0 = QColor(ac)
        c0.setAlpha(
            104 if self._mood in {"flustered", "angry", "obsessed"}
            else (85 if self._talking else 54)
        )
        c1 = QColor(ac)
        c1.setAlpha(0)
        glow.setColorAt(0.0, c0)
        glow.setColorAt(1.0, c1)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy - 6), 162, 162)

        p.save()
        p.translate(cx, cy)
        p.scale(1.16, 1.16)

        line = QPen(QColor("#13101a"), 2.3)
        line.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        line.setCapStyle(Qt.PenCapStyle.RoundCap)

        self._draw_wings(p, sway, line)
        self._draw_back_hair_and_tails(p, sway, line)
        self._draw_body(p, line)
        self._draw_head_and_ears(p, line)
        self._draw_eyes(p)
        self._draw_mouth(p)
        self._draw_front_hair_and_horns(p, sway, line)
        self._draw_brows_and_fx(p, ac)
        p.restore()

        self._draw_caption(p, w, h, ac)
        p.end()

    def _draw_wings(
        self, p: QPainter, sway: float, line: QPen
    ) -> None:
        flap = sway * 1.4
        for s in (-1, 1):
            wx, wy = s * 42, 52.0
            wing = QPainterPath()
            wing.moveTo(wx, wy)
            wing.quadTo(
                wx + s * 44, wy - 36 + flap,
                wx + s * 88, wy - 16 + flap,
            )
            wing.quadTo(
                wx + s * 68, wy - 1 + flap,
                wx + s * 74, wy + 17 + flap,
            )
            wing.quadTo(
                wx + s * 48, wy + 7 + flap,
                wx + s * 42, wy + 24 + flap,
            )
            wing.quadTo(wx + s * 22, wy + 12, wx, wy + 15)
            wing.closeSubpath()
            p.setPen(line)
            p.setBrush(QColor("#63243b"))
            p.drawPath(wing)

            p.setPen(QPen(QColor("#361321"), 1.8))
            p.drawLine(
                QPointF(wx + s * 6, wy - 1),
                QPointF(wx + s * 48, wy + 10 + flap),
            )

    def _draw_back_hair_and_tails(
        self, p: QPainter, sway: float, line: QPen
    ) -> None:
        p.setPen(QPen(QColor("#4c3e5e"), 3.2))
        p.setBrush(QColor("#252230"))
        p.drawEllipse(QPointF(0, -8), 64, 64)
        p.setPen(line)
        p.drawEllipse(QPointF(0, -8), 64, 64)

        for s in (-1, 1):
            tx, ty = s * 54.0, -30.0
            dx = sway * 0.8
            tail = QPainterPath()
            tail.moveTo(tx, ty)
            tail.cubicTo(
                tx + s * 18, ty + 8,
                tx + s * 14 + dx, ty + 72,
                tx + s * 38 + dx, ty + 106,
            )
            tail.lineTo(tx + s * 34 + dx, ty + 124)
            tail.quadTo(
                tx + s * 20 + dx, ty + 118,
                tx + s * 10 + dx, ty + 124,
            )
            tail.cubicTo(
                tx + s * 8 + dx, ty + 78,
                tx + s * 8, ty + 26,
                tx - s * 3, ty + 10,
            )
            tail.closeSubpath()
            p.setPen(line)
            p.setBrush(QColor("#272433"))
            p.drawPath(tail)

            hi = QPainterPath()
            hi.moveTo(tx + s * 9, ty + 16)
            hi.quadTo(
                tx + s * 14 + dx * 0.6, ty + 68,
                tx + s * 24 + dx, ty + 114,
            )
            p.setPen(QPen(QColor("#f3bad0"), 1.8))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(hi)

    def _draw_body(self, p: QPainter, line: QPen) -> None:
        skin = QColor("#fdf3ee")
        sh = QPainterPath()
        sh.moveTo(-60, 118)
        sh.quadTo(-56, 64, -18, 60)
        sh.lineTo(18, 60)
        sh.quadTo(56, 64, 60, 118)
        sh.closeSubpath()
        p.setPen(line)
        p.setBrush(skin)
        p.drawPath(sh)

        p.drawRoundedRect(QRectF(-12, 39, 24, 26), 8, 8)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(215, 182, 185, 115))
        p.drawEllipse(QPointF(0, 48), 12, 5.5)

        p.setPen(line)
        p.setBrush(QColor("#231d29"))
        p.drawRoundedRect(QRectF(-13, 55, 26, 5.5), 2, 2)

        sheer = QPainterPath()
        sheer.moveTo(-36, 118)
        sheer.quadTo(-32, 70, -14, 61)
        sheer.lineTo(14, 61)
        sheer.quadTo(32, 70, 36, 118)
        sheer.closeSubpath()
        p.setBrush(QColor("#7b6773"))
        p.drawPath(sheer)

        bod = QPainterPath()
        bod.moveTo(-36, 118)
        bod.lineTo(-32, 90)
        bod.quadTo(-15, 78, 0, 94)
        bod.quadTo(15, 78, 32, 90)
        bod.lineTo(36, 118)
        bod.closeSubpath()
        p.setBrush(QColor("#261f2a"))
        p.drawPath(bod)

        for s in (-1, 1):
            sl = QPainterPath()
            sl.moveTo(s * 34, 90)
            sl.quadTo(s * 49, 82, s * 60, 90)
            sl.lineTo(s * 64, 118)
            sl.lineTo(s * 34, 118)
            sl.closeSubpath()
            p.setBrush(QColor("#6e5b67"))
            p.drawPath(sl)

    def _draw_head_and_ears(
        self, p: QPainter, line: QPen
    ) -> None:
        skin = QColor("#fdf3ee")
        p.setPen(line)
        p.setBrush(skin)

        for s in (-1, 1):
            ear = QPainterPath()
            ear.moveTo(s * 46, 4)
            ear.quadTo(s * 66, 1, s * 74, 11)
            ear.quadTo(s * 62, 21, s * 44, 19)
            ear.closeSubpath()
            p.drawPath(ear)
            p.setPen(QPen(QColor("#dba5a8"), 1.4))
            p.drawLine(
                QPointF(s * 50, 11), QPointF(s * 63, 11)
            )
            p.setPen(line)

        face = QPainterPath()
        face.moveTo(-50, -12)
        face.cubicTo(-52, 23, -32, 43, 0, 50)
        face.cubicTo(32, 43, 52, 23, 50, -12)
        face.cubicTo(48, -50, -48, -50, -50, -12)
        face.closeSubpath()
        p.setBrush(skin)
        p.drawPath(face)

        if self._mood in {"angry", "jealous", "obsessed"}:
            shd_c = (
                QColor(68, 14, 42, 72)
                if self._mood == "obsessed"
                else QColor(32, 12, 30, 98)
            )
            shd_end = QColor(shd_c.red(), shd_c.green(), shd_c.blue(), 0)
            shd = QLinearGradient(0, -32, 0, 6)
            shd.setColorAt(0.0, shd_c)
            shd.setColorAt(1.0, shd_end)
            p.save()
            p.setClipPath(face)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(shd)
            p.drawRect(QRectF(-54, -36, 108, 44))
            p.restore()

        if self._mood == "flustered":
            bl = QColor("#ff6b98")
            bl.setAlpha(182)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bl)
            p.drawEllipse(QPointF(-28, 20), 15.5, 7.2)
            p.drawEllipse(QPointF(28, 20), 15.5, 7.2)
            mid = QColor("#ff85ab")
            mid.setAlpha(95)
            p.setBrush(mid)
            p.drawEllipse(QPointF(0, 19.5), 14.0, 3.6)

            slash_pen = QPen(QColor(225, 48, 108, 175), 1.5)
            slash_pen.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(slash_pen)
            for cx_b in (-29.0, 27.0):
                for k in (-4.5, 0.0, 4.5):
                    p.drawLine(
                        QPointF(cx_b + k - 1.5, 22.5),
                        QPointF(cx_b + k + 1.8, 17.5),
                    )
        else:
            hot = {"warm", "pouty", "playful", "jealous", "angry", "obsessed"}
            ba = (
                42 if self._mood == "sad"
                else (
                    162 if self._mood == "obsessed"
                    else (
                        148 if self._mood in {"jealous", "angry"}
                        else (110 if self._mood in hot else 65)
                    )
                )
            )
            bl = QColor("#ff8da8")
            bl.setAlpha(ba)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(bl)
            p.drawEllipse(QPointF(-29, 20), 12.5, 6.0)
            p.drawEllipse(QPointF(29, 20), 12.5, 6.0)

        p.setPen(QPen(QColor("#bfa3a5"), 1.5))
        p.drawLine(QPointF(-0.4, 17), QPointF(0.4, 19.2))

    def _draw_eyes(self, p: QPainter) -> None:
        ey = 8.0
        ink = QColor("#18131f")
        lash_pen = QPen(ink, 3.0)
        lash_pen.setCapStyle(Qt.PenCapStyle.RoundCap)

        for s in (-1, 1):
            ex = s * 24.0
            wink = (
                self._mood == "playful"
                and s == 1
                and not self._talking
            )
            closed = self._asleep or self._blink > 0 or wink

            if closed:
                p.setPen(lash_pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                arc = QPainterPath()
                if not self._asleep and (
                    wink or self._mood in {"warm", "playful", "flustered"}
                ):
                    arc.moveTo(ex - 12, ey + 3)
                    arc.quadTo(ex, ey - 7, ex + 12, ey + 2)
                else:
                    arc.moveTo(ex - 11, ey + 2)
                    arc.quadTo(ex, ey + 6, ex + 11, ey + 2)
                p.drawPath(arc)
                if not self._asleep:
                    p.drawLine(
                        QPointF(ex + s * 10, ey + 1),
                        QPointF(ex + s * 15, ey - 3),
                    )
                continue

            if self._mood == "warm":
                p.setPen(lash_pen)
                p.setBrush(Qt.BrushStyle.NoBrush)
                arc = QPainterPath()
                arc.moveTo(ex - 12, ey + 4)
                arc.quadTo(ex, ey - 8, ex + 12, ey + 4)
                p.drawPath(arc)
                continue

            lid_drop = 0.0
            if self._mood == "sleepy":
                lid_drop = 5.2
            elif self._mood == "angry":
                lid_drop = 3.4
            elif self._mood in {"chill", "annoyed", "pouty", "jealous"}:
                lid_drop = 2.4
            elif self._mood == "sad":
                lid_drop = 2.0
            elif self._mood == "flustered":
                lid_drop = 1.2
            elif self._mood == "obsessed":
                lid_drop = 1.8

            eye_clip = QPainterPath()
            eye_clip.moveTo(ex - 12.5, ey + 1 + lid_drop * 0.4)
            eye_clip.quadTo(
                ex,
                ey - 10.5 + lid_drop,
                ex + 12.5,
                ey + 1 + lid_drop * 0.4,
            )
            eye_clip.quadTo(
                ex, ey + 11, ex - 12.5, ey + 1 + lid_drop * 0.4
            )
            eye_clip.closeSubpath()

            p.save()
            p.setClipPath(eye_clip)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffffff"))
            p.drawRect(QRectF(ex - 14, ey - 13, 28, 26))

            ig = QLinearGradient(ex, ey - 8, ex, ey + 9)
            ig.setColorAt(0.0, QColor("#781b47"))
            ig.setColorAt(0.55, QColor("#df3b7c"))
            ig.setColorAt(1.0, QColor("#ff82b8"))
            p.setBrush(ig)
            gx = (
                ex + 2.4 if self._mood == "flustered"
                else ex - s * 1
            )
            gy = ey + (2.0 if self._mood == "sad" else 1.0)
            p.drawEllipse(QPointF(gx, gy), 8.4, 9.2)

            p.setBrush(QColor("#2b0a1d"))
            if self._mood in {"angry", "jealous"}:
                pw, ph = 1.4, 3.6
            elif self._mood == "obsessed":
                pw, ph = 2.6, 5.4
            else:
                pw, ph = 2.0, 4.8
            p.drawEllipse(QPointF(gx, gy), pw, ph)

            if self._mood in {"angry", "jealous"}:
                glint = QColor(255, 215, 230, 125)
                p.setBrush(glint)
                p.drawEllipse(QPointF(gx + 3.0, gy + 3.2), 1.1, 1.1)
            elif self._mood == "obsessed":
                p.setBrush(QColor("#ffb3d1"))
                p.drawEllipse(QPointF(gx - 2.4, gy - 3.4), 2.1, 1.9)
                p.drawEllipse(QPointF(gx + 2.8, gy + 2.6), 1.7, 1.7)
            else:
                p.setBrush(QColor("#ffffff"))
                p.drawEllipse(QPointF(gx - 2.8, gy - 3.8), 2.6, 2.2)
                p.drawEllipse(QPointF(gx + 3.2, gy + 2.8), 1.4, 1.4)
            if self._mood == "flustered":
                p.drawEllipse(QPointF(gx + 2.6, gy - 3.2), 1.2, 1.2)
            elif self._mood == "sad":
                tear = QColor("#8fe3ff")
                tear.setAlpha(205)
                p.setBrush(tear)
                p.drawEllipse(
                    QPointF(ex + s * 7.2, ey + 7.4), 3.2, 2.2
                )
                p.setBrush(QColor("#ffffff"))
                p.drawEllipse(
                    QPointF(ex + s * 6.8, ey + 6.8), 1.1, 0.9
                )
            p.restore()

            p.setPen(lash_pen)
            p.setBrush(Qt.BrushStyle.NoBrush)
            ul = QPainterPath()
            ul.moveTo(ex - s * 11.5, ey + 2 + lid_drop * 0.3)
            ul.quadTo(
                ex,
                ey - 10.5 + lid_drop,
                ex + s * 12.5,
                ey + 1 + lid_drop * 0.3,
            )
            p.drawPath(ul)
            p.drawLine(
                QPointF(ex + s * 11.5, ey + lid_drop * 0.3),
                QPointF(ex + s * 16, ey - 3.8 + lid_drop * 0.3),
            )

    def _draw_mouth(self, p: QPainter) -> None:
        my = 32.0
        ink = QPen(QColor("#261924"), 2.0)
        ink.setCapStyle(Qt.PenCapStyle.RoundCap)

        if self._asleep:
            p.setPen(ink)
            p.setBrush(QColor("#e88298"))
            p.drawEllipse(QPointF(0, my + 1), 2.8, 3.2)
            return

        if self._talking:
            oh = 3.2 + abs(math.sin(self._talk_p)) * 6.0
            p.setPen(ink)
            p.setBrush(QColor("#f07894"))
            m = QPainterPath()
            m.moveTo(-8.5, my - 2)
            m.quadTo(0, my - 3.8, 8.5, my - 2)
            m.quadTo(7.5, my + oh, 0, my + oh + 1)
            m.quadTo(-7.5, my + oh, -8.5, my - 2)
            p.drawPath(m)
            self._draw_fang(p, 4.6, my - 2.1)
            return

        if self._mood == "playful":
            p.setPen(ink)
            p.setBrush(QColor("#f58aa4"))
            m = QPainterPath()
            m.moveTo(-9.5, my - 2)
            m.quadTo(0, my - 3.8, 9.5, my - 2.8)
            m.quadTo(8.5, my + 7.5, 0, my + 8.5)
            m.quadTo(-8.5, my + 7.5, -9.5, my - 2)
            p.drawPath(m)
            self._draw_fang(p, 5.0, my - 2.5)
        elif self._mood == "flustered":
            p.setPen(ink)
            p.setBrush(Qt.BrushStyle.NoBrush)
            m = QPainterPath()
            m.moveTo(-7.5, my + 1.2)
            m.quadTo(-3.8, my + 4.8, 0.0, my + 1.0)
            m.quadTo(3.8, my + 4.8, 7.5, my + 1.2)
            p.drawPath(m)
        elif self._mood == "obsessed":
            p.setPen(ink)
            p.setBrush(Qt.BrushStyle.NoBrush)
            m = QPainterPath()
            m.moveTo(-7.8, my - 0.2)
            m.quadTo(0, my + 6.2, 7.8, my - 0.4)
            p.drawPath(m)
            self._draw_fang(p, 4.5, my + 0.5)
        elif self._mood in {"warm", "chill"}:
            p.setPen(ink)
            p.setBrush(Qt.BrushStyle.NoBrush)
            m = QPainterPath()
            m.moveTo(-7.5, my)
            m.quadTo(0, my + 5.5, 7.5, my - 0.8)
            p.drawPath(m)
            if self._mood == "warm":
                self._draw_fang(p, 4.4, my + 0.4)
        elif self._mood == "sad":
            p.setPen(ink)
            p.setBrush(Qt.BrushStyle.NoBrush)
            m = QPainterPath()
            m.moveTo(-5.8, my + 3.6)
            m.quadTo(0, my + 0.2, 5.8, my + 3.6)
            p.drawPath(m)
        elif self._mood == "angry":
            p.setPen(ink)
            p.setBrush(QColor("#d94f70"))
            m = QPainterPath()
            m.moveTo(-8.0, my + 3.8)
            m.quadTo(0, my - 2.5, 8.0, my + 3.8)
            m.quadTo(0, my + 2.2, -8.0, my + 3.8)
            p.drawPath(m)
            self._draw_fang(p, 4.2, my + 0.6)
        elif self._mood in {"pouty", "jealous"}:
            p.setPen(ink)
            p.setBrush(Qt.BrushStyle.NoBrush)
            m = QPainterPath()
            m.moveTo(-6.5, my + 3)
            m.quadTo(0, my - 2, 6.5, my + 3)
            p.drawPath(m)
            if self._mood == "jealous":
                self._draw_fang(p, 4.2, my + 0.5)
        elif self._mood == "annoyed":
            p.setPen(ink)
            p.drawLine(QPointF(-6.5, my + 2), QPointF(6.5, my))
        else:
            p.setPen(ink)
            p.setBrush(QColor("#e88298"))
            p.drawEllipse(QPointF(0, my + 1), 3.0, 4.0)

    def _draw_fang(
        self, p: QPainter, fx: float, fy: float
    ) -> None:
        fang = QPolygonF([
            QPointF(fx - 2.2, fy),
            QPointF(fx + 2.0, fy),
            QPointF(fx + 0.2, fy + 4.0),
        ])
        p.setPen(QPen(QColor("#261924"), 1.1))
        p.setBrush(QColor("#ffffff"))
        p.drawPolygon(fang)

    def _draw_front_hair_and_horns(
        self, p: QPainter, sway: float, line: QPen
    ) -> None:
        hair = QColor("#272433")

        for s, tilt in ((-1, -7), (1, 11)):
            hx, hy = s * 39.0, -46.0
            horn = QPainterPath()
            horn.moveTo(hx - 6, hy + 4)
            horn.quadTo(
                hx + tilt * 0.5,
                hy - 30,
                hx + tilt + sway * 0.4,
                hy - 52,
            )
            horn.quadTo(
                hx + 11 + tilt * 0.4, hy - 20, hx + 8, hy + 6
            )
            horn.closeSubpath()
            p.setPen(QPen(QColor("#524366"), 2.8))
            p.setBrush(QColor("#1d1a26"))
            p.drawPath(horn)
            p.setPen(line)
            p.drawPath(horn)

        for s in (-1, 1):
            sl = QPainterPath()
            sl.moveTo(s * 46, -24)
            sl.quadTo(s * 59, 6, s * 44, 39)
            sl.quadTo(s * 34, 34, s * 39, 15)
            sl.quadTo(s * 44, -4, s * 36, -22)
            sl.closeSubpath()
            p.setBrush(hair)
            p.drawPath(sl)

        bangs = QPainterPath()
        bangs.moveTo(-54, -12)
        bangs.cubicTo(-58, -64, 58, -64, 54, -12)
        bangs.quadTo(44, -4, 38, 3)
        bangs.quadTo(30, -20, 14, -16)
        bangs.quadTo(10, 4, 1, 12)
        bangs.quadTo(-9, 3, -12, -17)
        bangs.quadTo(-26, -19, -36, 3)
        bangs.quadTo(-44, -4, -54, -12)
        bangs.closeSubpath()
        p.setBrush(hair)
        p.drawPath(bangs)

        streak = QPainterPath()
        streak.moveTo(6, -45)
        streak.quadTo(30, -32, 45, 5)
        streak.quadTo(38, 6, 34, -2)
        streak.quadTo(22, -24, 2, -41)
        streak.closeSubpath()
        p.setPen(QPen(QColor("#1b1824"), 1.6))
        p.setBrush(QColor("#f4bcd2"))
        p.drawPath(streak)

        hi = QPainterPath()
        hi.moveTo(-5, -39)
        hi.quadTo(-9, -12, -1, 7)
        p.setPen(QPen(QColor("#f4bcd2"), 1.6))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(hi)

    def _draw_brows_and_fx(
        self, p: QPainter, ac: QColor
    ) -> None:
        bw = 2.4 if self._mood == "angry" else 1.9
        bpen = QPen(QColor("#14111b"), bw)
        bpen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(bpen)
        by = -10.5
        for s in (-1, 1):
            bx = s * 23.0
            if self._mood == "angry":
                p.drawLine(
                    QPointF(bx - s * 8.0, by + 4.4),
                    QPointF(bx + s * 8.0, by - 3.6),
                )
            elif self._mood in {"pouty", "annoyed", "jealous"}:
                p.drawLine(
                    QPointF(bx - s * 7.5, by + 2.8),
                    QPointF(bx + s * 7.5, by - 2.8),
                )
            elif self._mood == "sad":
                p.drawLine(
                    QPointF(bx - s * 7.5, by - 3.2),
                    QPointF(bx + s * 7.5, by + 2.6),
                )
            elif self._mood in {"sleepy", "flustered"}:
                p.drawLine(
                    QPointF(bx - s * 7.5, by - 2.2),
                    QPointF(bx + s * 7.5, by + 2.0),
                )
            else:
                p.drawLine(
                    QPointF(bx - 7.5, by + 0.8),
                    QPointF(bx + 7.5, by - 0.8),
                )

        if self._mood == "flustered":
            hy = -20 + math.sin(self._phase * 1.6) * 3.5
            p.setPen(QColor("#ff5c8a"))
            p.setFont(QFont("Sans Serif", 13, QFont.Weight.Bold))
            p.drawText(QPointF(-86, hy), "💓")
            p.setFont(QFont("Sans Serif", 10, QFont.Weight.Bold))
            p.drawText(QPointF(58, -28), "⁄⁄⁄")
        elif self._mood == "sad":
            hy = -16 + math.sin(self._phase * 0.9) * 2.5
            p.setPen(QColor("#8cb8ff"))
            p.setFont(QFont("Sans Serif", 12, QFont.Weight.Bold))
            p.drawText(QPointF(-84, hy), "💧")
        elif self._mood == "angry":
            hy = -24 + abs(math.sin(self._phase * 2.2)) * 2.5
            p.setPen(QColor("#ff2a55"))
            p.setFont(QFont("Sans Serif", 13, QFont.Weight.Bold))
            p.drawText(QPointF(54, -28), "💢")
            p.drawText(QPointF(-84, hy), "💢")
        elif self._mood in {"playful", "warm"}:
            hy = -18 + math.sin(self._phase) * 3.5
            p.setPen(ac)
            p.setFont(QFont("Sans Serif", 13, QFont.Weight.Bold))
            p.drawText(QPointF(-82, hy), "♥")
            p.setFont(QFont("Sans Serif", 9, QFont.Weight.Bold))
            p.drawText(QPointF(-91, hy + 17), "♥")
        elif self._mood == "obsessed":
            hy = -20 + math.sin(self._phase * 1.3) * 3.2
            p.setPen(QColor("#e82c74"))
            p.setFont(QFont("Sans Serif", 13, QFont.Weight.Bold))
            p.drawText(QPointF(-84, hy), "♥")
            p.drawText(QPointF(58, -30 - math.cos(self._phase) * 2.5), "♡")
            p.setFont(QFont("Sans Serif", 9, QFont.Weight.Bold))
            p.drawText(QPointF(-92, hy + 18), "♥")
        elif self._asleep:
            hy = -30 + math.sin(self._phase) * 2.5
            p.setPen(QColor("#d8cfff"))
            p.setFont(QFont("Sans Serif", 11, QFont.Weight.Bold))
            p.drawText(QPointF(58, hy), "Zzz")
            p.setFont(QFont("Sans Serif", 8.5, QFont.Weight.Bold))
            p.drawText(QPointF(-86, -18 - math.cos(self._phase) * 2.0), "zZz")
        elif self._mood == "sleepy":
            p.setPen(QColor("#d8cfff"))
            p.setFont(QFont("Sans Serif", 10, QFont.Weight.Bold))
            p.drawText(QPointF(-86, -16), "Fuu~")
            p.drawText(QPointF(62, -34), "Zzz")
        elif self._mood == "jealous":
            hy = -20 + math.sin(self._phase * 1.4) * 2.5
            p.setPen(QColor("#ff4d79"))
            p.setFont(QFont("Sans Serif", 12, QFont.Weight.Bold))
            p.drawText(QPointF(56, -28), "💢")
            p.drawText(QPointF(-86, hy), "💔")
        elif self._mood in {"pouty", "annoyed"}:
            p.setPen(QColor("#ff8fa3"))
            p.setFont(QFont("Sans Serif", 12, QFont.Weight.Bold))
            p.drawText(QPointF(58, -28), "💢")

    def _draw_caption(
        self, p: QPainter, w: float, h: float, ac: QColor
    ) -> None:
        card = QRectF(14, h - 106, w - 28, 88)
        p.setPen(QPen(QColor("#2c253d"), 1.2))
        p.setBrush(QColor("#171422"))
        p.drawRoundedRect(card, 14, 14)

        f_name = QFont("Sans Serif")
        f_name.setPointSizeF(11.0)
        f_name.setBold(True)
        p.setPen(QColor("#f6f2fa"))
        p.setFont(f_name)
        p.drawText(
            QRectF(26, h - 96, w - 52, 22),
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
            "Yumina Shina",
        )

        f_badge = QFont("Sans Serif")
        f_badge.setPointSizeF(9.5)
        f_badge.setWeight(QFont.Weight.DemiBold)
        p.setPen(ac)
        p.setFont(f_badge)
        p.drawText(
            QRectF(26, h - 96, w - 52, 22),
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
            self._badge,
        )

        f_clk = QFont("Sans Serif")
        f_clk.setPointSizeF(9.0)
        p.setPen(QColor("#a39bb8"))
        p.setFont(f_clk)
        p.drawText(
            QRectF(26, h - 68, w - 52, 38),
            Qt.AlignmentFlag.AlignLeft | Qt.TextFlag.TextWordWrap,
            self._clock,
        )
