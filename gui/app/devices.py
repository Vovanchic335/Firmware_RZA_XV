from __future__ import annotations

"""Устройства и COM-порты.

Список устройств — по config.py старого загрузчика (профили, имена на cheblab,
имена чипов), экранные названия — операторские, сообщённые заказчиком
(батники altey-*.bat/repey-base.bat/lime-plus.bat/a01.bat).
"""

from dataclasses import dataclass
from typing import Optional

try:
    from serial.tools import list_ports
except Exception:
    list_ports = None


@dataclass(frozen=True, slots=True)
class DeviceOption:
    """Статическая опция устройства."""
    id: str
    title: str
    profile: str = ""  # аргумент -d старого загрузчика (пусто = прошивка не задана)
    srv_name: str = ""  # имя типа на cheblab (реестр/статистика), напр. «Алтей-01»
    mcu_name: str = ""  # ожидаемая строка имени чипа от STM32_Programmer_CLI (проверка связи)
    needs_progport: bool = False  # нужен второй порт --progport (только Алтей ПУ)


# Порядок — как в списке заказчика (по батникам), Laurel последней.
DEVICES: tuple[DeviceOption, ...] = (
    DeviceOption(id="altea-01", title="Алтей - 01", profile="altey01_base", srv_name="Алтей-01",
                 mcu_name="STM32F42xxx/F43xxx"),
    DeviceOption(id="altei-ps", title="Алтей ПС", profile="bzp_m7_base", srv_name="Алтей",
                 mcu_name="STM32F74x/STM32F75x"),
    DeviceOption(id="altei-km", title="Алтей КМ", profile="altey_cm", srv_name="Алтей КМ",
                 mcu_name="STM32H7xx"),
    DeviceOption(id="altei-pu", title="Алтей ПУ", profile="bzp_m7_pult", srv_name="ПУ",
                 mcu_name="STM32F42xxx/F43xxx", needs_progport=True),
    DeviceOption(id="altei-pu-gd", title="Алтей ПУ ГД", profile="bzp_m7_pult_gd", srv_name="ПУ(GD32)",
                 mcu_name="STM32F42xxx/F43xxx"),
    DeviceOption(id="lime-plus", title="Лайм Плюс", profile="limeplus", srv_name="Лайм+",
                 mcu_name="STM32H7xx"),
    DeviceOption(id="repey", title="Репей", profile="arctium", srv_name="Арктиум",
                 mcu_name="STM32H7xx"),
    DeviceOption(id="laurel-bw", title="Laurel BW (Модуль)", profile="esp32", needs_progport=False),
)


def device_has_serial(device_id: str) -> bool:
    """Есть ли у устройства серийный номер/prodServer-поток (все STM32/GD, кроме ESP32-Laurel)."""
    dev = device_by_id(device_id)
    return dev is not None and dev.profile not in ("", "esp32")


def device_by_id(device_id: str) -> Optional[DeviceOption]:
    for d in DEVICES:
        if d.id == device_id:
            return d
    return None


@dataclass(frozen=True, slots=True)
class SerialPort:
    port: str
    description: str
    hwid: str


def _port_sort_key(port_name: str) -> tuple[str, int]:
    """Человеческая сортировка: COM2 < COM10."""
    import re
    m = re.match(r"([A-Za-z]+)(\d+)", port_name)
    if m:
        return (m.group(1).lower(), int(m.group(2)))
    return (port_name.lower(), 0)


def list_serial_ports() -> list[SerialPort]:
    """Список доступных COM-портов."""
    if list_ports is None:
        return []
    try:
        items = list(list_ports.comports())
    except Exception:
        return []
    result = [
        SerialPort(p.device, (p.description or "").strip(), (p.hwid or "").strip())
        for p in items
        if p.device
    ]
    return sorted(result, key=lambda p: _port_sort_key(p.port))


def format_port(port: SerialPort) -> str:
    """Форматирование для отображения: 'COM3 — USB-SERIAL CH340'."""
    desc = port.description
    if not desc or desc.lower() == "n/a":
        return port.port
    return f"{port.port} — {desc}"


def port_by_name(ports: list[SerialPort], name: str) -> Optional[SerialPort]:
    for p in ports:
        if p.port == name:
            return p
    return None