from __future__ import annotations

"""Точка входа приложения Firmware_RZA_XV.

Порядок запуска (как в Stat-STP-XV, бриф 03.9):
    1. Логирование, QApplication, тема.
    2. check_license() синхронно до главного окна.
    3. UPDATE_REQUIRED → окно обновления, выход.
    4. Лицензия не пройдена → блокирующее окно, выход с кодом 1.
    5. Иначе главное окно с переданной информацией о лицензии.
"""

import logging
import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QIcon, QPixmap
from PySide6.QtWidgets import QApplication

from app.paths import logs_dir
from app.version import APP_TITLE, VERSION
from app.settings import load
from app.license import LicenseInfo, LicenseStatus, check_license
from app.ui.theme import palette_for, stylesheet
from app.ui.dialogs import GateDialog, UpdateDialog
from app.ui.main_window import MainWindow


def _configure_logging() -> None:
    """Настроить логирование в файл и консоль."""
    log_dir = logs_dir()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"

    fmt = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
    datefmt = "%Y-%m-%d %H:%M:%S"

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(logging.Formatter(fmt, datefmt))
    file_handler.setLevel(logging.DEBUG)

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(logging.Formatter(fmt, datefmt))
    console_handler.setLevel(logging.INFO)

    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    root.handlers.clear()
    root.addHandler(file_handler)
    root.addHandler(console_handler)

    logging.info("=== %s %s started ===", APP_TITLE, VERSION)


def _setup_high_dpi() -> None:
    """Включить High DPI масштабирование до создания QApplication."""
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.ApplicationAttribute.AA_UseHighDpiPixmaps, True)


def _load_app_icon() -> QIcon:
    """Загрузить иконку приложения из assets/shield.png."""
    icon_path = Path(__file__).parent / "assets" / "shield.png"
    if icon_path.exists():
        pixmap = QPixmap(str(icon_path))
        if not pixmap.isNull():
            return QIcon(pixmap)
    return QIcon()


def main() -> int:
    _configure_logging()
    _setup_high_dpi()

    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setApplicationVersion(VERSION)
    app.setOrganizationName("VX")
    app.setFont(QFont("Segoe UI", 10))
    app.setWindowIcon(_load_app_icon())

    # Тема на всё приложение сразу (включая диалоги до главного окна)
    settings = load()
    pal = palette_for(settings.theme)
    app.setStyleSheet(stylesheet(pal))

    # Проверка лицензии — скрытная: без строк в логах (требование заказчика)
    info: LicenseInfo = check_license()

    if info.status is LicenseStatus.UPDATE_REQUIRED:
        dialog = UpdateDialog(info, pal)
        dialog.exec()
        return 0

    if not info.allowed:
        dialog = GateDialog(info, pal)
        dialog.exec()
        return 1

    window = MainWindow(license_info=info)
    window.show()

    # Задержка перед первым обновлением портов (чтобы окно уже показано)
    QTimer.singleShot(100, window._refresh_ports)

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())