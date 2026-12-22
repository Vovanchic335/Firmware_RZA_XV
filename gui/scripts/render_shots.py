from __future__ import annotations

r"""Рендер скриншотов GUI для визуальной приёмки (офлайн).

Запуск из папки gui:  python scripts/render_shots.py
Сохраняет PNG в %LOCALAPPDATA%\Firmware_RZA_XV\shots\:
главное окно (тёмная/светлая тема x дефолтный/минимальный размер),
GateDialog, SettingsDialog. Тема пользователя на время съёмки
переключается и в конце восстанавливается.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def main() -> int:
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)
    from app import paths
    from app.settings import load, save
    from app.ui.main_window import MainWindow
    from app.ui.dialogs import GateDialog, SettingsDialog
    from app.ui.theme import DARK, LIGHT
    from app.license import LicenseInfo, LicenseStatus

    shots_dir = paths.data_dir() / "shots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    orig = load()
    orig_theme = orig.theme
    try:
        w = MainWindow()
        for theme_name in ("dark", "light"):
            w._on_theme_changed(theme_name)
            for label, (width, height) in (
                ("default", (1360, 840)),
                ("min", (1100, 700)),
            ):
                w.resize(width, height)
                w.show()
                app.processEvents()
                pixmap = w.centralWidget().grab()
                out = shots_dir / f"main_{theme_name}_{label}.png"
                pixmap.save(str(out))
                print("saved", out, pixmap.width(), "x", pixmap.height())

        pal = DARK if orig_theme == "dark" else LIGHT
        gate = GateDialog(
            LicenseInfo(LicenseStatus.CONFIG_ERROR, "Отсутствует критически важный файл доступа"),
            pal, w,
        )
        gate.show(); app.processEvents()
        out = shots_dir / "gate_dialog.png"
        gate.grab().save(str(out))
        print("saved", out)
        gate.reject()

        dlg = SettingsDialog(load(), "COM1", w)
        dlg.show(); app.processEvents()
        out = shots_dir / "settings_dialog.png"
        dlg.grab().save(str(out))
        print("saved", out)
        dlg.reject()
    finally:
        s = load()
        s.theme = orig_theme
        save(s)
        print("theme restored:", orig_theme)
    print(f"SHOTS_DIR {shots_dir}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
