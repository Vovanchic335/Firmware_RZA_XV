from __future__ import annotations

"""Диалоги приложения.

SettingsDialog — настройки аккаунта cheblab (раньше эти данные жили в батнике).
BaseDialog/GateDialog/UpdateDialog — окна защиты и обновления из Stat-STP-XV
(перенесены без изменения логики; щит теперь без цвета/буквы — как на главном окне).
"""

from typing import Optional

from PySide6.QtCore import QUrl, Qt, QEvent, QThread, Signal
from PySide6.QtGui import QDesktopServices, QFont, QGuiApplication
from PySide6.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QPushButton, QVBoxLayout, QWidget, QScrollArea,
)

from app import updater
from app.license import LicenseInfo, LicenseStatus
from app.settings import Settings
from app.ui import theme
from app.ui.theme import palette_for, stylesheet
from app.ui.widgets import shield_pixmap
from app.version import APP_TITLE, VERSION


class SettingsDialog(QDialog):
    """Окно настроек: аккаунт доступа к cheblab (логин/пароль).

    Значения предзаполняются из настроек и сохраняются вызывающим кодом
    при Accepted (см. cheblab_user / cheblab_password). COM-порт здесь не
    редактируется: он берётся из выбора программатора на главном экране.

    Окно модельное (немодальное): клик в любом месте вне окна закрывает его
    без сохранения (как «Отмена») — см. eventFilter.
    """

    def __init__(self, settings: Settings, current_port: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Настройки")
        self.setModal(False)
        self.setFixedWidth(480)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        # Тема диалога — актуальная палитра на момент открытия
        self.setStyleSheet(stylesheet(palette_for(settings.theme)))

        self.cheblab_user = settings.cheblab_user
        self.cheblab_password = settings.cheblab_password
        self.log_size = settings.log_size
        self.auto_retry = settings.auto_retry
        self.sounds_enabled = settings.sounds_enabled
        self.dev_mode = settings.dev_mode
        self.stm32_cli_path = settings.stm32_cli_path
        self.laurel_baud = int(getattr(settings, "laurel_baud", 115200) or 115200)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(14)

        title = QLabel("Настройки")
        title.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        layout.addWidget(title)

        section = QLabel("Аккаунт доступа к cheblab")
        section.setFont(QFont("Segoe UI", 11, QFont.Weight.DemiBold))
        layout.addWidget(section)

        pal = palette_for(settings.theme)

        # Логин
        login_row = QHBoxLayout()
        login_label = QLabel("Логин:")
        login_label.setFixedWidth(70)
        login_row.addWidget(login_label)
        self._user_edit = QLineEdit(settings.cheblab_user)
        self._user_edit.setPlaceholderText("Логин")
        login_row.addWidget(self._user_edit, 1)
        layout.addLayout(login_row)

        # Пароль + показать/скрыть
        password_row = QHBoxLayout()
        password_label = QLabel("Пароль:")
        password_label.setFixedWidth(70)
        password_row.addWidget(password_label)
        self._password_edit = QLineEdit(settings.cheblab_password)
        self._password_edit.setPlaceholderText("Пароль")
        self._password_edit.setEchoMode(QLineEdit.EchoMode.Password)
        password_row.addWidget(self._password_edit, 1)
        self._toggle_password_btn = QPushButton("Показать")
        self._toggle_password_btn.setObjectName("Ghost")
        self._toggle_password_btn.setFixedWidth(92)
        self._toggle_password_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._toggle_password_btn.clicked.connect(self._toggle_password_visibility)
        password_row.addWidget(self._toggle_password_btn)
        layout.addLayout(password_row)

        # Подсказка про источник COM-порта (редактируется на главном экране)
        port_text = current_port if current_port else "не выбран"
        port_hint = QLabel(f"COM-порт: {port_text} (выбирается на главном экране)")
        port_hint.setFont(QFont("Segoe UI", 10))
        port_hint.setStyleSheet(f"color: {pal.text_muted};")
        layout.addWidget(port_hint)

        # Размер логов на главном экране
        logsize_row = QHBoxLayout()
        logsize_label = QLabel("Логи:")
        logsize_label.setFixedWidth(70)
        logsize_row.addWidget(logsize_label)
        self._logsize_combo = QComboBox()
        self._logsize_combo.addItem("Без логов", "none")
        self._logsize_combo.addItem("Маленький", "small")
        self._logsize_combo.addItem("Стандарт", "standard")
        self._logsize_combo.addItem("Большое", "large")
        idx = self._logsize_combo.findData(settings.log_size)
        self._logsize_combo.setCurrentIndex(idx if idx >= 0 else 2)
        logsize_row.addWidget(self._logsize_combo, 1)
        layout.addLayout(logsize_row)

        # Режим авто-попыток
        autoretry_row = QHBoxLayout()
        autoretry_label = QLabel("Режим авто-попыток:")
        autoretry_label.setFixedWidth(70)
        autoretry_row.addWidget(autoretry_label)
        self._autoretry_check = QCheckBox("Автоматически перезапускать прошивку при любой ошибке до успеха")
        self._autoretry_check.setChecked(settings.auto_retry)
        autoretry_row.addWidget(self._autoretry_check)
        autoretry_row.addStretch()
        layout.addLayout(autoretry_row)

        # Звуковые уведомления
        sounds_row = QHBoxLayout()
        sounds_label = QLabel("Звуки:")
        sounds_label.setFixedWidth(70)
        sounds_row.addWidget(sounds_label)
        self._sounds_check = QCheckBox("Включить звуковые уведомления (перезапуск питания, ошибки)")
        self._sounds_check.setChecked(settings.sounds_enabled)
        sounds_row.addWidget(self._sounds_check)
        sounds_row.addStretch()
        layout.addLayout(sounds_row)

        # Путь к STM32CubeProgrammer CLI
        stm32cli_row = QHBoxLayout()
        stm32cli_label = QLabel("STM32 CLI:")
        stm32cli_label.setFixedWidth(70)
        stm32cli_row.addWidget(stm32cli_label)
        self._stm32cli_edit = QLineEdit(settings.stm32_cli_path)
        self._stm32cli_edit.setPlaceholderText("пусто = автоопределение (Program Files\\STMicroelectronics...)")
        stm32cli_row.addWidget(self._stm32cli_edit, 1)
        browse_btn = QPushButton("Обзор…")
        browse_btn.setObjectName("Ghost")
        browse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_btn.clicked.connect(self._browse_stm32cli)
        stm32cli_row.addWidget(browse_btn)
        layout.addLayout(stm32cli_row)

        # Скорость UART для Laurel (ESP32/esptool)
        laurel_baud_row = QHBoxLayout()
        laurel_baud_label = QLabel("Baud:")
        laurel_baud_label.setFixedWidth(70)
        laurel_baud_row.addWidget(laurel_baud_label)
        self._laurel_baud_combo = QComboBox()
        for baud in (115200, 230400, 460800, 921600):
            self._laurel_baud_combo.addItem(f"{baud} (Laurel/ESP32)", baud)
        current_baud = int(getattr(settings, "laurel_baud", 115200) or 115200)
        idx_baud = self._laurel_baud_combo.findData(current_baud)
        if idx_baud < 0:
            self._laurel_baud_combo.addItem(str(current_baud), current_baud)
            idx_baud = self._laurel_baud_combo.findData(current_baud)
        self._laurel_baud_combo.setCurrentIndex(idx_baud if idx_baud >= 0 else 0)
        self._laurel_baud_combo.setToolTip("Скорость UART для прошивки Laurel (esptool --baud)")
        laurel_baud_row.addWidget(self._laurel_baud_combo, 1)
        layout.addLayout(laurel_baud_row)

        self._current_port = current_port

        # Режим разработчика (показывается только если включён)
        self._dev_mode_container = QWidget()
        self._dev_mode_row = QHBoxLayout(self._dev_mode_container)
        self._dev_mode_row.setContentsMargins(0, 0, 0, 0)
        dev_mode_label = QLabel("Dev-режим:")
        dev_mode_label.setFixedWidth(70)
        self._dev_mode_row.addWidget(dev_mode_label)
        self._dev_mode_indicator = QLabel("АКТИВЕН (золотые кнопки)")
        self._dev_mode_indicator.setStyleSheet(f"color: #FFD700; font-weight: 700;")
        self._dev_mode_row.addWidget(self._dev_mode_indicator)
        self._dev_mode_disable_btn = QPushButton("Выключить dev-режим")
        self._dev_mode_disable_btn.setObjectName("DangerButton")
        self._dev_mode_disable_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dev_mode_disable_btn.clicked.connect(self._on_disable_dev_mode)
        self._dev_mode_row.addWidget(self._dev_mode_disable_btn)
        self._dev_mode_row.addStretch()
        layout.addWidget(self._dev_mode_container)
        self._dev_mode_container.setVisible(settings.dev_mode)

        check_row = QHBoxLayout()
        check_btn = QPushButton("Проверить окружение")
        check_btn.setObjectName("Ghost")
        check_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        check_btn.setToolTip("Проверить доступность Python 3, загрузчика, STM32CubeProgrammer и cheblab")
        check_btn.clicked.connect(self._on_check_environment)
        check_row.addWidget(check_btn)

        open_logs_btn = QPushButton("Открыть папку логов")
        open_logs_btn.setObjectName("Ghost")
        open_logs_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        open_logs_btn.setToolTip("Открыть папку с логами прошивки в проводнике")
        open_logs_btn.clicked.connect(self._open_logs_folder)
        check_row.addWidget(open_logs_btn)
        check_row.addStretch()
        layout.addLayout(check_row)

        self._check_status = QLabel("")
        self._check_status.setWordWrap(True)
        self._check_status.setFont(QFont("Segoe UI", 10))
        layout.addWidget(self._check_status)

        layout.addStretch()

        # Кнопки
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel_btn = QPushButton("Отмена")
        cancel_btn.setObjectName("Ghost")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.setToolTip("Закрыть без сохранения (Esc)")
        cancel_btn.clicked.connect(self.reject)
        buttons.addWidget(cancel_btn)

        self._save_btn = QPushButton("Сохранить")
        self._save_btn.setObjectName("Primary")
        self._save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._save_btn.setToolTip("Сохранить настройки (Enter)")
        self._save_btn.clicked.connect(self._on_save)
        buttons.addWidget(self._save_btn)
        layout.addLayout(buttons)

        self._user_edit.setFocus()

    def eventFilter(self, watched, event) -> bool:
        # Клик вне окна настроек — закрыть без сохранения
        if event.type() == QEvent.Type.MouseButtonPress and self.isVisible():
            pos = event.globalPosition().toPoint()
            if not self.frameGeometry().contains(pos):
                self.reject()
                return True
        return super().eventFilter(watched, event)

    def done(self, result: int) -> None:
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
        super().done(result)

    def _toggle_password_visibility(self) -> None:
        if self._password_edit.echoMode() == QLineEdit.EchoMode.Password:
            self._password_edit.setEchoMode(QLineEdit.EchoMode.Normal)
            self._toggle_password_btn.setText("Скрыть")
        else:
            self._password_edit.setEchoMode(QLineEdit.EchoMode.Password)
            self._toggle_password_btn.setText("Показать")

    def _open_logs_folder(self) -> None:
        from app.paths import logs_dir

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(logs_dir())))

    def _on_check_environment(self) -> None:
        """Предполётная проверка по текущим полям диалога (без сохранения)."""
        from types import SimpleNamespace

        from app.flasher import preflight

        probe = SimpleNamespace(
            cheblab_user=self._user_edit.text().strip(),
            cheblab_password=self._password_edit.text().strip(),
            stm32_cli_path=self._stm32cli_edit.text().strip(),
        )
        errors = preflight(probe, self._current_port)
        if errors:
            self._check_status.setText("\n".join(f"Ошибка: {e}" for e in errors))
        else:
            self._check_status.setText("Окружение в порядке: STM32_Programmer_CLI и cheblab на месте")

    def _on_save(self) -> None:
        self.cheblab_user = self._user_edit.text().strip()
        self.cheblab_password = self._password_edit.text().strip()
        self.log_size = str(self._logsize_combo.currentData() or "standard")
        self.auto_retry = self._autoretry_check.isChecked()
        self.sounds_enabled = self._sounds_check.isChecked()
        self.stm32_cli_path = self._stm32cli_edit.text().strip()
        self.laurel_baud = int(self._laurel_baud_combo.currentData() or 115200)
        self.dev_mode = False  # Dev-режим нельзя включить из настроек, только хоткеем
        self.accept()

    def _browse_stm32cli(self) -> None:
        """Обзор файла STM32_Programmer_CLI.exe."""
        from PySide6.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите STM32_Programmer_CLI.exe", "", "Executable (*.exe)"
        )
        if path:
            self._stm32cli_edit.setText(path)

    def _on_disable_dev_mode(self) -> None:
        """Выключить режим разработчика из настроек."""
        self.dev_mode = False
        self._dev_mode_container.setVisible(False)
        # Сигнализируем MainWindow об выключении dev-режима
        if self.parent() and hasattr(self.parent(), '_toggle_dev_mode'):
            self.parent()._toggle_dev_mode()
        self.accept()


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

    def run(self) -> None:  # noqa: D102
        try:
            if "progress" in self._kwargs:
                self._kwargs["progress"] = self._on_progress
            result = self._func(*self._args, **self._kwargs)
        except Exception as exc:  # noqa: BLE001 — сообщение уходит в интерфейс
            self.failed.emit(str(exc))
            return
        self.finished_ok.emit(result)

    def _on_progress(self, name: str, done: int, total: int) -> None:
        self.progress.emit(name, done, total)


class BaseDialog(QDialog):
    """Общее оформление диалогов защиты."""

    def __init__(self, pal: theme.Palette, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pal = pal
        self.setStyleSheet(theme.stylesheet(pal))
        self.setWindowFlag(Qt.WindowContextHelpButtonHint, False)
        self.setModal(True)

        self._root = QVBoxLayout(self)
        self._root.setContentsMargins(26, 22, 26, 20)
        self._root.setSpacing(14)

        header = QHBoxLayout()
        header.setSpacing(12)
        self._icon = QLabel()
        self._icon.setPixmap(shield_pixmap(size=40))
        header.addWidget(self._icon, 0, Qt.AlignTop)

        titles = QVBoxLayout()
        titles.setSpacing(2)
        self._title = QLabel(APP_TITLE)
        self._title.setStyleSheet("font-size: 18px; font-weight: 700;")
        self._subtitle = QLabel(f"Версия {VERSION}")
        self._subtitle.setStyleSheet(f"color: {pal.text_muted}; font-size: 12px;")
        titles.addWidget(self._title)
        titles.addWidget(self._subtitle)
        header.addLayout(titles, 1)
        self._root.addLayout(header)

        divider = QFrame()
        divider.setFixedHeight(1)
        divider.setStyleSheet(f"background: {pal.border};")
        self._root.addWidget(divider)

        # Тело диалога в скролл-области, чтобы длинный текст не обрезался
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet(f"""
            QScrollArea {{
                background: transparent;
                border: none;
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 8px;
                margin: 0;
            }}
            QScrollBar::handle:vertical {{
                background: {pal.scroll_thumb};
                border-radius: 4px;
                min-height: 30px;
            }}
            QScrollBar::handle:vertical:hover {{
                background: {pal.scroll_thumb_hover};
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
        """)

        self._body_widget = QWidget()
        self._body_layout = QVBoxLayout(self._body_widget)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(10)

        scroll.setWidget(self._body_widget)
        self._root.addWidget(scroll, 1)

    def add_message(self, text: str, color: str | None = None, size: int = 14) -> QLabel:
        label = QLabel(text)
        label.setWordWrap(True)
        style = f"font-size: {size}px;"
        if color:
            style += f" color: {color}; font-weight: 600;"
        label.setStyleSheet(style)
        self._body_layout.addWidget(label)
        return label

    def add_buttons(self) -> QHBoxLayout:
        buttons = QHBoxLayout()
        buttons.addStretch()
        self._root.addLayout(buttons)
        return buttons


class GateDialog(BaseDialog):
    """Блокирующее окно: запуск запрещён."""

    def __init__(self, info: LicenseInfo, pal: theme.Palette, parent: QWidget | None = None) -> None:
        super().__init__(pal, parent)
        self.info = info
        self.setWindowTitle(f"{APP_TITLE} — запуск запрещён")
        self.setFixedWidth(520)

        titles = {
            LicenseStatus.EXPIRED: "Вышел срок действия ПО",
            LicenseStatus.REVOKED: "Разрешение на запуск отозвано разработчиком",
            LicenseStatus.NOT_FOUND: "Приложение не найдено в списке лицензий",
            LicenseStatus.NO_NETWORK: "Нет связи с сервером лицензий",
            LicenseStatus.CONFIG_ERROR: "Ошибка настройки защиты",
        }
        headline = titles.get(info.status, "Запуск невозможен")

        self._title.setText(headline)
        self._title.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {pal.danger};")

        self.add_message(info.message, pal.text)
        if info.expires_at:
            self.add_message(
                f"Срок действия в таблице: {info.expires_at.strftime('%d.%m.%Y')}",
                pal.text_muted,
                13,
            )
        if info.from_cache:
            self.add_message(
                f"Использован кэш проверки ({info.cache_age_hours} ч назад).",
                pal.warning,
                13,
            )
        error = info.details.get("error") or info.details.get("path")
        if error:
            hint = QLabel(f"Детали: {error}")
            hint.setWordWrap(True)
            hint.setStyleSheet(f"color: {pal.text_faint}; font-size: 11px;")
            self._body_layout.addWidget(hint)

        self.add_message(
            "Обратитесь к разработчику для получения доступа.",
            pal.text_faint,
            12,
        )

        buttons = self.add_buttons()
        close = QPushButton("Закрыть")
        close.setObjectName("Ghost")
        close.setToolTip("Закрыть без сохранения (Esc)")
        close.clicked.connect(self.reject)
        buttons.addWidget(close)


class UpdateDialog(BaseDialog):
    """Предлагает обновление и выполняет его."""

    def __init__(self, info: LicenseInfo, pal: theme.Palette, parent: QWidget | None = None) -> None:
        super().__init__(pal, parent)
        self.info = info
        self.worker: _Worker | None = None
        self.result: updater.UpdateResult | None = None
        self.setWindowTitle(f"{APP_TITLE} — доступно обновление")
        self.setFixedWidth(560)

        self._title.setText("Доступна новая версия")
        self._title.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {pal.info};")

        self.add_message(
            f"Установленная версия: {VERSION}\nВерсия в таблице: {info.remote_version or '—'}",
            pal.text,
            14,
        )
        self.add_message(
            "Для продолжения работы необходимо обновить приложение. "
            "Обновление скачивается с Google Drive и устанавливается автоматически.",
            pal.text_muted,
            13,
        )

        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setVisible(False)
        self.progress.setFixedHeight(20)  # как height в QSS, иначе бар налезает на текст
        self._body_layout.addWidget(self.progress)

        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setStyleSheet(f"color: {pal.text_muted}; font-size: 12px;")
        self.status.setVisible(False)
        self._body_layout.addWidget(self.status)

        buttons = self.add_buttons()
        self.later = QPushButton("Закрыть")
        self.later.setObjectName("Ghost")
        self.later.setToolTip("Закрыть без обновления (Esc)")
        self.later.clicked.connect(self.reject)
        buttons.addWidget(self.later)

        self.update_button = QPushButton("Обновить ПО")
        self.update_button.setObjectName("Primary")
        self.update_button.setMinimumWidth(150)
        self.update_button.setToolTip("Скачать и установить обновление (Enter)")
        self.update_button.clicked.connect(self.start_update)
        buttons.addWidget(self.update_button)

    # ------------------------------------------------------------------
    def start_update(self) -> None:
        if self.worker is not None:
            return
        self.update_button.setEnabled(False)
        self.later.setEnabled(False)
        self.progress.setVisible(True)
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.status.setVisible(True)
        self.status.setText("Подключение к Google Drive…")

        self.worker = _Worker(updater.run_update, apply=True)
        self.worker.progress.connect(self._on_progress)
        self.worker.finished_ok.connect(self._on_done)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_progress(self, name: str, done: int, total: int) -> None:
        if total > 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(int(done * 100 / total))
            self.status.setText(
                f"Скачивание {name}: {done / 1048576:.1f} из {total / 1048576:.1f} МБ"
            )
        else:
            self.progress.setRange(0, 0)
            self.status.setText(f"Скачивание {name}: {done / 1048576:.1f} МБ")

    def _on_done(self, result: updater.UpdateResult) -> None:
        self.result = result
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.status.setStyleSheet(f"color: {self.pal.success}; font-size: 12px;")
        self.status.setText(result.message)

        if result.applied:
            self.status.setText(
                "Обновление загружено. Приложение закроется и запустится снова."
            )
            self.accept()
            QGuiApplication.quit()
        else:
            self.later.setText("Закрыть")
            self.later.setEnabled(True)
            self.update_button.setVisible(False)

    def _on_failed(self, message: str) -> None:
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.status.setStyleSheet(f"color: {self.pal.danger}; font-size: 12px;")
        self.status.setText(f"Не удалось обновить: {message}")
        self.update_button.setEnabled(True)
        self.update_button.setText("Повторить")
        self.later.setEnabled(True)
        self.worker = None


__all__ = ["SettingsDialog", "BaseDialog", "GateDialog", "UpdateDialog"]