from __future__ import annotations

"""Пути приложения.

Все данные пользователя хранятся в %LOCALAPPDATA%\\Firmware_RZA_XV,
чтобы приложение работало из папок без прав записи (Program Files и т.п.).
"""

import os
import sys
from pathlib import Path


def is_frozen() -> bool:
    """True, если запущено из собранного исполняемого файла (PyInstaller/cx_Freeze)."""
    return getattr(sys, "frozen", False)


def app_root() -> Path:
    """Корень приложения: папка с exe (frozen) или папка gui/ (исходники)."""
    if is_frozen():
        return Path(sys.executable).parent
    # В исходниках: .../Firmware_RZA_XV/gui/app/paths.py -> поднимаемся на 2 уровня
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    """Папка данных приложения: %LOCALAPPDATA%\\Firmware_RZA_XV."""
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        # Фоллбэк для не-Windows (хотя целевая ОС — Windows)
        base = str(Path.home() / "AppData" / "Local")
    path = Path(base) / "Firmware_RZA_XV"
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_subdir(name: str) -> Path:
    """Создать и вернуть подпапку внутри data_dir()."""
    path = data_dir() / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    """Папка логов: %LOCALAPPDATA%\\Firmware_RZA_XV\\logs."""
    return ensure_subdir("logs")


def updates_dir() -> Path:
    """Папка обновлений: %LOCALAPPDATA%\\Firmware_RZA_XV\\updates."""
    return ensure_subdir("updates")


def license_cache_path() -> Path:
    """Путь к файлу кэша лицензии: %LOCALAPPDATA%\\Firmware_RZA_XV\\license_cache.json."""
    return data_dir() / "license_cache.json"


def settings_path() -> Path:
    """Путь к файлу настроек: %LOCALAPPDATA%\\Firmware_RZA_XV\\settings.json."""
    return data_dir() / "settings.json"


def credentials_path() -> Path:
    """Путь к service_account.json для доступа к Google Sheets.

    Порядок поиска:
    1. Переменная окружения FIRMWARE_RZA_GOOGLE_CREDENTIALS (файл существует)
    2. app_root()/service_account.json (рядом с exe или в gui/)
    3. data_dir()/service_account.json (в папке данных)
    4. Вернуть app_root()/service_account.json (для текста ошибки, если не найдено)
    """
    env_path = os.environ.get("FIRMWARE_RZA_GOOGLE_CREDENTIALS")
    if env_path and Path(env_path).exists():
        return Path(env_path)

    root_candidate = app_root() / "service_account.json"
    if root_candidate.exists():
        return root_candidate

    data_candidate = data_dir() / "service_account.json"
    if data_candidate.exists():
        return data_candidate

    # Файл не найден — возвращаем ожидаемый путь для сообщения об ошибке
    return root_candidate