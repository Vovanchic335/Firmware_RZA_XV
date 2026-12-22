from __future__ import annotations

"""Палитры — Deep Dark Blue / Light."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Palette:
    name: str
    title: str

    bg_deep: str
    bg_card: str
    bg_card_hover: str
    bg_sidebar: str
    border: str
    border_subtle: str

    text: str
    text_muted: str
    text_faint: str

    neon: str
    neon_glow: str
    neon_dim: str

    blurple: str
    blurple_hover: str

    success: str
    danger: str
    warning: str
    info: str

    scroll_thumb: str
    scroll_thumb_hover: str

    # Неактивная кнопка
    disabled_bg: str
    disabled_text: str

    # Мягкий синий заголовка бренда
    brand: str


DARK = Palette(
    name="dark",
    title="Тёмная",
    bg_deep="#0a0e17",
    bg_card="#0f141e",
    bg_card_hover="#151c2b",
    bg_sidebar="#0d111a",
    border="#1a2332",
    border_subtle="#121a28",
    text="#e8ebf0",
    text_muted="#6b7a94",
    text_faint="#445069",
    neon="#00ff88",
    neon_glow="#00ff88",
    neon_dim="#00cc6a",
    blurple="#5865f2",
    blurple_hover="#6a76f5",
    success="#00d47e",
    danger="#ff3355",
    warning="#ffaa00",
    info="#00aaff",
    scroll_thumb="#1a2332",
    scroll_thumb_hover="#232d3f",
    disabled_bg="#1a1f2e",
    disabled_text="#2a3548",
    brand="#7aa2f7",
)

LIGHT = Palette(
    name="light",
    title="Светлая",
    bg_deep="#f0f2f5",
    bg_card="#ffffff",
    bg_card_hover="#e8ebef",
    bg_sidebar="#ffffff",
    border="#d1d5db",
    border_subtle="#e5e7eb",
    text="#0f1419",
    text_muted="#5c6a82",
    text_faint="#8b98ad",
    neon="#00b86b",
    neon_glow="#00d47e",
    neon_dim="#009958",
    blurple="#5865f2",
    blurple_hover="#4752c4",
    success="#00a85e",
    danger="#dc2626",
    warning="#d97706",
    info="#0284c7",
    scroll_thumb="#cbd5e1",
    scroll_thumb_hover="#94a3b8",
    disabled_bg="#e8e8ed",
    disabled_text="#b0b0b8",
    brand="#4a6fd4",
)

PALETTES = (DARK, LIGHT)
THEME_DARK = "dark"
THEME_LIGHT = "light"


def palette_for(name: str) -> Palette:
    for p in PALETTES:
        if p.name == name:
            return p
    return DARK


def theme_names() -> tuple[str, ...]:
    return tuple(p.name for p in PALETTES)


def dump_palette(pal: Palette) -> str:
    return "\n".join(f"{k} = {v}" for k, v in vars(pal).items())


FONT_FAMILY = "Segoe UI"
FONT_MONO = "Consolas"


def stylesheet(pal: Palette) -> str:
    return f"""
/* ============================================================
   Глобальные базовые стили
   ============================================================ */
QWidget {{
    font-family: "{FONT_FAMILY}";
    font-size: 10pt;
    color: {pal.text};
    background-color: transparent;
}}

QMainWindow {{
    background-color: {pal.bg_deep};
    border: none;
}}

QDialog {{
    background-color: {pal.bg_card};
    border: 1px solid {pal.border};
    border-radius: 16px;
}}

QToolTip {{
    background-color: {pal.bg_card};
    color: {pal.text};
    border: 1px solid {pal.border};
    border-radius: 10px;
    padding: 8px 12px;
    font-size: 9pt;
}}

QWidget *::selection {{
    background-color: {pal.neon};
    color: {pal.bg_deep};
}}

/* ============================================================
   Sidebar
   ============================================================ */
#Sidebar {{
    background-color: {pal.bg_sidebar};
    border-right: 1px solid {pal.border};
    min-width: 260px;
    max-width: 260px;
}}

#SidebarHeader {{
    background: transparent;
    border: none;
}}

#BrandTitle {{
    color: {pal.brand};
    font-size: 26px;
    font-weight: 700;
    background: transparent;
}}
#BrandSub {{
    color: {pal.text_muted};
    font-size: 13px;
    background: transparent;
}}
#BrandVersion {{
    color: {pal.neon};
    font-size: 12px;
    font-weight: 700;
    background: transparent;
}}

/* ============================================================
   PillSelect
   ============================================================ */
#Pill {{
    background-color: {pal.bg_card};
    color: {pal.text};
    border: 1px solid {pal.border};
    border-radius: 12px;
    min-height: 48px;
    min-width: 320px;
    max-width: 440px;
    padding: 0 20px;
    font-size: 15px;
    font-weight: 600;
    text-align: left;
}}
#Pill:hover:!disabled {{
    background-color: {pal.bg_card_hover};
    border-color: {pal.neon};
}}
#Pill:pressed:!disabled {{
    background-color: {pal.bg_card};
    border-color: {pal.neon};
}}
#Pill:disabled {{
    background-color: {pal.bg_sidebar};
    color: {pal.text_faint};
    border-color: {pal.border_subtle};
}}
#Pill:focus {{
    border: 2px solid {pal.neon};
    padding: 0 19px;
}}

#PillMenu {{
    background-color: {pal.bg_card};
    border: 1px solid {pal.border};
    border-radius: 12px;
    padding: 8px;
}}
#PillMenu::item {{
    background-color: transparent;
    color: {pal.text};
    border-radius: 8px;
    padding: 12px 16px;
    min-width: 300px;
    font-size: 14px;
}}
#PillMenu::item:selected {{
    background-color: {pal.bg_card_hover};
    color: {pal.text};
}}
#PillMenu::item:disabled {{
    color: {pal.text_faint};
}}
#PillMenu::separator {{
    height: 1px;
    background: {pal.border_subtle};
    margin: 8px 12px;
}}

/* ============================================================
   Кнопки
   ============================================================ */
QPushButton {{
    background-color: transparent;
    color: {pal.text};
    border: none;
    border-radius: 10px;
    padding: 10px 20px;
    font-weight: 600;
}}
QPushButton:hover:!disabled {{
    background-color: {pal.bg_card_hover};
}}
QPushButton:pressed:!disabled {{
    background-color: {pal.bg_card};
}}
QPushButton:disabled {{
    color: {pal.text_faint};
}}

/* Icon button — с видимым контуром (обновление портов, настройки) */
QPushButton#Icon {{
    background-color: {pal.bg_card};
    border: 1px solid {pal.text_muted};
    border-radius: 12px;
    padding: 6px;
    /* Размер кнопки (52x52) задаёт setFixedSize в коде: min/max-width в QSS
       здесь задают контентную ширину, и padding/border добавлялись сверху */
}}
QPushButton#Icon:hover:!disabled {{
    background-color: {pal.bg_card_hover};
    border-color: {pal.neon};
}}
QPushButton#Icon:pressed:!disabled {{
    background-color: {pal.bg_card};
    border-color: {pal.neon_dim};
}}

/* ============================================================
   Primary / Ghost (диалоги)
   ============================================================ */
QPushButton#Primary {{
    background-color: {pal.neon};
    color: #051a0d;
    border: none;
    font-weight: 700;
}}
QPushButton#Primary:hover:!disabled {{
    background-color: {pal.neon_glow};
}}
QPushButton#Primary:pressed:!disabled {{
    background-color: {pal.neon_dim};
}}

QPushButton#Ghost {{
    background-color: transparent;
    border: 1px solid {pal.border};
    color: {pal.text};
}}
QPushButton#Ghost:hover:!disabled {{
    background-color: {pal.bg_card_hover};
    border-color: {pal.neon};
}}

/* Операторский баннер (питание/RSA на время прошивки) */
#OperatorBanner {{
    background-color: {pal.bg_card};
    border: 2px solid {pal.neon};
    border-radius: 14px;
}}
#OperatorBanner QLabel {{
    color: {pal.text};
    font-size: 16px;
    font-weight: 700;
}}

/* Свёрнутая строка логов (последняя запись целиком, без скролла редактора) */
#LogCollapsed {{
    font-family: "Consolas";
    font-size: 11pt;
}}

/* Подсказка панели серийного номера */
#SerialHint {{
    color: {pal.text_muted};
    font-size: 11px;
}}

/* Счётчик прошитых плат (левый нижний угол, приглушённо) */
#CounterLabel {{
    color: {pal.text_faint};
    font-size: 11px;
}}

/* Полноэкранный лог */
#LogFullscreen {{
    background-color: {pal.bg_deep};
}}

/* Кнопка отмены прошивки */
QPushButton#DangerButton {{
    background-color: {pal.danger};
    color: #ffffff;
    border: none;
    border-radius: 10px;
    padding: 10px 22px;
    font-weight: 700;
}}
QPushButton#DangerButton:hover:!disabled {{
    background-color: #d9263f;
}}
QPushButton#DangerButton:pressed:!disabled {{
    background-color: #b81f34;
}}

/* ============================================================
   QLineEdit (поля ввода диалогов)
   ============================================================ */
QLineEdit {{
    background-color: {pal.bg_deep};
    border: 1px solid {pal.border};
    border-radius: 10px;
    color: {pal.text};
    padding: 10px 12px;
    selection-background-color: {pal.neon};
    selection-color: {pal.bg_deep};
}}
QLineEdit:hover:!disabled {{
    border-color: {pal.neon};
}}
QLineEdit:focus {{
    border: 2px solid {pal.neon};
    padding: 9px 11px;
}}

/* ============================================================
   StartButton — полностью кастомная отрисовка в paintEvent
   QSS здесь только для disabled состояния текста
   ============================================================ */
#StartButton {{
    background-color: transparent;
    border: none;
    /* Размер задаёт виджет (460x460, круг 260 внутри) — QSS не ограничивает,
       иначе glow обрезается по квадрату хитбокса. */
}}
#StartButton:disabled {{
    color: {pal.disabled_text};
}}

/* ============================================================
   LogPanel / Card
   ============================================================ */
#Card {{
    background-color: {pal.bg_card};
    border: 1px solid {pal.border};
    border-radius: 16px;
}}

#LogPanel {{
    background-color: {pal.bg_deep};
    border: none;
    border-radius: 12px;
    font-family: "{FONT_MONO}";
    font-size: 11px;
    color: {pal.text};
    selection-background-color: {pal.neon};
    selection-color: {pal.bg_deep};
    padding: 14px;
}}

/* ============================================================
   QPlainTextEdit
   ============================================================ */
QPlainTextEdit, QTextEdit {{
    background-color: {pal.bg_deep};
    border: none;
    border-radius: 10px;
    color: {pal.text};
    selection-background-color: {pal.neon};
    selection-color: {pal.bg_deep};
    padding: 12px;
}}
QPlainTextEdit:focus, QTextEdit:focus {{
    border: 2px solid {pal.neon};
    padding: 11px;
}}

/* ============================================================
   QMenu
   ============================================================ */
QMenu {{
    background-color: {pal.bg_card};
    border: 1px solid {pal.border};
    border-radius: 12px;
    padding: 8px;
}}
QMenu::item {{
    background-color: transparent;
    color: {pal.text};
    border-radius: 8px;
    padding: 10px 24px 10px 16px;
    font-size: 13px;
}}
QMenu::item:selected {{
    background-color: {pal.bg_card_hover};
}}
QMenu::item:disabled {{
    color: {pal.text_faint};
}}
QMenu::separator {{
    height: 1px;
    background: {pal.border_subtle};
    margin: 8px 12px;
}}

/* ============================================================
   QProgressBar
   ============================================================ */
QProgressBar {{
    background-color: {pal.bg_sidebar};
    border: 1px solid {pal.border};
    border-radius: 8px;
    text-align: center;
    color: {pal.text};
    font-weight: 700;
    height: 20px;
}}
QProgressBar::chunk {{
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {pal.neon}, stop:1 {pal.neon_dim});
    border-radius: 7px;
}}

/* ============================================================
   Скроллбары
   ============================================================ */
QScrollBar:vertical {{
    background: transparent;
    width: 8px;
    margin: 4px;
}}
QScrollBar::handle:vertical {{
    background: {pal.scroll_thumb};
    border-radius: 4px;
    min-height: 40px;
    margin: 2px;
}}
QScrollBar::handle:vertical:hover {{
    background: {pal.neon};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; background: none; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: none; }}

QScrollBar:horizontal {{
    background: transparent;
    height: 8px;
    margin: 4px;
}}
QScrollBar::handle:horizontal {{
    background: {pal.scroll_thumb};
    border-radius: 4px;
    min-width: 40px;
    margin: 2px;
}}
QScrollBar::handle:horizontal:hover {{
    background: {pal.neon};
}}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; background: none; }}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: none; }}

/* ============================================================
   ThemeToggle
   ============================================================ */
#ThemeToggle {{
    background-color: {pal.bg_card};
    border: 1px solid {pal.border};
    border-radius: 12px;
    min-width: 48px;
    max-width: 48px;
    min-height: 48px;
    max-height: 48px;
    padding: 0;
}}
#ThemeToggle:hover:!disabled {{
    background-color: {pal.bg_card_hover};
    border-color: {pal.neon};
}}
#ThemeToggle:pressed:!disabled {{
    background-color: {pal.bg_card};
}}
#ThemeToggle:focus {{
    border: 2px solid {pal.neon};
}}

/* ============================================================
   LogToggle
   ============================================================ */
#LogToggle {{
    background-color: transparent;
    border: none;
    border-radius: 10px;
    min-width: 40px;
    max-width: 40px;
    min-height: 40px;
    max-height: 40px;
}}
#LogToggle:hover {{
    background-color: {pal.bg_card_hover};
}}
#LogToggle:pressed {{
    background-color: {pal.bg_card};
}}
"""


__all__ = [
    "Palette", "DARK", "LIGHT", "PALETTES",
    "THEME_DARK", "THEME_LIGHT",
    "palette_for", "theme_names", "dump_palette",
    "FONT_FAMILY", "FONT_MONO", "stylesheet",
]