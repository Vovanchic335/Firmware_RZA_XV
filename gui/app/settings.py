from __future__ import annotations

"""Настройки приложения (тема, геометрия, выборы).

Хранятся в JSON в %LOCALAPPDATA%\\Firmware_RZA_XV\\settings.json.
Неизвестные ключи игнорируются, ошибки чтения → значения по умолчанию.
"""

import json
from dataclasses import dataclass, asdict
from pathlib import Path

from .paths import settings_path


@dataclass(slots=True)
class Settings:
    """Настройки, переживающие перезапуск."""

    theme: str = "dark"                 # "dark" | "light"
    window_geometry: bytes = b""        # QWindow.saveGeometry()
    window_state: bytes = b""           # QWindow.saveState()
    device_id: str = ""                 # id выбранного устройства (из DEVICES)
    programmer_port: str = ""           # COM-порт программатора (например, "COM3")
    programmer2_port: str = ""          # второй порт прошивки (--progport, только Алтей ПУ)
    logs_expanded: bool = True          # развёрнута ли панель логов
    manual_serial: bool = False         # ручной ввод серийного номера (Алтей-01)
    cheblab_user: str = ""              # логин аккаунта cheblab (prodServer)
    auto_retry: bool = False            # режим авто-попыток: бесконечные рестарты при любой ошибке
    cheblab_password: str = ""          # пароль cheblab (только локально в settings.json, не в git)
    bootloader_dir: str = ""            # папка старого загрузчика (пусто = автоопределение)
    python3_path: str = ""             # путь к python.exe 3 (пусто = sys.executable)
    log_size: str = "standard"          # размер логов: none|small|standard|large
    sounds_enabled: bool = True         # звуковые уведомления (питание, ошибки)
    dev_mode: bool = False              # режим разработчика (мок-прошивка без железа)
    stm32_cli_path: str = ""            # путь к STM32_Programmer_CLI.exe (пусто = автоопределение)
    laurel_baud: int = 115200           # скорость UART для Laurel/esptool (baud)


_DEFAULTS = Settings()


_BYTES_FIELDS = ("window_geometry", "window_state")


def load() -> Settings:
    """Загрузить настройки из файла. При ошибке — вернуть свежие дефолты.

    ВАЖНО: нельзя возвращать общий экземпляр _DEFAULTS — его мутации
    вызывающим кодом отравляли бы дефолты для всех последующих load().
    """
    path = settings_path()
    if not path.exists():
        return Settings()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        # Отсекаем неизвестные ключи, оставляем только известные поля
        known = {k: v for k, v in data.items() if k in _DEFAULTS.__dataclass_fields__}
        # Геометрия окна в JSON лежит списком чисел — обратно в bytes
        for key in _BYTES_FIELDS:
            if isinstance(known.get(key), list):
                known[key] = bytes(known[key])
        return Settings(**known)
    except Exception:
        return Settings()


def save(settings: Settings) -> None:
    """Сохранить настройки в файл.

    Поля геометрии — bytes/QByteArray: JSON их не умеет, поэтому кладём
    список чисел. Без этого json.dumps падал на TypeError, ошибка глушилась,
    и settings.json не создавался вообще (настройки не переживали перезапуск).
    """
    path = settings_path()
    try:
        data = asdict(settings)
        for key in _BYTES_FIELDS:
            raw = data.get(key) or b""
            try:
                data[key] = list(bytes(raw))
            except TypeError:
                data[key] = list(raw)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        # Не роняем приложение из-за ошибки записи настроек
        pass