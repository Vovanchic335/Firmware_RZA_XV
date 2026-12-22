from __future__ import annotations

"""Главное окно — Deep UI, START по центру внизу, логи справа."""

import logging
from datetime import datetime, date
from typing import Optional

from PySide6.QtCore import (
    Qt, QTimer, QSize, QPoint, QByteArray, Signal, QEvent, QThread
)
from PySide6.QtGui import (
    QPixmap, QFont, QIcon, QColor, QCloseEvent, QShowEvent
)
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFrame, QLabel, QLineEdit,
    QPushButton, QSizePolicy, QSpacerItem, QApplication
)

from app.ui.theme import palette_for, stylesheet, THEME_DARK, THEME_LIGHT
from app.ui.widgets import (
    ThemeToggle, FlagCheckbox, PillSelect, SelectOption, StartButton, LogPanel, shield_pixmap, glyph_icon
)
from app.flasher import FlasherService, preflight as flasher_preflight, check_stm32
from app.laurel import LaurelService, preflight_laurel, check_esp32
from app.counter import read_counter, increment_counter
from app.ui.dialogs import SettingsDialog
from app.settings import Settings, load, save
from app.paths import app_root
from app.version import APP_TITLE, VERSION
from app.sound import set_sounds_enabled, play_power_alert


class _Worker(QThread):
    """Выполняет блокирующую операцию, не замораживая интерфейс."""

    progress = Signal(str, int, int)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, func, *args, **kwargs) -> None:
        super().__init__()
        self._func = func
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:
        try:
            if "progress" in self._kwargs:
                self._kwargs["progress"] = self._on_progress
            result = self._func(*self._args, **self._kwargs)
        except Exception as exc:
            self.failed.emit(str(exc))
            return
        self.finished_ok.emit(result)

    def _on_progress(self, name: str, done: int, total: int) -> None:
        self.progress.emit(name, done, total)


logger = logging.getLogger(__name__)


class Sidebar(QFrame):
    """Левая колонка 260px — минималистично, без футера."""

    theme_changed = Signal(str)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(260)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 24, 20, 24)
        layout.setSpacing(20)

        # ── Три щита ──────────────────────────────────────────────
        shields_layout = QHBoxLayout()
        shields_layout.setSpacing(8)
        shields_layout.setAlignment(Qt.AlignmentFlag.AlignLeft)

        # Три одинаковых щита — точь-в-точь иконка из папки, без цветов и букв
        self._shield_labels: list[QLabel] = []
        for _ in range(3):
            lbl = QLabel()
            lbl.setFixedSize(32, 32)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            shields_layout.addWidget(lbl)
            self._shield_labels.append(lbl)

        layout.addLayout(shields_layout)

        # ── Бренд ────────────────────────────────────────────────
        brand = QFrame()
        brand.setObjectName("SidebarHeader")
        brand_layout = QVBoxLayout(brand)
        brand_layout.setContentsMargins(0, 0, 0, 0)
        brand_layout.setSpacing(6)

        self._title = QLabel("Firmware RZA XV")
        self._title.setObjectName("BrandTitle")
        # ×1.3 к прежнему размеру (20 → 26), мягче: Bold вместо Black
        title_font = QFont("Segoe UI", 26, QFont.Weight.Bold)
        title_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, -0.5)
        self._title.setFont(title_font)
        brand_layout.addWidget(self._title)

        self._sub = QLabel("Made by XV")
        self._sub.setObjectName("BrandSub")
        self._sub.setFont(QFont("Segoe UI", 13))
        brand_layout.addWidget(self._sub)

        self._version = QLabel(f"Version {VERSION}")
        self._version.setObjectName("BrandVersion")
        self._version.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        brand_layout.addWidget(self._version)

        layout.addWidget(brand)

        # ── ThemeToggle ──────────────────────────────────────────
        self._theme_toggle = ThemeToggle()
        self._theme_toggle.toggled.connect(self._on_theme_toggled)
        layout.addWidget(self._theme_toggle, alignment=Qt.AlignmentFlag.AlignLeft)

        layout.addStretch()

        # Счётчик прошит этим ПО плат (приглушённо, левый нижний угол)
        self._counter_label = QLabel("Уже прошито этим ПО: …")
        self._counter_label.setObjectName("CounterLabel")
        self._counter_label.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._counter_label)

        self._update_shields()

    def set_counter(self, value) -> None:
        text = "—" if value is None else str(value)
        self._counter_label.setText(f"Уже прошито этим ПО: {text}")

    def _update_shields(self) -> None:
        # Один и тот же исходный пиксмап для всех трёх щитов (тема не влияет)
        pm = shield_pixmap(size=32)
        for lbl in self._shield_labels:
            lbl.setPixmap(pm)

    def _on_theme_toggled(self, checked: bool) -> None:
        theme = THEME_DARK if checked else THEME_LIGHT
        self.theme_changed.emit(theme)

    def sync_theme_toggle(self, is_dark: bool) -> None:
        self._theme_toggle.sync_with_theme(is_dark)

    def apply_theme(self) -> None:
        self._update_shields()


class PillRow(QWidget):
    """Строка: устройство (+ флажок ручного номера у STM32-устройств) + программатор (+ порт прошивки у ПУ) + кнопки."""

    device_changed = Signal(str)
    programmer_changed = Signal(str)
    programmer2_changed = Signal(str)
    manual_serial_changed = Signal(bool)
    refresh_ports = Signal()
    settings_opened = Signal()
    stm32_check_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(28, 20, 28, 0)
        layout.setSpacing(16)

        # Колонка устройства: пилюля сверху, под ней (только Алтей-01) флажок номера
        device_column = QVBoxLayout()
        device_column.setContentsMargins(0, 0, 0, 0)
        device_column.setSpacing(8)
        self._device_column = device_column

        self.device_pill = PillSelect()
        self.device_pill.set_placeholder("Устройство")
        self.device_pill.changed.connect(self._handle_device_changed)
        device_column.addWidget(self.device_pill)

        self.manual_serial_flag = FlagCheckbox("Ручной ввод серийного номера")
        self.manual_serial_flag.toggled.connect(self.manual_serial_changed.emit)

        extra_row = QWidget()
        extra_layout = QHBoxLayout(extra_row)
        extra_layout.setContentsMargins(16, 0, 0, 0)
        extra_layout.setSpacing(0)
        extra_layout.addWidget(self.manual_serial_flag)
        extra_layout.addStretch()
        self.device_extra_row = extra_row
        # Не добавляем в layout изначально: remove/add надёжно схлопывает высоту,
        # в отличие от одного setVisible (Qt кэширует minimumSize layout)
        extra_row.setVisible(False)

        layout.addLayout(device_column, 1)

        programmer_layout = QHBoxLayout()
        programmer_layout.setSpacing(10)

        # Колонка программатора: основная пилюля + под ней порт прошивки (только ПУ)
        programmer_column = QVBoxLayout()
        programmer_column.setContentsMargins(0, 0, 0, 0)
        programmer_column.setSpacing(8)
        self._programmer_column = programmer_column

        self.programmer_pill = PillSelect()
        self.programmer_pill.set_placeholder("Программатор")
        self.programmer_pill.changed.connect(self.programmer_changed.emit)
        programmer_column.addWidget(self.programmer_pill)

        self.progport_pill = PillSelect()
        self.progport_pill.set_placeholder("Порт прошивки")
        self.progport_pill.changed.connect(self.programmer2_changed.emit)
        self.progport_pill.setVisible(False)
        programmer_layout.addLayout(programmer_column, 1)

        self.refresh_btn = QPushButton()
        self.refresh_btn.setObjectName("Icon")
        self.refresh_btn.setFixedSize(52, 52)
        self.refresh_btn.setToolTip("Обновить список COM-портов")
        self.refresh_btn.clicked.connect(self.refresh_ports.emit)
        self.refresh_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        # Шестерёнка настроек — сразу под кнопкой обновления портов
        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("Icon")
        self.settings_btn.setFixedSize(52, 52)
        self.settings_btn.setToolTip("Настройки")
        self.settings_btn.setIcon(glyph_icon("gear", QColor("#00ff88"), 28))
        self.settings_btn.clicked.connect(self.settings_opened.emit)
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        # Проверка связи с STM32 — сразу под шестерёнкой настроек
        self.stm32_btn = QPushButton()
        self.stm32_btn.setObjectName("Icon")
        self.stm32_btn.setFixedSize(52, 52)
        self.stm32_btn.setToolTip("Проверить связь с STM32")
        self.stm32_btn.setIcon(glyph_icon("chip", QColor("#00ff88"), 28))
        self.stm32_btn.clicked.connect(self.stm32_check_requested.emit)
        self.stm32_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        right_buttons = QVBoxLayout()
        right_buttons.setContentsMargins(0, 0, 0, 0)
        right_buttons.setSpacing(8)
        right_buttons.addWidget(self.refresh_btn)
        right_buttons.addWidget(self.settings_btn)
        right_buttons.addWidget(self.stm32_btn)
        programmer_layout.addLayout(right_buttons)

        layout.addLayout(programmer_layout)

    def _set_extra_visible(self, visible: bool) -> None:
        in_layout = self._device_column.indexOf(self.device_extra_row) >= 0
        if visible and not in_layout:
            self._device_column.addWidget(self.device_extra_row)
            self.device_extra_row.setVisible(True)
        elif not visible and in_layout:
            self._device_column.removeWidget(self.device_extra_row)
            self.device_extra_row.setVisible(False)
        self.updateGeometry()

    def _set_progport_visible(self, visible: bool) -> None:
        in_layout = self._programmer_column.indexOf(self.progport_pill) >= 0
        if visible and not in_layout:
            self._programmer_column.addWidget(self.progport_pill)
            self.progport_pill.setVisible(True)
        elif not visible and in_layout:
            self._programmer_column.removeWidget(self.progport_pill)
            self.progport_pill.setVisible(False)
        self.updateGeometry()

    def _handle_device_changed(self, device_id: str) -> None:
        from app.devices import device_by_id, device_has_serial

        dev = device_by_id(device_id)
        # Флажок ручного ввода — у всех STM32-устройств с серийниками (не у Laurel)
        self._set_extra_visible(device_has_serial(device_id))
        # Вторая пилюля порта — только у Алтей ПУ (--progport)
        self._set_progport_visible(bool(dev and dev.needs_progport))
        self.device_changed.emit(device_id)

    def sync_device_extra(self, device_id: str, manual_serial: bool) -> None:
        """Восстановление при старте: видимость флажка/порта ПУ + состояние флажка (без сигналов)."""
        from app.devices import device_by_id, device_has_serial

        dev = device_by_id(device_id)
        self._set_extra_visible(device_has_serial(device_id))
        self._set_progport_visible(bool(dev and dev.needs_progport))
        self.manual_serial_flag.sync_checked(manual_serial)

    def update_refresh_icon(self, color: QColor) -> None:
        self.refresh_btn.setIcon(glyph_icon("refresh", color, 30))
        self.settings_btn.setIcon(glyph_icon("gear", color, 28))
        self.stm32_btn.setIcon(glyph_icon("chip", color, 28))


class CenterArea(QWidget):
    """Центральная область: операторский баннер, START, отмена, ввод номера, логи."""

    start_clicked = Signal()
    cancel_clicked = Signal()
    serial_submitted = Signal(str)
    log_fullscreen_requested = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        # Основной layout — вертикальный, растягивается на всё пространство
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(28, 0, 28, 28)
        main_layout.setSpacing(0)
        self._main_layout = main_layout

        # Верхний stretch — растягивается для центрирования кнопки
        main_layout.addStretch(1)

        # Баннер — динамически добавляем/удаляем из layout (чтобы не занимал место когда скрыт)
        self.banner_frame = QFrame()
        self.banner_frame.setObjectName("OperatorBanner")
        self.banner_frame.setMaximumWidth(760)
        banner_layout = QVBoxLayout(self.banner_frame)
        banner_layout.setContentsMargins(18, 12, 18, 12)
        self.banner_label = QLabel("")
        self.banner_label.setWordWrap(True)
        self.banner_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.banner_label.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        banner_layout.addWidget(self.banner_label)
        self._banner_added = False  # флаг: добавлен ли баннер в layout

        # StartButton — по центру
        self.start_btn = StartButton()
        self.start_btn.setToolTip("Старт прошивки (Enter)")
        self.start_btn.clicked.connect(self.start_clicked.emit)
        btn_layout = QHBoxLayout()
        btn_layout.addStretch()
        btn_layout.addWidget(self.start_btn)
        btn_layout.addStretch()
        main_layout.addLayout(btn_layout)

        # Контейнер для элементов управления прошивкой (отмена + ввод серийника)
        # Всегда под START, не прыгает при показе/скрытии отдельных элементов
        self._flashing_actions = QWidget()
        self._flashing_actions.setObjectName("FlashingActions")
        flashing_layout = QVBoxLayout(self._flashing_actions)
        flashing_layout.setContentsMargins(0, 8, 0, 0)
        flashing_layout.setSpacing(8)
        main_layout.addWidget(self._flashing_actions)

        # Отмена прошивки (видна только во время работы)
        self.cancel_btn = QPushButton("Отменить прошивку")
        self.cancel_btn.setObjectName("DangerButton")
        self.cancel_btn.setToolTip("Отменить прошивку (Esc)")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.cancel_clicked.emit)
        self.cancel_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.cancel_btn.setVisible(False)
        flashing_layout.addWidget(self.cancel_btn)

        # Панель ввода серийного номера (показывается по приглашению загрузчика)
        serial_container = QWidget()
        serial_layout = QVBoxLayout(serial_container)
        serial_layout.setContentsMargins(0, 0, 0, 0)
        serial_layout.setSpacing(4)
        serial_row = QHBoxLayout()
        serial_row.setSpacing(10)
        serial_row.addStretch()
        serial_row.addWidget(QLabel("Серийный номер:"))
        self.serial_edit = QLineEdit()
        self.serial_edit.setFixedWidth(210)
        self.serial_edit.setPlaceholderText("Серийный номер")
        self.serial_edit.setToolTip("Введите серийный номер устройства и нажмите Enter или кнопку Отправить")
        serial_row.addWidget(self.serial_edit)
        send_btn = QPushButton("Отправить")
        send_btn.setObjectName("Primary")
        send_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        send_btn.clicked.connect(lambda: self.serial_submitted.emit(self.serial_edit.text()))
        serial_row.addWidget(send_btn)
        serial_row.addStretch()
        serial_layout.addLayout(serial_row)
        self.serial_hint = QLabel("")
        self.serial_hint.setObjectName("SerialHint")
        self.serial_hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        serial_layout.addWidget(self.serial_hint, alignment=Qt.AlignmentFlag.AlignCenter)
        self.serial_panel = serial_container
        self.serial_panel.setVisible(False)
        flashing_layout.addWidget(self.serial_panel)

        self.serial_edit.returnPressed.connect(
            lambda: self.serial_submitted.emit(self.serial_edit.text())
        )

        # Нижний stretch для центрирования кнопки по вертикали (ПОСЛЕ элементов прошивки)
        main_layout.addStretch(1)

        # Номер устройства справа от кнопки START (оверлей поверх прозрачного
        # поля виджета кнопки, чтобы центр круга не съезжал при показе).
        # Появляется сразу после ввода/чтения номера, висит после прошивки
        # и гаснет при следующем нажатии СТАРТ.
        self.serial_display = QWidget(self)
        self.serial_display.setObjectName("SerialDisplay")
        self.serial_display.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.MinimumExpanding)
        self.serial_display.setMinimumHeight(60)
        display_layout = QVBoxLayout(self.serial_display)
        display_layout.setContentsMargins(8, 6, 8, 6)
        display_layout.setSpacing(2)
        display_layout.setSizeConstraint(QVBoxLayout.SizeConstraint.SetMinimumSize)
        caption = QLabel("Номер устройства:")
        caption.setObjectName("SerialCaption")
        caption.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        display_layout.addWidget(caption)
        self.serial_value_label = QLabel("")
        self.serial_value_label.setObjectName("SerialValue")
        self.serial_value_label.setWordWrap(False)
        self.serial_value_label.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self.serial_value_label.setMinimumWidth(200)
        self.serial_value_label.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        display_layout.addWidget(self.serial_value_label)
        self.serial_display.setFixedWidth(280)
        self.serial_display.setVisible(False)

        # Стили для оверлейного виджета номера (не в layout, поэтому стили применяем явно)
        self._apply_serial_display_style()

        # Нижний отступ перед логами
        main_layout.addSpacing(24)

        # Логи + toggle СПРАВА
        log_container = QFrame()
        self.log_container = log_container
        log_container.setMaximumWidth(840)
        log_container.setMinimumWidth(600)
        log_layout = QHBoxLayout(log_container)
        self.log_layout = log_layout
        log_layout.setContentsMargins(0, 0, 0, 0)
        log_layout.setSpacing(8)

        self.log_panel = LogPanel()
        self.log_panel.fullscreen_requested.connect(self.log_fullscreen_requested.emit)
        log_layout.addWidget(self.log_panel, 1)

        # LogToggle — СРАВА от логов, по вертикали по центру
        self.log_toggle = QPushButton()
        self.log_toggle.setObjectName("LogToggle")
        self.log_toggle.setFixedSize(40, 40)
        self.log_toggle.setToolTip("Свернуть/развернуть логи")
        self.log_toggle.clicked.connect(self._toggle_logs)
        self.log_toggle.setCursor(Qt.CursorShape.PointingHandCursor)
        # Без фокуса: Space не должен случайно сворачивать/разворачивать логи
        self.log_toggle.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        toggle_wrapper = QVBoxLayout()
        toggle_wrapper.addStretch()
        toggle_wrapper.addWidget(self.log_toggle)
        toggle_wrapper.addStretch()
        log_layout.addLayout(toggle_wrapper)

        main_layout.addWidget(log_container, 3, Qt.AlignmentFlag.AlignHCenter)

        # Нижний stretch — чтобы START был выше логов, а не прижат к низу
        main_layout.addStretch(1)

    def _toggle_logs(self) -> None:
        expanded = not self.log_panel.is_expanded()
        self.log_panel.set_expanded(expanded)
        icon_name = "chevron-up" if expanded else "chevron-down"
        from app.ui.theme import palette_for
        from app.settings import load
        settings = load()
        pal = palette_for(settings.theme)
        self.log_toggle.setIcon(glyph_icon(icon_name, pal.neon, 18))

    def update_log_toggle_icon(self, color: QColor) -> None:
        icon_name = "chevron-up" if self.log_panel.is_expanded() else "chevron-down"
        self.log_toggle.setIcon(glyph_icon(icon_name, color, 18))

    def _show_banner(self, text: str, kind: str = "power") -> None:
        from app.ui.theme import palette_for
        from app.settings import load

        pal = palette_for(load().theme)
        self.banner_label.setText(text)
        if kind == "power":
            color, font_px = pal.danger, 18
        else:
            color, font_px = pal.neon, 15
        self.banner_frame.setStyleSheet(
            f"#OperatorBanner {{ background-color: {pal.bg_card}; "
            f"border: 2px solid {color}; border-radius: 14px; }} "
            f"#OperatorBanner QLabel {{ color: {color}; font-size: {font_px}px; font-weight: 700; }}"
        )
        # Добавляем баннер в layout перед кнопкой START (индекс 1 — после верхнего stretch)
        if not self._banner_added:
            self._main_layout.insertWidget(1, self.banner_frame)
            self._banner_added = True
        self.banner_frame.setVisible(True)
        self.banner_frame.updateGeometry()
        QApplication.processEvents()

    def _hide_banner(self) -> None:
        if self._banner_added:
            self._main_layout.removeWidget(self.banner_frame)
            self.banner_frame.setVisible(False)
            self._banner_added = False
            QApplication.processEvents()

    def show_operator_banner(self, text: str, kind: str = "power") -> None:
        from app.ui.theme import palette_for
        from app.settings import load

        pal = palette_for(load().theme)
        self.banner_label.setText(text)
        if kind == "power":
            color, font_px = pal.danger, 18
        else:
            color, font_px = pal.neon, 15
        self.banner_frame.setStyleSheet(
            f"#OperatorBanner {{ background-color: {pal.bg_card}; "
            f"border: 2px solid {color}; border-radius: 14px; }} "
            f"#OperatorBanner QLabel {{ color: {color}; font-size: {font_px}px; font-weight: 700; }}"
        )
        self._show_banner(text, kind)

    def hide_operator_banner(self) -> None:
        self._hide_banner()

    def _set_child_visible(self, widget: QWidget, visible: bool, alignment=None) -> None:
        """Показать/скрыть виджет (в новых контейнерах виджеты уже в layout)."""
        if widget.isVisible() != visible:
            widget.setVisible(visible)
            self._main_layout.invalidate()
            self.updateGeometry()

    def set_cancel_visible(self, visible: bool) -> None:
        self.cancel_btn.setVisible(visible)

    def show_serial_panel(self, hint: str, initial: str = "") -> None:
        self.serial_hint.setText(hint)
        self.serial_edit.setText(initial)
        self.serial_panel.setVisible(True)
        self.serial_edit.setFocus()
        self.serial_edit.selectAll()

    def hide_serial_panel(self) -> None:
        self.serial_panel.setVisible(False)
        self.serial_hint.setText("")

    def show_serial_display(self, number: str) -> None:
        self.serial_value_label.setText(number)
        self._apply_serial_display_style()
        self._position_serial_display()
        self.serial_display.show()
        self.serial_display.raise_()
        QTimer.singleShot(0, self._position_serial_display)

    def hide_serial_display(self) -> None:
        self.serial_display.hide()

    def _position_serial_display(self) -> None:
        height = self.serial_display.height() or 64
        # Справа от круга кнопки: центр виджета + радиус круга + зазор
        x = self.start_btn.x() + self.start_btn.width() // 2 + StartButton._BTN_RADIUS + 12
        y = self.start_btn.y() + (self.start_btn.height() - height) // 2
        self.serial_display.move(x, y)

    def apply_log_size(self, size: str) -> None:
        """Размер логов из настроек: none|small|standard|large."""
        self._log_size = size
        if size == "none":
            self.log_container.setVisible(False)
            return
        self.log_container.setVisible(True)
        # Центрирование контейнера логов
        self._main_layout.setAlignment(self.log_container, Qt.AlignmentFlag.AlignCenter)
        if size == "small":
            min_w, max_w, coll, exp = 480, 700, 40, 180
        elif size == "large":
            min_w, max_w, coll, exp = 760, 16777215, 56, 340
        else:
            min_w, max_w, coll, exp = 600, 840, 48, 260
        self.log_container.setMinimumWidth(min_w)
        self.log_container.setMaximumWidth(max_w)
        self.log_panel.set_size_heights(coll, exp)
        self.log_panel.set_expand_button_visible(size == "large")

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self._position_serial_display)

    def hide_serial_display(self) -> None:
        self.serial_display.hide()

    def _position_serial_display(self) -> None:
        height = self.serial_display.height() or 64
        # Справа от круга кнопки: центр виджета + радиус круга + зазор
        x = self.start_btn.x() + self.start_btn.width() // 2 + StartButton._BTN_RADIUS + 12
        y = self.start_btn.y() + (self.start_btn.height() - height) // 2
        self.serial_display.move(x, y)

    def _apply_serial_display_style(self) -> None:
        """Применить стили к оверлейному виджету номера (не в layout)."""
        from app.ui.theme import palette_for
        from app.settings import load
        pal = palette_for(load().theme)
        self.serial_display.setStyleSheet(
            f"#SerialDisplay {{"
            f"background-color: {pal.bg_card};"
            f"border: 2px solid {pal.neon};"
            f"border-radius: 10px;"
            f"}}"
        )
        # Шрифты задаём напрямую, так как stylesheet не каскадируется в оверлей
        caption = self.serial_display.layout().itemAt(0).widget()
        caption.setStyleSheet(f"color: {pal.text_muted};")
        caption.setFont(QFont("Segoe UI", 12, QFont.Weight.DemiBold))
        self.serial_value_label.setStyleSheet(f"color: {pal.neon};")
        self.serial_value_label.setFont(QFont("Segoe UI", 28, QFont.Weight.Black))
        # Принудительно обновить
        self.serial_display.style().unpolish(self.serial_display)
        self.serial_display.style().polish(self.serial_display)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        QTimer.singleShot(0, self._position_serial_display)


class MainWindow(QMainWindow):
    def __init__(self, license_info: Optional[object] = None) -> None:
        super().__init__()
        self._license_info = license_info
        self._settings = load()
        self._settings_dialog = None

        self.setWindowTitle(f"{APP_TITLE} {VERSION}")
        self.resize(1360, 840)
        self.setMinimumSize(1100, 700)

        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = Sidebar()
        self.sidebar.theme_changed.connect(self._on_theme_changed)
        main_layout.addWidget(self.sidebar)

        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.pill_row = PillRow()
        self.pill_row.device_changed.connect(self._on_device_changed)
        self.pill_row.programmer_changed.connect(self._on_programmer_changed)
        self.pill_row.programmer2_changed.connect(self._on_programmer2_changed)
        self.pill_row.manual_serial_changed.connect(self._on_manual_serial_changed)
        self.pill_row.settings_opened.connect(self._open_settings)
        self.pill_row.stm32_check_requested.connect(self._on_stm32_check)
        self.pill_row.refresh_ports.connect(self._refresh_ports)
        right_layout.addWidget(self.pill_row)

        self.center = CenterArea()
        self.center.start_clicked.connect(self._on_start)
        self.center.cancel_clicked.connect(self._on_cancel_flash)
        self.center.log_fullscreen_requested.connect(self._toggle_log_fullscreen)
        self.center.serial_submitted.connect(self._on_serial_submitted)
        self.center.serial_edit.textEdited.connect(self._on_serial_edited)
        right_layout.addWidget(self.center, 1)

        # Служба прошивки (Python 3 загрузчик подчинённым процессом)
        self._flasher = FlasherService(self)
        self._flasher.line_received.connect(self._on_flasher_line)
        self._flasher.progress_changed.connect(self.center.start_btn.set_progress)
        self._flasher.operator_action.connect(self._on_operator_action)
        self._flasher.serial_requested.connect(self._on_serial_requested)
        self._flasher.serial_assigned.connect(self._on_serial_assigned)
        self._flasher.finished.connect(self._on_flasher_finished)
        self._flasher.flash_log_saved.connect(self._on_flash_log_saved)

        # Служба Laurel (ESP32/UART через esptool): те же сигналы, что у FlasherService,
        # кроме операторских/серийных (у Laurel БД и номеров нет)
        self._laurel = LaurelService(self)
        self._laurel.line_received.connect(self._on_flasher_line)
        self._laurel.progress_changed.connect(self.center.start_btn.set_progress)
        self._laurel.finished.connect(self._on_flasher_finished)
        self._laurel.flash_log_saved.connect(self._on_flash_log_saved)
        self._serial_timer = QTimer(self)
        self._serial_timer.setSingleShot(True)
        self._serial_timer.timeout.connect(self._on_serial_grace_timeout)
        self._serial_suggestion: Optional[int] = None
        self._serial_auto = False
        self._serial_known: set[int] = set()
        self._serial_armed = False
        self._serial_worker = None
        self._log_was_expanded = True
        self._counter_value: Optional[int] = None
        self._auto_retry_count: int = 0
        self._dev_mode: bool = False
        self._dev_mode_step: int = 0
        self._dev_mode_timer: Optional[QTimer] = None
        self._dev_mode_serial_timer: Optional[QTimer] = None
        self._dev_mode_sequence: str = ""
        self._counter_worker = None
        self._counter_inc_worker = None
        self._counter_pending = 0
        self._stm32_worker = None
        self._chip_kind = "stm32"
        self._log_fullscreen = False
        self._fs_saved_expanded = True

        main_layout.addWidget(right, 1)

        self._restore_selections()
        # START остаётся серой и без пульса, пока _refresh_ports не подтвердит
        # сохранённый порт (иначе кнопка вспыхивает неоном при запуске)
        self.center.start_btn.setEnabled(False)
        self._apply_theme()
        self.sidebar.sync_theme_toggle(self._settings.theme == THEME_DARK)
        self.center.apply_log_size(self._settings.log_size)
        # Инициализация звуков
        set_sounds_enabled(self._settings.sounds_enabled)
        self._build_log_overlay()
        self._start_counter_fetch()
        self._log_startup()
        QTimer.singleShot(150, self._refresh_ports)

    def _restore_selections(self) -> None:
        from app.devices import DEVICES, device_by_id, list_serial_ports, format_port

        device_opts = [
            SelectOption(text=d.title, value=d.id)
            for d in DEVICES
        ]
        saved_device = self._settings.device_id if device_by_id(self._settings.device_id) else None
        self.pill_row.device_pill.set_options(device_opts, saved_device)
        # Флажок ручного номера: виден только для Алтей-01, состояние — из настроек
        self.pill_row.sync_device_extra(saved_device or "", self._settings.manual_serial)
        # Подсказка кнопки связи — по восстановленному устройству (сигнал changed при старте не приходит)
        restored_dev = device_by_id(saved_device) if saved_device else None
        self.pill_row.stm32_btn.setToolTip(
            "Проверить связь с ESP32" if restored_dev is not None and restored_dev.profile == "esp32"
            else "Проверить связь с STM32"
        )

        # Программатор: сразу выбираем тот, что выбран ранее (если он есть
        # в текущем списке портов), а не ждём отложенного обновления
        ports = list_serial_ports()
        if ports:
            port_opts = [SelectOption(text=format_port(p), value=p.port) for p in ports]
            saved_port = self._settings.programmer_port
            selected = saved_port if saved_port in [p.port for p in ports] else None
            self.pill_row.programmer_pill.set_options(port_opts, selected)
            saved2 = self._settings.programmer2_port
            selected2 = saved2 if saved2 in [p.port for p in ports] else None
            self.pill_row.progport_pill.set_options(port_opts, selected2)
        else:
            no_ports = [SelectOption(text="Нет доступных портов", value="", enabled=False)]
            self.pill_row.programmer_pill.set_options(no_ports)
            self.pill_row.progport_pill.set_options(no_ports)

    def _apply_theme(self) -> None:
        pal = palette_for(self._settings.theme)
        self.setStyleSheet(stylesheet(pal))

        self.sidebar.apply_theme()
        
        neon_color = QColor(pal.neon)
        self.pill_row.update_refresh_icon(neon_color)
        self.center.update_log_toggle_icon(neon_color)
        # Лог перерисовывается актуальной палитрой: старые строки не должны
        # оставаться светлыми на светлом фоне после смены темы
        self.center.log_panel.refresh_theme()

        if self.center.start_btn.property("working"):
            self.center.start_btn.setText("…")

    def _on_theme_changed(self, theme: str) -> None:
        self._settings.theme = theme
        save(self._settings)
        self._apply_theme()
        self.sidebar.sync_theme_toggle(theme == THEME_DARK)

    # ── Полноэкранный лог (режим large) ──────────────────────────────

    def _build_log_overlay(self) -> None:
        central = self.centralWidget()
        self._log_overlay = QFrame(central)
        self._log_overlay.setObjectName("LogFullscreen")
        layout = QVBoxLayout(self._log_overlay)
        layout.setContentsMargins(16, 14, 16, 16)
        layout.setSpacing(10)
        header = QHBoxLayout()
        caption = QLabel("Логи прошивки")
        caption.setFont(QFont("Segoe UI", 13, QFont.Weight.Bold))
        header.addWidget(caption)
        header.addStretch()
        close_btn = QPushButton("Закрыть")
        close_btn.setObjectName("Ghost")
        close_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self._toggle_log_fullscreen)
        header.addWidget(close_btn)
        layout.addLayout(header)
        self._log_overlay_layout = QVBoxLayout()
        self._log_overlay_layout.setContentsMargins(0, 0, 0, 0)
        layout.addLayout(self._log_overlay_layout, 1)
        self._log_overlay.setVisible(False)

    def _toggle_log_fullscreen(self) -> None:
        panel = self.center.log_panel
        if self._log_fullscreen:
            self._log_overlay_layout.removeWidget(panel)
            self.center.log_layout.insertWidget(0, panel)
            self.center.apply_log_size(self._settings.log_size)
            panel.set_expanded(self._fs_saved_expanded)
            self._log_overlay.hide()
            self._log_fullscreen = False
            return
        self._fs_saved_expanded = panel.is_expanded()
        self.center.log_layout.removeWidget(panel)
        self._log_overlay_layout.addWidget(panel, 1)
        panel.set_expanded(True)  # редактор виден в полноэкранном виде
        panel.setMinimumHeight(0)
        panel.setMaximumHeight(16777215)
        self._log_overlay.setGeometry(self.centralWidget().rect())
        self._log_overlay.show()
        self._log_overlay.raise_()
        self._log_fullscreen = True

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if getattr(self, "_log_overlay", None) is not None and self._log_overlay.isVisible():
            self._log_overlay.setGeometry(self.centralWidget().rect())

    # ── Счётчик прошитых плат (ячейка K5) ────────────────────────────

    def _start_counter_fetch(self) -> None:
        worker = _Worker(read_counter)
        self._counter_worker = worker
        worker.finished_ok.connect(self._on_counter_loaded)
        worker.failed.connect(lambda _msg: self.sidebar.set_counter(None))
        worker.start()

    def _on_counter_loaded(self, value) -> None:
        try:
            self._counter_value = int(value)
        except (TypeError, ValueError):
            self._counter_value = None
        self.sidebar.set_counter(self._counter_value)

    def _queue_counter_increment(self) -> None:
        self._counter_pending += 1
        if self._counter_inc_worker is not None and self._counter_inc_worker.isRunning():
            return
        amount = self._counter_pending
        self._counter_pending = 0
        worker = _Worker(increment_counter, amount)
        self._counter_inc_worker = worker
        worker.finished_ok.connect(self._on_counter_incremented)
        worker.failed.connect(self._on_counter_increment_failed)
        worker.start()

    def _on_counter_incremented(self, value) -> None:
        self._counter_inc_worker = None
        try:
            self._counter_value = int(value)
            self.sidebar.set_counter(self._counter_value)
        except (TypeError, ValueError):
            pass
        if self._counter_pending > 0:
            self._queue_counter_increment()

    def _on_counter_increment_failed(self, message: str) -> None:
        self._counter_inc_worker = None
        self._counter_pending = 0
        self.center.log_panel.log(
            f"Не удалось записать счётчик в таблицу: {message}", "warn"
        )

    # ── Проверка связи с STM32 ───────────────────────────────────────

    def _on_stm32_check(self) -> None:
        if self._stm32_worker is not None and self._stm32_worker.isRunning():
            return
        from app.devices import device_by_id

        device = device_by_id(self._settings.device_id)
        self.pill_row.stm32_btn.setEnabled(False)
        if device is not None and device.profile == "esp32":
            self._chip_kind = "esp32"
            self.center.log_panel.log("Проверка связи с ESP32…", "info")
            worker = _Worker(check_esp32, self._settings, self._settings.programmer_port)
        else:
            self._chip_kind = "stm32"
            self.center.log_panel.log("Проверка связи с STM32…", "info")
            worker = _Worker(check_stm32, self._settings, device.mcu_name if device else "")
        self._stm32_worker = worker
        worker.finished_ok.connect(self._on_stm32_checked)
        worker.failed.connect(self._on_stm32_check_failed)
        worker.start()

    def _on_stm32_checked(self, result) -> None:
        self.pill_row.stm32_btn.setEnabled(True)
        ok, message = result
        label = "ESP32" if self._chip_kind == "esp32" else "STM32"
        self.center.log_panel.log(
            f"{label}: {message}", "ok" if ok else "error"
        )

    def _on_stm32_check_failed(self, message: str) -> None:
        self.pill_row.stm32_btn.setEnabled(True)
        label = "ESP32" if self._chip_kind == "esp32" else "STM32"
        self.center.log_panel.log(f"Проверка связи ({label}) не выполнена: {message}", "error")

    def _open_settings(self) -> None:
        """Окно настроек: аккаунт cheblab. COM-порт не редактируем здесь —
        он берётся из пилюли программатора на главном экране.
        Окно немодальное: клик вне его закрывает без сохранения."""
        if self._settings_dialog is not None and self._settings_dialog.isVisible():
            self._settings_dialog.raise_()
            self._settings_dialog.activateWindow()
            return
        dialog = SettingsDialog(self._settings, self._settings.programmer_port, self)
        self._settings_dialog = dialog
        dialog.finished.connect(self._on_settings_finished)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

    def _on_settings_finished(self, result: int) -> None:
        dialog = self._settings_dialog
        self._settings_dialog = None
        if dialog is None:
            return
        # Accepted == 1 (QDialog.DialogCode.Accepted); клик вне окна = Rejected
        if result == 1:
            self._settings.cheblab_user = dialog.cheblab_user
            self._settings.cheblab_password = dialog.cheblab_password
            self._settings.log_size = dialog.log_size
            self._settings.auto_retry = dialog.auto_retry
            self._settings.sounds_enabled = dialog.sounds_enabled
            self._settings.stm32_cli_path = dialog.stm32_cli_path
            self._settings.laurel_baud = dialog.laurel_baud
            # Dev-режим можно только выключить из настроек
            if not dialog.dev_mode and self._dev_mode:
                self._toggle_dev_mode()
            save(self._settings)
            self.center.apply_log_size(self._settings.log_size)
            from app.sound import set_sounds_enabled
            set_sounds_enabled(self._settings.sounds_enabled)
            self.center.log_panel.log("Настройки cheblab сохранены", "ok")

    def _on_manual_serial_changed(self, checked: bool) -> None:
        self._settings.manual_serial = checked
        save(self._settings)
        self.center.log_panel.log(
            f"Ручной ввод серийного номера: {'вкл' if checked else 'выкл'}", "info"
        )

    def _on_programmer2_changed(self, port: str) -> None:
        self._settings.programmer2_port = port
        save(self._settings)
        if port:
            self.center.log_panel.log(f"Порт прошивки: {port}", "ok")

    def _on_device_changed(self, device_id: str) -> None:
        from app.devices import device_has_serial

        self._settings.device_id = device_id
        save(self._settings)
        if not device_has_serial(device_id):
            # Номер устройства справа от СТАРТ — только у STM32-устройств с серийниками
            self.center.hide_serial_display()
        from app.devices import device_by_id
        dev = device_by_id(device_id)
        if dev:
            self.center.log_panel.log(f"Устройство: {dev.title}", "ok")
            self.pill_row.stm32_btn.setToolTip(
                "Проверить связь с ESP32" if dev.profile == "esp32"
                else "Проверить связь с STM32"
            )
        self._update_start_enabled()

    def _on_programmer_changed(self, port: str) -> None:
        self._settings.programmer_port = port
        save(self._settings)
        if port:
            self.center.log_panel.log(f"Программатор: {port}", "ok")
        self._update_start_enabled()

    def _update_start_enabled(self) -> None:
        has_device = bool(self._settings.device_id)
        has_port = bool(self._settings.programmer_port)
        enabled = has_device and has_port
        self.center.start_btn.setEnabled(enabled)
        if enabled:
            # Фокус на START: Space запускает так же, как клик мышью
            self.center.start_btn.setFocus()

    def _refresh_ports(self) -> None:
        from app.devices import list_serial_ports, format_port

        current = self._settings.programmer_port
        ports = list_serial_ports()

        auto_selected = None
        if not ports:
            opts = [SelectOption(text="Нет доступных портов", value="", enabled=False)]
            self.center.log_panel.log("COM-порты не найдены", "warn")
        else:
            opts = [
                SelectOption(text=format_port(p), value=p.port, description="")
                for p in ports
            ]
            self.center.log_panel.log(f"Найдено портов: {len(ports)}", "info")
            # Автоподстановка: ровно один порт и сохранённого среди них нет
            if current not in [p.port for p in ports] and len(ports) == 1:
                auto_selected = ports[0].port
                self._settings.programmer_port = auto_selected
                save(self._settings)
                self.center.log_panel.log(
                    f"Автоматически выбран единственный порт: {auto_selected}", "info"
                )

        selected = auto_selected or (current if current in [p.port for p in ports] else None)
        self.pill_row.programmer_pill.set_options(opts, selected)
        # Вторая пилюля (ПУ): тот же список, выбор — сохранённый второй порт
        saved2 = self._settings.programmer2_port
        self.pill_row.progport_pill.set_options(
            opts, saved2 if saved2 in [p.port for p in ports] else None
        )

        if not auto_selected and current and current not in [p.port for p in ports]:
            self._settings.programmer_port = ""
            save(self._settings)
            self.center.log_panel.log(f"Порт {current} отключён", "warn")

        # Доступность START пересчитываем всегда по итогу обновления списка:
        # на старте это первый момент, когда кнопка может загореться неоном
        self._update_start_enabled()
        self._animate_refresh()

    def _animate_refresh(self) -> None:
        from app.ui.theme import palette_for
        pal = palette_for(self._settings.theme)

        self.pill_row.refresh_btn.setIcon(glyph_icon("refresh", pal.neon_glow, 30))
        QTimer.singleShot(150, lambda: self.pill_row.refresh_btn.setIcon(glyph_icon("refresh", pal.neon, 30)))

    def _on_start(self) -> None:
        # Ручной старт сбрасывает счётчик авто-попыток
        self._auto_retry_count = 0
        if self._flasher.is_running or self._laurel.is_running:
            return
        # Новое нажатие СТАРТ гасит висящий номер предыдущей прошивки
        self.center.hide_serial_display()
        from app.devices import device_by_id

        device = device_by_id(self._settings.device_id)
        port = self._settings.programmer_port

        # Режим разработчика: мок-прошивка без железа (полная имитация)
        if self._dev_mode:
            self.center.start_btn.set_working(True, duration_ms=None)
            self._set_flashing_ui(True)
            self.center.log_panel.log("РЕЖИМ РАЗРАБОТЧИКА: мок-прошивка запущена", "info")
            self.center.log_panel.log(f"Устройство: {device.title if device else 'N/A'}", "info")
            self.center.log_panel.log("Порт: не требуется (мок)", "info")
            
            # Имитация полного цикла прошивки
            self._dev_mode_step = 0
            self._dev_mode_timer = QTimer(self)
            self._dev_mode_timer.setSingleShot(True)
            self._dev_mode_timer.timeout.connect(self._dev_mode_next_step)
            self._dev_mode_next_step()
            return

        if device is None or not device.profile:
            self.center.log_panel.log("Профиль прошивки для выбранного устройства не задан", "error")
            return

        if device.profile == "esp32":
            # Laurel BW (ESP32/UART): свой запуск через esptool, без БД и серийников
            errors = preflight_laurel(self._settings, port)
            if errors:
                for err in errors:
                    self.center.log_panel.log(err, "error")
                return
            self.center.start_btn.set_working(True, duration_ms=None)
            self._set_flashing_ui(True)
            self.center.log_panel.log("Запуск прошивки…", "info")
            self.center.log_panel.log(f"Устройство: {device.title}", "info")
            self.center.log_panel.log(f"Порт: {port}", "info")
            self._laurel.start(settings=self._settings, port=port)
            return

        if device.needs_progport and not self._settings.programmer2_port:
            self.center.log_panel.log("Не выбран порт прошивки (Алтей ПУ)", "error")
            return

        errors = flasher_preflight(self._settings, port)
        if errors:
            for err in errors:
                self.center.log_panel.log(err, "error")
            return

        self.center.start_btn.set_working(True, duration_ms=None)
        self._set_flashing_ui(True)
        self.center.log_panel.log("Запуск прошивки…", "info")
        self.center.log_panel.log(f"Устройство: {device.title}", "info")
        self.center.log_panel.log(f"Программатор: {port}", "info")

        self._flasher.start(
            settings=self._settings, port=port, profile=device.profile,
            progport=self._settings.programmer2_port if device.needs_progport else "",
        )

    def _set_flashing_ui(self, running: bool) -> None:
        """Блокировки на время прошивки + сворачивание логов под баннеры."""
        for widget in (
            self.pill_row.device_pill,
            self.pill_row.programmer_pill,
            self.pill_row.progport_pill,
            self.pill_row.refresh_btn,
            self.pill_row.settings_btn,
            self.pill_row.stm32_btn,
            self.pill_row.manual_serial_flag,
            # Кнопка сворачивания логов остаётся доступной и во время прошивки
            # (у неё NoFocus, пробелом она не срабатывает)
        ):
            widget.setEnabled(not running)
        self.center.set_cancel_visible(running)
        if running:
            self._log_was_expanded = self.center.log_panel.is_expanded()
            self.center.log_panel.set_expanded(False)
        else:
            self.center.hide_operator_banner()
            self.center.hide_serial_panel()
            self._serial_timer.stop()
            if self._log_was_expanded:
                self.center.log_panel.set_expanded(True)

    def _dev_mode_next_step(self) -> None:
        """Имитация полного цикла прошивки в dev-режиме."""
        if not self._dev_mode:
            return
        steps = [
            # (delay_ms, log_message, level, action)
            (800, "Проверка ST-Link: OK (мок)", "ok", None),
            (800, "Проверка соединения с Google Диск: OK (мок)", "ok", None),
            (1000, "Очистка памяти чипа: 100% (мок)", "ok", None),
            (1000, "Прошивка загрузчика: 100% (мок)", "ok", None),
            (800, "Запуск загрузчика: OK (мок)", "ok", None),
            (1500, None, None, "power"),  # power banner
            (2000, None, None, "serial_prompt"),  # serial input
            (1500, "Получение файла prod_info от сервера: OK (мок)", "ok", None),
            (1000, "Получение файла dev_info: OK (мок)", "ok", None),
            (1000, "Передача ключей key_grpx: OK (мок)", "ok", None),
            (2000, "Передача в устройство файла стартовой прошивки: 100% (мок)", "ok", None),
            (800, "Проверка отклика загрузчика: OK (мок)", "ok", None),
            (500, "Устройство готово (мок, dev-режим)", "ok", "finish"),
        ]
        
        if self._dev_mode_step >= len(steps):
            return
            
        delay, message, level, action = steps[self._dev_mode_step]
        self._dev_mode_step += 1
        
        if message:
            self.center.log_panel.log(message, level)
            # Обновить прогресс START кнопки
            progress = self._dev_mode_step / len(steps)
            self.center.start_btn.set_progress(progress)
        
        if action == "power":
            self.center.show_operator_banner(
                "Отключите ST-Link и перезапустите питание устройства", kind="power"
            )
            self.center.start_btn.set_power_alert(True)
            self.center.start_btn.set_waiting(True)
            # Звуковой алерт для перезапуска питания (и в dev-режиме)
            play_power_alert()
        elif action == "serial_prompt":
            self.center.hide_operator_banner()
            self.center.start_btn.set_power_alert(False)
            self.center.start_btn.set_waiting(False)
            # Показать панель ввода серийного номера с дефолтом 77777
            self.center.show_serial_panel(
                "Введите серийный номер (Enter для 77777)", "77777"
            )
            # Авто-подтверждение через 1.5 сек (используем обычный QTimer, чтобы можно было отменить)
            self._dev_mode_serial_timer = QTimer(self)
            self._dev_mode_serial_timer.setSingleShot(True)
            self._dev_mode_serial_timer.timeout.connect(lambda: self._dev_mode_submit_serial("77777"))
            self._dev_mode_serial_timer.start(1500)
            # НЕ продвигаем шаг — ждём ввода/авто, _dev_mode_submit_serial вызовет _dev_mode_next_step
            return
        elif action == "finish":
            self._on_flasher_finished(True, "Устройство готово (мок, dev-режим)")
            return
        
        # Следующий шаг
        if self._dev_mode_step < len(steps):
            next_delay = steps[self._dev_mode_step][0]
            self._dev_mode_timer.start(next_delay)

    def _dev_mode_submit_serial(self, number: str) -> None:
        """Обработать ввод серийного номера в dev-режиме."""
        if not self._dev_mode:
            return
        # Остановить таймер авто-подтверждения, если ещё не сработал
        if self._dev_mode_serial_timer is not None:
            self._dev_mode_serial_timer.stop()
            self._dev_mode_serial_timer = None
        
        self.center.hide_serial_panel()
        self.center.log_panel.log(f"Серийный номер принят: {number}", "ok")
        # Показать номер справа от START
        self.center.show_serial_display(number)
        # Продолжить следующий шаг
        self._dev_mode_next_step()

    def _on_cancel_flash(self) -> None:
        if self._flasher.is_running:
            self.center.log_panel.log("Отмена прошивки оператором…", "warn")
            self._flasher.cancel()
        elif self._laurel.is_running:
            self.center.log_panel.log("Отмена прошивки оператором…", "warn")
            self._laurel.cancel()
        # Dev-режим: остановить таймеры и сбросить состояние
        elif self._dev_mode:
            if self._dev_mode_timer is not None:
                self._dev_mode_timer.stop()
                self._dev_mode_timer = None
            if self._dev_mode_serial_timer is not None:
                self._dev_mode_serial_timer.stop()
                self._dev_mode_serial_timer = None
            self._dev_mode_step = 0
            self.center.log_panel.log("Отмена прошивки (мок)", "warn")
            self._set_flashing_ui(False)
            self._update_start_enabled()
            self.center.start_btn.set_power_alert(False)
            self.center.start_btn.set_waiting(False)
            self.center.hide_operator_banner()
            self.center.hide_serial_panel()
            self.center.hide_serial_display()

    def _toggle_dev_mode(self) -> None:
        """Переключить режим разработчика (мок-прошивка без железа)."""
        self._dev_mode = not self._dev_mode
        if self._dev_mode:
            self._apply_dev_mode_style()
            self.center.log_panel.log("РЕЖИМ РАЗРАБОТЧИКА: ВКЛЮЧЁН (Ctrl+335 с нумпада)", "warn")
            self.center.log_panel.log("Кнопки золотые — прошивка работает без STM32 и устройства", "info")
        else:
            # Остановить таймеры если были запущены
            if self._dev_mode_timer is not None:
                self._dev_mode_timer.stop()
                self._dev_mode_timer = None
            if self._dev_mode_serial_timer is not None:
                self._dev_mode_serial_timer.stop()
                self._dev_mode_serial_timer = None
            self._dev_mode_step = 0
            self._apply_normal_style()
            self.center.log_panel.log("РЕЖИМ РАЗРАБОТЧИКА: ВЫКЛЮЧЁН", "warn")
            self.center.log_panel.log("Обычный режим работы восстановлен", "info")

    def _apply_dev_mode_style(self) -> None:
        """Применить золотые стили для режима разработчика."""
        gold = "#FFD700"
        gold_hover = "#FFC107"
        gold_pressed = "#E6B800"
        # START кнопка
        self.center.start_btn.setStyleSheet(f"""
            QPushButton#StartButton {{
                background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                    stop:0 {gold}, stop:1 #B8860B);
                border: 4px solid {gold_hover};
                border-radius: 170px;
                color: #1a1a1a;
            }}
            QPushButton#StartButton:hover {{
                background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                    stop:0 {gold_hover}, stop:1 #FFD700);
                border: 4px solid {gold};
            }}
            QPushButton#StartButton:pressed {{
                background: qradialgradient(cx:0.5, cy:0.5, radius:0.5, fx:0.5, fy:0.5,
                    stop:0 {gold_pressed}, stop:1 #B8860B);
                border: 4px solid {gold_hover};
            }}
        """)
        # Остальные Primary кнопки
        primary_style = f"""
            QPushButton#Primary {{
                background-color: {gold};
                color: #1a1a1a;
                border: none;
                border-radius: 8px;
                padding: 8px 16px;
                font-weight: 700;
            }}
            QPushButton#Primary:hover {{
                background-color: {gold_hover};
            }}
            QPushButton#Primary:pressed {{
                background-color: {gold_pressed};
            }}
            QPushButton#Primary:disabled {{
                background-color: #555;
                color: #888;
            }}
        """
        for btn in self.findChildren(QPushButton):
            if btn.objectName() == "Primary":
                btn.setStyleSheet(primary_style)
        # Ghost кнопки тоже слегка золотистые
        ghost_style = f"""
            QPushButton#Ghost {{
                background-color: transparent;
                color: {gold};
                border: 1px solid {gold};
                border-radius: 8px;
                padding: 8px 16px;
                font-weight: 600;
            }}
            QPushButton#Ghost:hover {{
                background-color: rgba(255, 215, 0, 0.15);
            }}
        """
        for btn in self.findChildren(QPushButton):
            if btn.objectName() == "Ghost":
                btn.setStyleSheet(ghost_style)
        # DangerButton (красные) тоже в золотые для единообразия
        danger_style = f"""
            QPushButton#DangerButton {{
                background-color: {gold};
                color: #1a1a1a;
                border: none;
                border-radius: 8px;
                padding: 8px 16px;
                font-weight: 700;
            }}
            QPushButton#DangerButton:hover {{
                background-color: {gold_hover};
            }}
            QPushButton#DangerButton:pressed {{
                background-color: {gold_pressed};
            }}
        """
        for btn in self.findChildren(QPushButton):
            if btn.objectName() == "DangerButton":
                btn.setStyleSheet(danger_style)

    def _apply_normal_style(self) -> None:
        """Вернуть нормальные стили (переприменить тему)."""
        # Сбросить inline stylesheets у всех кнопок
        for btn in self.findChildren(QPushButton):
            btn.setStyleSheet("")
        self._apply_theme()

    def _on_flash_log_saved(self, path: str) -> None:
        self.center.log_panel.log(f"Лог прошивки сохранён: {path}", "info")

    def _on_flasher_line(self, text: str, level: str) -> None:
        if text.strip():
            self.center.log_panel.log(text, level)

    def _on_operator_action(self, kind: str) -> None:
        if kind == "power":
            self.center.show_operator_banner(
                "Отключите ST-Link и перезапустите питание устройства", kind="power"
            )
            self.center.start_btn.set_power_alert(True)
            self.center.start_btn.set_waiting(True)
            # Звуковой алерт для перезапуска питания
            play_power_alert()
        elif kind == "rsa":
            self.center.show_operator_banner(
                "Устройство генерирует ключи RSA. Не отключайте питание "
                "(может занять до 8 минут)",
                kind="rsa",
            )
            self.center.start_btn.set_power_alert(False)
            self.center.start_btn.set_waiting(True)
        else:
            self.center.hide_operator_banner()
            self.center.start_btn.set_power_alert(False)
            self.center.start_btn.set_waiting(False)

    def _on_serial_assigned(self, number: str) -> None:
        # Номер справа от СТАРТ показываем только у STM32-устройств с серийниками
        from app.devices import device_has_serial

        if device_has_serial(self._settings.device_id):
            self.center.show_serial_display(number)

    # ── Серийный номер: автоматика + ручной ввод ─────────────────────

    def _on_serial_requested(self, script_last: int, _script_max: int) -> None:
        if not self._flasher.is_running:
            return  # постфактумный сигнал после завершения — панель не показываем
        from app.devices import device_by_id

        self._serial_suggestion = None
        self._serial_auto = False
        self._serial_armed = False
        self._serial_known = set()
        self._serial_timer.stop()

        device = device_by_id(self._settings.device_id)
        if self._settings.manual_serial or device is None:
            self.center.show_serial_panel("Ручной ввод серийного номера", "")
            return

        self.center.show_serial_panel("Получение статистики с cheblab…", "")

        def job():
            from app.serial_numbers import fetch_recent, suggest_next

            records = fetch_recent(
                self._settings.cheblab_user,
                self._settings.cheblab_password,
                device.srv_name,
                want=10,
            )
            suggestion, auto, reason = suggest_next(
                records, script_last if script_last >= 0 else None
            )
            return suggestion, auto, reason, {r.serial for r in records}

        worker = _Worker(job)
        self._serial_worker = worker
        worker.finished_ok.connect(self._on_serial_suggestion)
        worker.failed.connect(self._on_serial_fetch_failed)
        worker.start()

    def _on_serial_suggestion(self, result) -> None:
        if not self._flasher.is_running:
            return  # прошивка уже завершена, показывать панель поздно
        suggestion, auto, reason, known = result
        self._serial_suggestion = suggestion
        self._serial_auto = auto
        self._serial_known = set(known)
        initial = str(suggestion) if suggestion is not None else ""
        if auto and suggestion is not None:
            self.center.show_serial_panel(
                f"Автоматически: {suggestion}. {reason}. "
                "Отправка через несколько секунд — можно поправить вручную.",
                initial,
            )
            self._serial_timer.start(5000)
        elif suggestion is not None:
            self.center.show_serial_panel(
                f"Подсказка: {suggestion} ({reason}). Проверьте и нажмите «Отправить».",
                initial,
            )
        else:
            self.center.show_serial_panel(
                f"Статистика получена. {reason}. Введите номер вручную.",
                "",
            )

    def _on_serial_fetch_failed(self, message: str) -> None:
        if not self._flasher.is_running:
            return
        self.center.show_serial_panel(
            f"Не удалось получить статистику с cheblab ({message}). "
            "Введите серийный номер вручную.",
            "",
        )

    def _on_serial_edited(self, _text: str) -> None:
        # Ручная правка отменяет автоотправку и сбрасывает подтверждение
        self._serial_timer.stop()
        self._serial_armed = False

    def _on_serial_grace_timeout(self) -> None:
        current = self.center.serial_edit.text().strip()
        if self._serial_auto and current and current == str(self._serial_suggestion):
            self._send_serial(current)

    def _on_serial_submitted(self, text: str) -> None:
        # В dev-режиме просто принимаем любой номер и продолжаем
        if self._dev_mode:
            self._dev_mode_submit_serial(text.strip())
            return
            
        value = text.strip()
        if not value.isdigit():
            self.center.set_serial_hint("Номер должен состоять только из цифр")
            self._serial_armed = False
            return
        number = int(value)
        if number in self._serial_known:
            self.center.set_serial_hint(f"Номер {number} уже выдан другому устройству")
            self._serial_armed = False
            return
        expected = self._serial_suggestion
        if expected is not None and number != expected and not self._serial_armed:
            self._serial_armed = True
            hint_extra = ""
            if value == f"{expected}0":
                hint_extra = " Похоже на лишний ноль."
            self.center.set_serial_hint(
                f"Номер {number} — не следующий по порядку (ожидается {expected}).{hint_extra} "
                "Нажмите «Отправить» ещё раз для подтверждения."
            )
            return
        self._send_serial(value)

    def _send_serial(self, value: str) -> None:
        self._serial_timer.stop()
        self.center.hide_serial_panel()
        if self._flasher.write_serial(value):
            self.center.log_panel.log(f"Серийный номер: {value}", "ok")
            from app.devices import device_has_serial

            if device_has_serial(self._settings.device_id):
                self.center.show_serial_display(value)

    # ── Финал ─────────────────────────────────────────────────────────

    def _on_flasher_finished(self, success: bool, message: str) -> None:
        # Остановить dev-таймеры если были
        if self._dev_mode_timer is not None:
            self._dev_mode_timer.stop()
            self._dev_mode_timer = None
        if self._dev_mode_serial_timer is not None:
            self._dev_mode_serial_timer.stop()
            self._dev_mode_serial_timer = None
        self._dev_mode_step = 0
        
        self.center.start_btn.set_power_alert(False)
        self.center.start_btn.set_working(False)
        self._set_flashing_ui(False)
        self._update_start_enabled()
        if success:
            self.center.log_panel.log("Устройство готово", "ok")
            # Поднять окно поверх всех остальных при успешной прошивке
            self.raise_()
            self.activateWindow()
            self._auto_retry_count = 0
            # Счётчик: сразу прибавляем на экране и пишем +1 в K5 таблицы
            if self._counter_value is not None:
                self._counter_value += 1
                self.sidebar.set_counter(self._counter_value)
            self._queue_counter_increment()
        else:
            level = "warn" if "отмен" in message.casefold() else "error"
            self.center.log_panel.log(f"Прошивка не выполнена: {message}", level)
            # Авто-попытки: если включен режим авто-попыток и не отмена — рестарт с задержкой
            if self._settings.auto_retry and "отмен" not in message.casefold():
                self._auto_retry_count += 1
                self.center.log_panel.log(f"Авто-попытка #{self._auto_retry_count}: перезапуск через 2 сек…", "info")
                # Небольшая задержка, чтобы процесс точно завершился и UI обновился
                QTimer.singleShot(2000, self._on_start)
            else:
                self._auto_retry_count = 0

    def _log_startup(self) -> None:
        # Проверка лицензии — скрытная: в лог она ничего не пишет (требование заказчика)
        self.center.log_panel.log(f"{APP_TITLE} {VERSION} запущен", "info")

    def closeEvent(self, event: QCloseEvent) -> None:
        if self._flasher.is_running or self._laurel.is_running:
            from PySide6.QtWidgets import QMessageBox
            reply = QMessageBox.question(
                self,
                "Прошивка в процессе",
                "Прошивка в процессе. Вы уверены, что хотите выйти?\nПроцесс будет прерван.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply == QMessageBox.StandardButton.No:
                event.ignore()
                return
            if self._flasher.is_running:
                self._flasher.cancel()
            if self._laurel.is_running:
                self._laurel.cancel()
        self._settings.window_geometry = self.saveGeometry()
        self._settings.window_state = self.saveState()
        self._settings.logs_expanded = self.center.log_panel.is_expanded()
        save(self._settings)
        super().closeEvent(event)

    def keyPressEvent(self, event) -> None:
        # Режим разработчика: Ctrl + "335" с нумпада
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
            numpad_keys = {
                Qt.Key.Key_0: "0", Qt.Key.Key_1: "1", Qt.Key.Key_2: "2",
                Qt.Key.Key_3: "3", Qt.Key.Key_4: "4", Qt.Key.Key_5: "5",
                Qt.Key.Key_6: "6", Qt.Key.Key_7: "7", Qt.Key.Key_8: "8",
                Qt.Key.Key_9: "9",
            }
            if event.key() in numpad_keys:
                self._dev_mode_sequence += numpad_keys[event.key()]
                if self._dev_mode_sequence.endswith("335"):
                    self._toggle_dev_mode()
                    self._dev_mode_sequence = ""
                elif len(self._dev_mode_sequence) > 10:
                    self._dev_mode_sequence = self._dev_mode_sequence[-10:]
                return

        if event.key() == Qt.Key.Key_Escape:
            if self._flasher.is_running or self._laurel.is_running:
                self._on_cancel_flash()
            else:
                self.close()
        elif event.key() == Qt.Key.Key_Return or event.key() == Qt.Key.Key_Enter:
            if not (self._flasher.is_running or self._laurel.is_running):
                self._on_start()
        elif event.key() == Qt.Key.Key_F5:
            self._refresh_ports()
        elif event.modifiers() == Qt.KeyboardModifier.ControlModifier and event.key() == Qt.Key.Key_L:
            self.center.log_panel.set_expanded(not self.center.log_panel.is_expanded())
        else:
            super().keyPressEvent(event)

    def showEvent(self, event: QShowEvent) -> None:
        if self._settings.window_geometry:
            self.restoreGeometry(self._settings.window_geometry)
        if self._settings.window_state:
            self.restoreState(self._settings.window_state)
        self.center.log_panel.set_expanded(self._settings.logs_expanded)
        super().showEvent(event)


__all__ = ["MainWindow"]