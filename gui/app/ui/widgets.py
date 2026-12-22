from __future__ import annotations

"""Кастомные виджеты — Deep UI, неоновый START, мягкий пульс."""

import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from PySide6.QtCore import (
    Qt, QPropertyAnimation, QEasingCurve, QRect, QRectF, QPoint, QPointF, QSize, Signal, QTimer,
    Property
)
from PySide6.QtGui import (
    QPainter, QColor, QPixmap, QIcon, QFont, QPen, QBrush, QPainterPath, QFontMetrics,
    QRadialGradient, QLinearGradient, QImage, QTextCursor, QTextCharFormat
)
from PySide6.QtWidgets import (
    QAbstractButton, QPushButton, QMenu, QFrame, QPlainTextEdit, QVBoxLayout,
    QWidget, QSizePolicy, QLabel, QGraphicsDropShadowEffect
)

from app.paths import app_root


# ═══════════════════════════════════════════════════════════════════════
# Глифы и щиты
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True, slots=True)
class _GlyphPath:
    path: QPainterPath
    bounding_rect: QRectF


_GLYPH_CACHE: dict[tuple[str, int], _GlyphPath] = {}


def _build_glyph_path(kind: str, size: int) -> _GlyphPath:
    path = QPainterPath()
    half = size / 2
    cx = half
    cy = half
    radius = size * 0.38

    if kind == "refresh":
        path.moveTo(cx + radius * 0.9, cy - radius * 0.3)
        path.arcTo(QRectF(cx - radius, cy - radius, radius * 2, radius * 2), -30, 270)
        path.moveTo(cx + radius, cy - radius * 0.8)
        path.lineTo(cx + radius * 1.3, cy - radius * 1.3)
        path.lineTo(cx + radius * 1.1, cy - radius * 0.5)
    elif kind == "chevron-down":
        w = size * 0.45
        h = size * 0.28
        path.moveTo(cx - w / 2, cy - h / 2)
        path.lineTo(cx, cy + h / 2)
        path.lineTo(cx + w / 2, cy - h / 2)
    elif kind == "chevron-up":
        w = size * 0.45
        h = size * 0.28
        path.moveTo(cx - w / 2, cy + h / 2)
        path.lineTo(cx, cy - h / 2)
        path.lineTo(cx + w / 2, cy + h / 2)
    elif kind == "sun":
        path.addEllipse(QRectF(cx - radius * 0.5, cy - radius * 0.5, radius, radius))
        for i in range(8):
            angle = i * 45 * 3.14159 / 180
            x1 = cx + radius * 0.6 * math.cos(angle)
            y1 = cy + radius * 0.6 * math.sin(angle)
            x2 = cx + radius * 1.1 * math.cos(angle)
            y2 = cy + radius * 1.1 * math.sin(angle)
            path.moveTo(x1, y1)
            path.lineTo(x2, y2)
    elif kind == "moon":
        path.addEllipse(QRectF(cx - radius * 0.55, cy - radius * 0.55, radius * 1.1, radius * 1.1))
        cutter = QPainterPath()
        cutter.addEllipse(QRectF(cx - radius * 0.3, cy - radius * 0.55, radius * 1.1, radius * 1.1))
        path = path.subtracted(cutter)
    elif kind == "shield":
        path.moveTo(cx, cy - radius)
        path.cubicTo(cx + radius * 0.9, cy - radius * 0.6, cx + radius, cy + radius * 0.3, cx, cy + radius)
        path.cubicTo(cx - radius, cy + radius * 0.3, cx - radius * 0.9, cy - radius * 0.6, cx, cy - radius)
    else:
        path.addEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))

    return _GlyphPath(path, path.boundingRect())


def _get_glyph_path(kind: str, size: int) -> _GlyphPath:
    key = (kind, size)
    if key not in _GLYPH_CACHE:
        _GLYPH_CACHE[key] = _build_glyph_path(kind, size)
    return _GLYPH_CACHE[key]


def glyph_pixmap(kind: str, color: str | QColor, size: int = 16) -> QPixmap:
    if isinstance(color, str):
        color = QColor(color)
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    if kind == "refresh":
        # Формат референса заказчика: залитый диск + две толстые дуговые
        # стрелки-выреза по кругу (верхняя и нижняя, наконечники на западной
        # и восточной сторонах). Стрелки вырезаются DestinationOut, поэтому
        # сквозь них виден фон кнопки — как белый рисунок на синем диске
        # исходной картинки, только цвета темы.
        cx = cy = size / 2
        disc_r = size * 0.47
        outer_r = size * 0.38
        inner_r = size * 0.24
        mid_r = (outer_r + inner_r) / 2

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        painter.drawEllipse(QPointF(cx, cy), disc_r, disc_r)

        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)

        def annular_sector(start_deg: float, end_deg: float) -> QPainterPath:
            path = QPainterPath()
            steps = 36
            for i in range(steps + 1):
                a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
                pt = QPointF(cx + outer_r * math.cos(a), cy + outer_r * math.sin(a))
                if i == 0:
                    path.moveTo(pt)
                else:
                    path.lineTo(pt)
            for i in range(steps, -1, -1):
                a = math.radians(start_deg + (end_deg - start_deg) * i / steps)
                path.lineTo(QPointF(cx + inner_r * math.cos(a), cy + inner_r * math.sin(a)))
            path.closeSubpath()
            return path

        def arrow_head(end_deg: float) -> QPainterPath:
            a = math.radians(end_deg)
            ca, sa = math.cos(a), math.sin(a)
            # направление движения против часовой (угол убывает): (sin, -cos)
            tx, ty = sa, -ca
            px = cx + mid_r * ca
            py = cy + mid_r * sa
            tip = QPointF(px + tx * size * 0.22 + ca * size * 0.04,
                          py + ty * size * 0.22 + sa * size * 0.04)
            base_cx = px - tx * size * 0.04
            base_cy = py - ty * size * 0.04
            c1 = QPointF(base_cx + ca * size * 0.09, base_cy + sa * size * 0.09)
            c2 = QPointF(base_cx - ca * size * 0.09, base_cy - sa * size * 0.09)
            path = QPainterPath()
            path.moveTo(tip)
            path.lineTo(c1)
            path.lineTo(c2)
            path.closeSubpath()
            return path

        # Верхняя стрелка: от востока-северо-востока против часовой через верх
        # к западу-северо-западу; нижняя — повёрнутая на 180°.
        for start_deg, end_deg in ((-25.0, -140.0), (155.0, 40.0)):
            painter.drawPath(annular_sector(start_deg, end_deg))
            painter.drawPath(arrow_head(end_deg))

        painter.end()
        return pm

    if kind == "gear":
        # Шестерёнка: 8 зубьев прямоугольниками + диск + прозрачное отверстие
        cx = cy = size / 2
        r = size * 0.36
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        tooth_w = size * 0.17
        for k in range(8):
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(k * 45)
            painter.drawRoundedRect(QRectF(-tooth_w / 2, -r, tooth_w, r * 0.62), tooth_w * 0.25, tooth_w * 0.25)
            painter.restore()
        painter.drawEllipse(QPointF(cx, cy), r * 0.78, r * 0.78)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        painter.drawEllipse(QPointF(cx, cy), r * 0.34, r * 0.34)
        painter.end()
        return pm

    if kind == "chip":
        # Микросхема: корпус-квадрат + пины по четырём сторонам + отверстие
        cx = cy = size / 2
        half = size * 0.26
        pin_len = size * 0.17
        pin_w = size * 0.07
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QBrush(color))
        for off in (-0.16, 0.0, 0.16):
            o = off * size
            # верх / низ
            painter.drawRect(QRectF(cx + o - pin_w / 2, cy - half - pin_len, pin_w, pin_len + size * 0.02))
            painter.drawRect(QRectF(cx + o - pin_w / 2, cy + half - size * 0.02, pin_w, pin_len + size * 0.02))
            # лево / право
            painter.drawRect(QRectF(cx - half - pin_len, cy + o - pin_w / 2, pin_len + size * 0.02, pin_w))
            painter.drawRect(QRectF(cx + half - size * 0.02, cy + o - pin_w / 2, pin_len + size * 0.02, pin_w))
        painter.drawRoundedRect(QRectF(cx - half, cy - half, half * 2, half * 2), size * 0.08, size * 0.08)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOut)
        hole = size * 0.24
        painter.drawRoundedRect(QRectF(cx - hole / 2, cy - hole / 2, hole, hole), size * 0.05, size * 0.05)
        painter.end()
        return pm

    if kind == "expand":
        # Четыре угловых скобки (развернуть на весь экран)
        cx = cy = size / 2
        inset = size * 0.16
        arm = size * 0.20
        painter.setPen(QPen(color, max(1.5, size * 0.11), Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for sx, sy in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            corner_x = cx + sx * (size / 2 - inset)
            corner_y = cy + sy * (size / 2 - inset)
            path = QPainterPath()
            path.moveTo(corner_x - sx * arm, corner_y)
            path.lineTo(corner_x, corner_y)
            path.lineTo(corner_x, corner_y - sy * arm)
            painter.drawPath(path)
        painter.end()
        return pm

    painter.setPen(QPen(color, max(1, size // 16), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)

    gp = _get_glyph_path(kind, size)
    painter.drawPath(gp.path)
    painter.end()
    return pm


def glyph_icon(kind: str, color: str | QColor, size: int = 16) -> QIcon:
    return QIcon(glyph_pixmap(kind, color, size))


_SHIELD_SRC: Optional[QPixmap] = None
_SHIELD_SRC_TRIED = False


def _crop_to_alpha(pm: QPixmap) -> QPixmap:
    """Обрезать прозрачные поля по непрозрачному силуэту."""
    img = pm.toImage().convertToFormat(QImage.Format.Format_RGBA8888)
    w, h = img.width(), img.height()
    if w == 0 or h == 0:
        return pm
    data = bytes(img.constBits())
    bpl = img.bytesPerLine()
    min_x, min_y, max_x, max_y = w, h, -1, -1
    for y in range(h):
        row = data[y * bpl + 3: y * bpl + w * 4: 4]  # альфа-байты строки
        if max(row, default=0) <= 10:
            continue
        for x, a in enumerate(row):
            if a > 10:
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                max_y = y
    if max_x < 0:
        return pm
    return pm.copy(min_x, min_y, max_x - min_x + 1, max_y - min_y + 1)


def _shield_source_pixmap() -> Optional[QPixmap]:
    """Исходный щит из gui/assets/shield.png (кэш, один раз).

    В исходниках файл лежит в gui/assets/, app_root() же указывает на
    корень проекта — поэтому прежний путь app_root()/assets/shield.png
    не существовал и всегда срабатывал векторный fallback.
    """
    global _SHIELD_SRC, _SHIELD_SRC_TRIED
    if _SHIELD_SRC_TRIED:
        return _SHIELD_SRC
    _SHIELD_SRC_TRIED = True

    gui_dir = Path(__file__).resolve().parents[2]  # gui/
    candidates = [
        gui_dir / "assets" / "shield.png",
        app_root() / "assets" / "shield.png",
        app_root() / "gui" / "assets" / "shield.png",
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.insert(0, Path(meipass) / "assets" / "shield.png")

    for path in candidates:
        if path.exists():
            pm = QPixmap(str(path))
            if not pm.isNull():
                _SHIELD_SRC = _crop_to_alpha(pm)
                return _SHIELD_SRC
    return None


def _with_opacity(pm: QPixmap, opacity: float = 0.5) -> QPixmap:
    """Пиксмап с заданной непрозрачностью (дизайн при этом не меняется)."""
    if pm.isNull():
        return pm
    out = QPixmap(pm.size())
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    painter.setOpacity(opacity)
    painter.drawPixmap(0, 0, pm)
    painter.end()
    return out


def shield_pixmap(color: str | QColor = "#000000", size: int = 26, emblem: str = "") -> QPixmap:
    """Щит — точь-в-точь иконка из gui/assets/shield.png.

    Без тонировки и без букв: параметры color/emblem сохранены только
    для совместимости вызовов и игнорируются. Непрозрачность — 50%.
    """
    src = _shield_source_pixmap()
    if src is not None and not src.isNull():
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pm)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        scaled = src.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        x = (size - scaled.width()) // 2
        y = (size - scaled.height()) // 2
        painter.drawPixmap(x, y, scaled)
        painter.end()

        return _with_opacity(pm, 0.5)

    # Фолбэк (файла нет): тот же чёрный силуэт, без букв
    pm = QPixmap(size, size)
    pm.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor("#000000"), max(1, size // 16)))
    painter.setBrush(QBrush(QColor("#000000")))

    gp = _get_glyph_path("shield", size)
    painter.drawPath(gp.path)

    painter.end()
    return _with_opacity(pm, 0.5)


def shield_icon(color: str | QColor, size: int = 26, emblem: str = "") -> QIcon:
    return QIcon(shield_pixmap(color, size, emblem))


# ═══════════════════════════════════════════════════════════════════════
# ThemeToggle — кнопка солнце/луна, РАБОЧАЯ
# ═══════════════════════════════════════════════════════════════════════

class ThemeToggle(QAbstractButton):
    """Кнопка солнце/луна.

    НЕ переопределяет mouseReleaseEvent: штатное поведение QAbstractButton
    само переключает checkable и эмитит toggled/clicked при отпускании мыши.
    Ручной setChecked + super().mouseReleaseEvent давали ДВОЙНОЙ toggle
    (туда-обратно), и тема никогда не менялась.
    """

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setObjectName("ThemeToggle")
        self.setFixedSize(48, 48)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._icon_opacity = 1.0

        self._opacity_anim = QPropertyAnimation(self, b"iconOpacity", self)
        self._opacity_anim.setDuration(200)
        self._opacity_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        # Страховка: чем бы ни кончилась анимация, иконка обязана стать видимой
        self._opacity_anim.finished.connect(lambda: self._set_icon_opacity(1.0))
        # При смене состояния новая иконка плавно проявляется (fade-in)
        self.toggled.connect(self._on_toggled_fade_in)

    def _on_toggled_fade_in(self, _checked: bool) -> None:
        self._opacity_anim.stop()
        self._set_icon_opacity(0.0)
        self._opacity_anim.setStartValue(0.0)
        self._opacity_anim.setEndValue(1.0)
        self._opacity_anim.start()

    def _get_icon_opacity(self) -> float:
        return self._icon_opacity

    def _set_icon_opacity(self, value: float) -> None:
        self._icon_opacity = value
        self.update()

    # ВАЖНО: Property (Qt), а не builtin property. Обычный Python property
    # метаобъект Qt не видит — QPropertyAnimation не вызывал сеттер,
    # иконка навсегда оставалась с opacity=0 после первого переключения.
    iconOpacity = Property(float, _get_icon_opacity, _set_icon_opacity)

    def sync_with_theme(self, is_dark: bool) -> None:
        self._opacity_anim.stop()
        self.blockSignals(True)
        self.setChecked(is_dark)
        self.blockSignals(False)
        self._set_icon_opacity(1.0)

    def paintEvent(self, event) -> None:
        from app.ui.theme import palette_for
        from app.settings import load

        settings = load()
        pal = palette_for(settings.theme)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        bg_rect = QRectF(0, 0, 48, 48)
        painter.setPen(QPen(QColor(pal.border), 1))
        painter.setBrush(QColor(pal.bg_card))
        painter.drawRoundedRect(bg_rect, 12, 12)

        is_dark = self.isChecked()
        # Луна — белая (на тёмной карточке), солнце — жёлтое (на светлой)
        icon_color = QColor("#ffffff") if is_dark else QColor("#ffb703")

        painter.setOpacity(self._icon_opacity)
        if is_dark:
            self._draw_moon(painter, icon_color)
        else:
            self._draw_sun(painter, icon_color)
        painter.setOpacity(1.0)

    @staticmethod
    def _draw_sun(painter: QPainter, color: QColor) -> None:
        """Залитое солнце: круг + толстые лучи. Видимо в обеих темах."""
        cx, cy = 24.0, 24.0
        # Лучи
        painter.setPen(QPen(color, 2.6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for i in range(8):
            a = math.radians(i * 45)
            x1 = cx + 7.5 * math.cos(a)
            y1 = cy + 7.5 * math.sin(a)
            x2 = cx + 11.5 * math.cos(a)
            y2 = cy + 11.5 * math.sin(a)
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        # Диск
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QPointF(cx, cy), 5.5, 5.5)

    @staticmethod
    def _draw_moon(painter: QPainter, color: QColor) -> None:
        """Залитый полумесяц: большой круг минус смещённый круг."""
        cx, cy, r = 24.0, 24.0, 10.5
        moon = QPainterPath()
        moon.addEllipse(QRectF(cx - r, cy - r, r * 2, r * 2))
        cutter = QPainterPath()
        cutter.addEllipse(QRectF(cx - r + 5.0, cy - r - 2.0, r * 2, r * 2))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawPath(moon.subtracted(cutter))


# ═══════════════════════════════════════════════════════════════════════
# FlagCheckbox — флажок с подписью (ручной ввод серийного номера)
# ═══════════════════════════════════════════════════════════════════════

class FlagCheckbox(QAbstractButton):
    """Флажок: квадрат 20x20 с галочкой + текст. Клик — штатное поведение
    QAbstractButton (toggled), вручную mouseReleaseEvent не переопределяем."""

    def __init__(self, text: str, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setCheckable(True)
        self.setObjectName("FlagCheckbox")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self._text = text
        font = QFont("Segoe UI", 10)
        fm = QFontMetrics(font)
        width = 30 + fm.horizontalAdvance(text) + 6
        self.setFixedSize(max(220, width), 26)
        self.setFont(font)

    def sync_checked(self, value: bool) -> None:
        """Установить состояние без эмиссии toggled (восстановление из настроек)."""
        self.blockSignals(True)
        self.setChecked(value)
        self.blockSignals(False)
        self.update()

    def paintEvent(self, event) -> None:
        from app.ui.theme import palette_for
        from app.settings import load

        settings = load()
        pal = palette_for(settings.theme)
        checked = self.isChecked()

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # Квадрат флажка
        box = QRectF(1, 3, 20, 20)
        if checked or self.underMouse() or self.hasFocus():
            border_color = QColor(pal.neon)
        else:
            border_color = QColor(pal.border)
        painter.setPen(QPen(border_color, 1.5))
        painter.setBrush(QColor(pal.neon) if checked else QColor(pal.bg_card))
        painter.drawRoundedRect(box, 6, 6)

        # Галочка
        if checked:
            check = QPainterPath()
            check.moveTo(6.0, 13.5)
            check.lineTo(10.5, 18.0)
            check.lineTo(17.0, 8.0)
            painter.setPen(QPen(QColor("#051a0d"), 2.5, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(check)

        # Подпись
        painter.setFont(QFont("Segoe UI", 10))
        painter.setPen(QColor(pal.text) if checked else QColor(pal.text_muted))
        painter.drawText(QRectF(30, 0, self.width() - 30, 26),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._text)


# ═══════════════════════════════════════════════════════════════════════
# PillSelect
# ═══════════════════════════════════════════════════════════════════════

@dataclass(frozen=True, slots=True)
class SelectOption:
    text: str
    value: str
    enabled: bool = True
    description: str = ""


class PillSelect(QPushButton):
    changed = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Pill")
        self.setFixedHeight(48)
        self.setMinimumWidth(320)
        self.setMaximumWidth(440)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(24)
        shadow.setOffset(0, 6)
        shadow.setColor(QColor(0, 0, 0, 40))
        self.setGraphicsEffect(shadow)

        self._options: list[SelectOption] = []
        self._selected_value: Optional[str] = None
        self._placeholder = "Выбор..."

        self._menu = QMenu(self)
        self._menu.setObjectName("PillMenu")
        self.clicked.connect(self._show_menu)

    def set_placeholder(self, text: str) -> None:
        self._placeholder = text
        self.update()

    def set_options(self, options: list[SelectOption], selected_value: Optional[str] = None) -> None:
        self._options = options
        self._menu.clear()

        for opt in options:
            action = self._menu.addAction(opt.text)
            action.setData(opt.value)
            action.setEnabled(opt.enabled)
            if opt.description:
                action.setToolTip(opt.description)

            if opt.value == selected_value:
                action.setFont(QFont("Segoe UI", 10, QFont.Weight.DemiBold))

            action.triggered.connect(lambda _checked, v=opt.value: self._on_selected(v))

        if selected_value is not None:
            self._selected_value = selected_value
        elif self._selected_value not in [o.value for o in options if o.enabled]:
            self._selected_value = None

        self.update()

    def _show_menu(self) -> None:
        self._menu.exec(self.mapToGlobal(self.rect().bottomLeft()))

    def _on_selected(self, value: str) -> None:
        if self._selected_value != value:
            self._selected_value = value
            self.changed.emit(value)
            self.update()

    def current_value(self) -> Optional[str]:
        return self._selected_value

    def paintEvent(self, event) -> None:
        super().paintEvent(event)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        from app.ui.theme import palette_for
        from app.settings import load

        settings = load()
        pal = palette_for(settings.theme)

        text_color = QColor(pal.text) if self.isEnabled() else QColor(pal.text_faint)
        painter.setPen(text_color)

        font = QFont("Segoe UI", 14, QFont.Weight.Medium)
        painter.setFont(font)

        display_text = self._placeholder
        if self._selected_value:
            for opt in self._options:
                if opt.value == self._selected_value:
                    display_text = opt.text
                    break

        text_rect = self.rect().adjusted(20, 0, -40, 0)
        painter.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, display_text)

        chevron_color = QColor(pal.text_muted)
        chevron_pm = glyph_pixmap("chevron-down", chevron_color, 16)
        painter.drawPixmap(self.width() - 32, (self.height() - 16) // 2, chevron_pm)


# ═══════════════════════════════════════════════════════════════════════
# StartButton — идеальный круг, расширенная область отрисовки для glow
# ═══════════════════════════════════════════════════════════════════════

class StartButton(QPushButton):
    """Круг 260x260 внутри виджета 340x340.

    Glow полностью затухает (alpha=0) на радиусе 170px — ровно до краёв
    виджета, поэтому квадратная граница хитбокса никогда не видна.
    Виджет уменьшен с 460 до 340 ради места в окне при развёрнутых логах.
    Пока кнопка disabled — серая, без неона и без пульса.

    Взаимодействие: клик мышью по кругу или Space при фокусе на кнопке
    (кнопка фокусируема, штатное поведение QPushButton эмитит clicked).
    В рабочем состоянии круг превращается в кольцевой индикатор:
    радиальные деления, неоновый сектор от верха по часовой, белое
    внутреннее кольцо с процентом в центре. Визуальный механизм:
    set_progress(value) для ручного управления от будущей прошивочной
    логики или start_progress(duration_ms) для автономного заполнения.
    """

    _BTN_RADIUS = 130   # радиус самого круга
    _GLOW_RADIUS = 170  # радиус, на котором glow полностью прозрачен (выброс за круг — 40px)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__("СТАРТ", parent)
        self.setObjectName("StartButton")
        # Виджет больше круга на glow по краям (170px от центра до края)
        self.setFixedSize(340, 340)
        # Фокусируема: Space при фокусе штатно эмитит clicked у QPushButton
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self._working = False
        self._alert = False  # красное мигание на время перезапуска по питанию
        self._waiting = False  # живой индикатор пауз (питание/RSA): сектор дышит

        # Пульс стартует только когда кнопка активна (см. setEnabled)
        self._pulse_phase = 0.0
        self._pulse_timer = QTimer(self)
        self._pulse_timer.setInterval(40)
        self._pulse_timer.timeout.connect(self._pulse_tick)

        # Круговой прогресс (рабочее состояние)
        self._progress = 0.0
        self._progress_elapsed = 0
        self._progress_duration = 1500
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(16)
        self._progress_timer.timeout.connect(self._advance_progress)

        # По умолчанию НЕактивна: серый круг без неона до выбора устройства и порта
        self.setEnabled(False)

    def setEnabled(self, enabled: bool) -> None:  # noqa: N802 (Qt-стиль)
        super().setEnabled(enabled)
        self._update_pulse_timer()
        self.update()

    def _update_pulse_timer(self) -> None:
        # Неоновый пульс — только в обычном активном состоянии; в рабочем
        # состоянии его сменяет прогресс. При alert таймер крутит красное
        # мигание, при waiting — медленное дыхание сектора на паузах.
        want = self._alert or self._waiting or (self.isEnabled() and not self._working)
        if want:
            if not self._pulse_timer.isActive():
                self._pulse_timer.start()
        else:
            self._pulse_timer.stop()

    def _pulse_tick(self) -> None:
        if not (self._alert or self._waiting or (self.isEnabled() and not self._working)):
            return
        self._pulse_phase += 0.07  # скорость пульса x1.4 к прежней (0.05)
        self.update()

    def set_power_alert(self, active: bool) -> None:
        """Красное быстрое мигание на время перезапуска устройства по питанию."""
        self._alert = bool(active)
        self._update_pulse_timer()
        self.update()

    def set_waiting(self, active: bool) -> None:
        """Живой индикатор пауз ожидания (питание/RSA): сектор медленно дышит,
        чтобы было видно, что процесс жив, а не завис."""
        self._waiting = bool(active)
        self._update_pulse_timer()
        self.update()

    # ── Круговой прогресс ──────────────────────────────────────────

    def set_progress(self, value: float) -> None:
        """Установить прогресс 0..1 (значение за пределами клампится)."""
        self._progress = max(0.0, min(1.0, float(value)))
        self.update()

    def progress(self) -> float:
        return self._progress

    def start_progress(self, duration_ms: int = 1500) -> None:
        """Автономно заполнить сектор за duration_ms (демо/заглушка)."""
        self._progress_duration = max(1, int(duration_ms))
        self._progress_elapsed = 0
        self.set_progress(0.0)
        self._progress_timer.start()

    def stop_progress(self) -> None:
        self._progress_timer.stop()

    def _advance_progress(self) -> None:
        self._progress_elapsed += self._progress_timer.interval()
        value = self._progress_elapsed / self._progress_duration
        self.set_progress(min(1.0, value))
        if value >= 1.0:
            self._progress_timer.stop()

    def _inside_button(self, pos) -> bool:
        center = self.rect().center()
        return (pos.x() - center.x()) ** 2 + (pos.y() - center.y()) ** 2 <= self._BTN_RADIUS ** 2

    def mousePressEvent(self, event) -> None:
        # Клик засчитывается только по самому кругу, а не по квадратному виджету
        if self._inside_button(event.pos()):
            super().mousePressEvent(event)
        else:
            event.ignore()

    def mouseReleaseEvent(self, event) -> None:
        if self._inside_button(event.pos()):
            super().mouseReleaseEvent(event)
        else:
            event.ignore()

    def mouseMoveEvent(self, event) -> None:
        if self.isEnabled() and self._inside_button(event.pos()):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.setCursor(Qt.CursorShape.ArrowCursor)
        super().mouseMoveEvent(event)

    def set_working(self, working: bool, duration_ms: Optional[int] = 1500) -> None:
        """Рабочее состояние: неон → стартовая схема + секторный прогресс.

        duration_ms — за сколько заполнить сектор автономно; None —
        прогрессом управляет внешняя логика через set_progress().
        """
        self._working = working
        self.setProperty("working", working)
        self.style().unpolish(self)
        self.style().polish(self)

        if working:
            self.setText("…")  # текст кнопки не используется в paintEvent
            self.setEnabled(False)
            if duration_ms is not None:
                self.start_progress(duration_ms)
            else:
                self.set_progress(0.0)
        else:
            self.stop_progress()
            self._progress = 0.0
            self._alert = False
            self._waiting = False
            self.setText("СТАРТ")
            self.setEnabled(True)
        self.update()

    def paintEvent(self, event) -> None:
        from app.ui.theme import palette_for
        from app.settings import load

        settings = load()
        pal = palette_for(settings.theme)

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        # Центр виджета (460x460)
        center = self.rect().center()
        btn_radius = self._BTN_RADIUS

        is_enabled = self.isEnabled() and not self._working

        # === ГЛОУ — только для активной кнопки, полностью внутри виджета ===
        # Выброс свечения за круг уменьшен вдвое (40px вместо 80px):
        # слои 150 и 170 при круге 130, alpha=0 на r=170 — до краёв виджета
        # (230px от центра) свет нулевой, квадратной границы не видно.
        # Красное мигание перезапуска питания: быстро (фаза x6) и сильно
        alert_blink = (math.sin(self._pulse_phase * 6.0) + 1) * 0.5 if self._alert else 0.0
        # Медленное дыхание сектора на паузах ожидания (питание/RSA)
        waiting_pulse = (math.sin(self._pulse_phase * 2.0) + 1) * 0.5 if self._waiting else 0.0

        if is_enabled or self._working:
            if self._alert:
                glow_base = QColor(pal.danger)
                glow_intensity = 0.25 + 0.75 * alert_blink
            elif self._working and self._waiting:
                glow_base = QColor(pal.neon_glow)
                glow_intensity = 0.25 + 0.45 * waiting_pulse
            elif self._working:
                # Рабочее состояние — зелёный неон без синего, пульс гаснет,
                # свечение статично на средней яркости
                glow_base = QColor(pal.neon_glow)
                glow_intensity = 0.45
            else:
                glow_base = QColor(pal.neon_glow)
                pulse = (math.sin(self._pulse_phase) + 1) * 0.5  # 0..1
                # Амплитуда: от почти полного затухания до максимума
                glow_intensity = 0.10 + pulse * 0.90  # 0.10 .. 1.0

            for glow_radius, base_alpha in ((150, 150), (self._GLOW_RADIUS, 95)):
                gr = QRadialGradient(center, glow_radius)
                edge = btn_radius / glow_radius  # доля радиуса на границе круга кнопки
                a0 = int(base_alpha * glow_intensity)
                gc = QColor(glow_base)
                gc.setAlpha(a0)
                gr.setColorAt(0, gc)
                gr.setColorAt(edge, gc)
                # на границе круга — ещё заметный свет, дальше плавно в ноль
                mid = QColor(glow_base)
                mid.setAlpha(int(a0 * 0.45))
                gr.setColorAt(edge + (1.0 - edge) * 0.5, mid)
                gr.setColorAt(1, Qt.GlobalColor.transparent)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(gr)
                painter.drawEllipse(center, glow_radius, glow_radius)

        # === ОСНОВНАЯ КНОПКА (круг 260x260 в центре) ===
        if is_enabled:
            bg_grad = QRadialGradient(center, btn_radius)
            if self.isDown():
                # Нажата (мышь или Space): чуть темнее — тактильная отдача
                bg_grad.setColorAt(0, QColor(pal.neon))
                bg_grad.setColorAt(1, QColor(pal.neon_dim).darker(115))
            else:
                bg_grad.setColorAt(0, QColor(pal.neon).lighter(110))
                bg_grad.setColorAt(0.5, QColor(pal.neon))
                bg_grad.setColorAt(1, QColor(pal.neon_dim))
        elif self._working:
            # Стартовая схема: глубокая тёмно-синяя дорожка под сектором прогресса;
            # при alert дорожка уходит в тёмно-красный тон
            bg_grad = QRadialGradient(center, btn_radius)
            if self._alert:
                bg_grad.setColorAt(0, QColor(pal.danger).darker(165))
                bg_grad.setColorAt(1, QColor(pal.bg_card))
            else:
                bg_grad.setColorAt(0, QColor(pal.bg_card_hover))
                bg_grad.setColorAt(1, QColor(pal.bg_card))
        else:
            # DISABLED — серый, без неона
            bg_grad = QRadialGradient(center, btn_radius)
            bg_grad.setColorAt(0, QColor(pal.disabled_bg).lighter(110))
            bg_grad.setColorAt(1, QColor(pal.disabled_bg))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(bg_grad)
        painter.drawEllipse(center, btn_radius, btn_radius)

        # Внутренняя кромка (только для активных)
        if is_enabled or self._working:
            inner_pen = QPen(QColor(255, 255, 255, 30), 1)
            painter.setPen(inner_pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, btn_radius - 1, btn_radius - 1)

        # Рабочее состояние: кольцевой индикатор поверх дорожки
        if self._working:
            self._draw_progress_ticks(
                painter, center, btn_radius, pal,
                accent=pal.danger if self._alert else None,
            )
            if self._progress > 0.0:
                self._draw_progress_sector(painter, center, btn_radius, pal)
            # Внутренний диск и светлое кольцо (процент рисуется ниже)
            inner_r = int(btn_radius * 0.49)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(pal.bg_deep))
            painter.drawEllipse(center, inner_r, inner_r)
            painter.setPen(QPen(QColor(pal.text), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, inner_r, inner_r)

        # Кольцо фокуса: подсказка, что Space сработает именно по этой кнопке
        if is_enabled and self.hasFocus():
            painter.setPen(QPen(QColor(255, 255, 255, 80), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawEllipse(center, btn_radius + 5, btn_radius + 5)

        # Текст
        if self._working:
            text = f"{int(round(self._progress * 100))}%"
            font_size = 30
        else:
            text = "СТАРТ"
            # 1.2x больше
            font_size = 26

        font = QFont("Segoe UI", font_size, QFont.Weight.Black)
        font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0 if self._working else 2)
        painter.setFont(font)

        if is_enabled:
            text_color = QColor("#051a0d")
        elif self._working:
            text_color = QColor(pal.danger) if self._alert else QColor(pal.neon)
        else:
            text_color = QColor(pal.disabled_text)

        painter.setPen(text_color)

        fm = QFontMetrics(font)
        text_rect = fm.boundingRect(text)
        # Центрирование по вертикали: центр текстового поля совпадает с центром кнопки
        baseline_y = center.y() + (fm.ascent() - fm.descent()) // 2
        painter.drawText(
            center.x() - text_rect.width() // 2,
            baseline_y,
            text
        )

    @staticmethod
    def _draw_progress_ticks(painter: QPainter, center: QPoint, r: int, pal: Palette,
                             accent: str | None = None) -> None:
        """Радиальные деления кольца: 20 линий от внутреннего кольца к краю."""
        inner_r = int(r * 0.49)
        tick_color = QColor(accent) if accent else QColor(pal.neon)
        tick_color.setAlpha(165)
        painter.setPen(QPen(tick_color, 2.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        for k in range(20):
            a = math.radians(-90.0 + k * 18.0)
            ca, sa = math.cos(a), math.sin(a)
            painter.drawLine(
                QPointF(center.x() + (inner_r + 3) * ca, center.y() + (inner_r + 3) * sa),
                QPointF(center.x() + (r - 5) * ca, center.y() + (r - 5) * sa),
            )

    def _draw_progress_sector(self, painter: QPainter, center: QPoint, r: int, pal: Palette) -> None:
        """Заполненный сектор кольца: от верха по часовой, зелёный неон.

        Только полоса между внутренним кольцом и краем — центр не затрагивается.
        Путь строится вручную по экранным углам (y вниз): arcTo не используем,
        его соглашение углов стартует от юга.
        """
        inner_r = int(r * 0.49)
        outer_r = r - 4
        rect = QRectF(center.x() - r, center.y() - r, r * 2, r * 2)
        grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
        if self._alert:
            grad.setColorAt(0, QColor(pal.danger).lighter(112))
            grad.setColorAt(1, QColor(pal.danger).darker(125))
        elif self._waiting:
            breath = (math.sin(self._pulse_phase * 2.0) + 1) * 0.5
            grad.setColorAt(0, QColor(pal.neon).lighter(110 + int(35 * breath)))
            grad.setColorAt(1, QColor(pal.neon_dim).lighter(100 + int(20 * breath)))
        else:
            grad.setColorAt(0, QColor(pal.neon).lighter(115))
            grad.setColorAt(1, QColor(pal.neon_dim))

        steps = max(2, int(self._progress * 72))
        path = QPainterPath()
        for i in range(steps + 1):
            a = math.radians(-90.0 + self._progress * 360.0 * i / steps)
            pt = QPointF(center.x() + outer_r * math.cos(a), center.y() + outer_r * math.sin(a))
            if i == 0:
                path.moveTo(pt)
            else:
                path.lineTo(pt)
        for i in range(steps, -1, -1):
            a = math.radians(-90.0 + self._progress * 360.0 * i / steps)
            path.lineTo(QPointF(center.x() + inner_r * math.cos(a), center.y() + inner_r * math.sin(a)))
        path.closeSubpath()

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(grad)
        painter.drawPath(path)

        # Ведущая граница сектора — радиальная линия на текущей позиции
        if 0.0 < self._progress < 1.0:
            a = math.radians(-90.0 + self._progress * 360.0)
            ca, sa = math.cos(a), math.sin(a)
            painter.setPen(QPen(QColor(255, 255, 255, 200), 3))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawLine(
                QPointF(center.x() + inner_r * ca, center.y() + inner_r * sa),
                QPointF(center.x() + outer_r * ca, center.y() + outer_r * sa),
            )


# ═══════════════════════════════════════════════════════════════════════
# LogPanel — короче (1 строка свернутый), шире
# ═══════════════════════════════════════════════════════════════════════

class LogPanel(QFrame):
    fullscreen_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._expanded = True
        self._collapsed_h = 48
        self._expanded_h = 260

        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(32)
        shadow.setOffset(0, 8)
        shadow.setColor(QColor(0, 0, 0, 50))
        self.setGraphicsEffect(shadow)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._edit = QPlainTextEdit()
        self._edit.setObjectName("LogPanel")
        self._edit.setReadOnly(True)
        self._edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth)
        self._edit.setMaximumBlockCount(2000)
        self._edit.setPlaceholderText("Логи")
        self._edit.setFont(QFont("Consolas", 11))
        # Лог только для чтения: фокус ему не нужен (иначе Space на нём/уводит фокус)
        self._edit.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        layout.addWidget(self._edit)

        # Свёрнутый вид: отдельная однострочная подпись с ПОСЛЕДНЕЙ записью.
        # Редактор в свёрнутом виде прячем: его viewport на высоте одной строки
        # показывал пустой хвост документа/обрезанные буквы (полевые скрины).
        self._collapsed_label = QLabel(self)
        self._collapsed_label.setObjectName("LogCollapsed")
        self._collapsed_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self._collapsed_label.setFont(QFont("Consolas", 11))
        self._collapsed_label.setVisible(False)
        layout.addWidget(self._collapsed_label)

        # Кнопка разворота на весь экран (правый верхний угол, режим large)
        self._expand_btn = QPushButton(self)
        self._expand_btn.setObjectName("Icon")
        self._expand_btn.setFixedSize(34, 34)
        self._expand_btn.setToolTip("На весь экран")
        self._expand_btn.setIcon(glyph_icon("expand", QColor("#00ff88"), 18))
        self._expand_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._expand_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._expand_btn.clicked.connect(self.fullscreen_requested.emit)
        self._expand_btn.setVisible(False)

        # История строк (текст, уровень). Цвета НЕ вшиваем в документ навсегда:
        # при смене темы лог перерисовывается из истории актуальной палитрой,
        # иначе строки старой темы остаются светлыми на светлом фоне.
        self._entries: list[tuple[str, str]] = []
        
        # Анти-флуд: отслеживание последнего сообщения и счётчика повторов
        self._last_log_text: str = ""
        self._last_log_count: int = 0

        self.set_expanded(True)

    @staticmethod
    def _current_pal():
        from app.ui.theme import palette_for
        from app.settings import load
        return palette_for(load().theme)

    @staticmethod
    def _color_for(level: str, pal) -> QColor:
        color_map = {
            "info": pal.text,
            "ok": pal.success,
            "warn": pal.warning,
            "error": pal.danger,
        }
        return QColor(color_map.get(level, pal.text))

    def _insert_line(self, full_text: str, level: str, pal) -> None:
        fmt = QTextCharFormat()
        fmt.setForeground(self._color_for(level, pal))
        cursor = QTextCursor(self._edit.document())
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertText(full_text + "\n", fmt)

    def log(self, text: str, level: str = "info") -> None:
        from datetime import datetime

        ts = datetime.now().strftime("[%H:%M:%S]")
        full_text = f"{ts} {text}"

        # Anti-flood: схлопываем одинаковые повторяющиеся строки
        if full_text == self._last_log_text:
            self._last_log_count += 1
            # Обновляем последнюю запись в истории
            if self._entries:
                self._entries[-1] = (f"{self._entries[-1][0]} (×{self._last_log_count + 1})", self._entries[-1][1])
            self._update_collapsed_label()
            return

        # Новое сообщение — сбрасываем счётчик
        if self._last_log_count > 0:
            # Предыдущая серия закончилась, ничего дополнительно не делаем
            pass
        self._last_log_text = full_text
        self._last_log_count = 0

        ts = datetime.now().strftime("[%H:%M:%S]")
        full_text = f"{ts} {text}"

        self._entries.append((full_text, level))
        if len(self._entries) > 2000:
            self._entries.pop(0)

        self._insert_line(full_text, level, self._current_pal())
        self._update_collapsed_label()

        scrollbar = self._edit.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def _update_collapsed_label(self) -> None:
        if not self._entries:
            self._collapsed_label.setText("Логи")
            self._collapsed_label.setStyleSheet("")
            return
        text, level = self._entries[-1]
        color = self._color_for(level, self._current_pal())
        self._collapsed_label.setText(text)
        self._collapsed_label.setStyleSheet(f"color: {color.name()};")

    def refresh_theme(self) -> None:
        """Перерисовать историю актуальной палитрой (при смене темы)."""
        self._expand_btn.setIcon(glyph_icon("expand", self._current_pal().neon, 18))
        scrollbar = self._edit.verticalScrollBar()
        at_bottom = scrollbar.value() >= scrollbar.maximum() - 2
        prev_value = scrollbar.value()

        pal = self._current_pal()
        self._edit.clear()
        for full_text, level in self._entries:
            self._insert_line(full_text, level, pal)

        if at_bottom:
            scrollbar.setValue(scrollbar.maximum())
        else:
            scrollbar.setValue(min(prev_value, scrollbar.maximum()))
        self._update_collapsed_label()

    def clear(self) -> None:
        self._entries.clear()
        self._edit.clear()

    def set_expanded(self, expanded: bool) -> None:
        self._expanded = expanded
        if expanded:
            # Гибкая высота с потолком: layout может ужать панель под окно,
            # вместо того чтобы она налезала на кнопку START при нехватке места
            self.setMinimumHeight(self._collapsed_h)
            self.setMaximumHeight(self._expanded_h)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            self._edit.setStyleSheet("")
            self._edit.show()
            self._collapsed_label.hide()
            QTimer.singleShot(0, self._scroll_to_bottom)
        else:
            self.setFixedHeight(self._collapsed_h)
            self._edit.hide()
            self._update_collapsed_label()
            self._collapsed_label.show()

    def _scroll_to_bottom(self) -> None:
        scrollbar = self._edit.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def is_expanded(self) -> bool:
        return self._expanded

    expanded = property(is_expanded, set_expanded)

    def set_size_heights(self, collapsed_h: int, expanded_h: int) -> None:
        """Высоты свёрнутого/развёрнутого вида по размеру логов из настроек."""
        self._collapsed_h = collapsed_h
        self._expanded_h = expanded_h
        self.set_expanded(self._expanded)

    def set_expand_button_visible(self, visible: bool) -> None:
        self._expand_btn.setVisible(visible)
        if visible:
            self._position_expand_button()

    def _position_expand_button(self) -> None:
        if hasattr(self, "_expand_btn"):
            self._expand_btn.move(max(0, self.width() - 42), 8)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._position_expand_button()


# ═══════════════════════════════════════════════════════════════════════
# Chip
# ═══════════════════════════════════════════════════════════════════════

class Chip(QLabel):
    def __init__(self, text: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(text, parent)
        self.setObjectName("Chip")
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFont(QFont("Segoe UI", 10, QFont.Weight.Medium))
        self.setContentsMargins(12, 5, 12, 5)


__all__ = [
    "glyph_pixmap", "glyph_icon", "shield_pixmap", "shield_icon",
    "ThemeToggle", "FlagCheckbox", "PillSelect", "SelectOption", "StartButton",
    "LogPanel", "Chip",
]