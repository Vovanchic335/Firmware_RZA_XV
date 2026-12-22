# 05. Устройства и COM-порты

Новый модуль `app/devices.py`. Здесь вся логика выбора, без Qt-виджетов —
её можно тестировать без запуска GUI.

---

## 5.1 Устройства (статический список)

```python
@dataclass(frozen=True, slots=True)
class DeviceOption:
    id: str       # стабильный идентификатор для настроек
    title: str    # то, что видит пользователь

DEVICES: tuple[DeviceOption, ...] = (
    DeviceOption(id="altea-01", title="Алтей - 01"),
    DeviceOption(id="laurel-bw", title="Laurel BW (Модуль)"),
)

def device_by_id(device_id: str) -> DeviceOption | None
```

Требования:

- Ровно две позиции, порядок как выше, тексты **посимвольно** как в ТЗ.
- `id` не показывается; в `settings.json` хранится `id`.
- Если сохранённый `id` не найден (список поменяли) — выбор сбрасывается,
  в лог пишется предупреждение.

## 5.2 COM-порты (динамический список)

```python
@dataclass(frozen=True, slots=True)
class SerialPort:
    port: str          # "COM3"
    description: str   # "USB-SERIAL CH340"
    hwid: str          # "USB VID:PID=1A86:7523 ..."

def list_serial_ports() -> list[SerialPort]
def format_port(port: SerialPort) -> str   # "COM3 — USB-SERIAL CH340"
def port_by_name(ports: list[SerialPort], name: str) -> SerialPort | None
```

Реализация:

```python
from serial.tools import list_ports

def list_serial_ports() -> list[SerialPort]:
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
```

Сортировка «человеческая»: `COM2` раньше `COM10`
(разбить на префикс и число, числа сравнивать как int).

`format_port`:

- `description` пустой или равен `n/a` → просто `COM3`;
- иначе `COM3 — USB-SERIAL CH340`.

## 5.3 Поведение в интерфейсе

### «Выбор устройства»

- `PillSelect` с placeholder `Выбор устройства`.
- Опции — `DEVICES`.
- Выбор → `settings.device_id = id`, сохранить, строка в лог
  `Устройство: Алтей - 01`, пересчитать доступность «СТАРТ».

### «Выбор программатора»

- `PillSelect` с placeholder `Выбор программатора`.
- Опции — текущий список портов, `value = port`, `text = format_port(...)`.
- Нет портов → один пункт `Нет доступных портов` (`enabled=False`),
  кнопка показывает placeholder, «СТАРТ» неактивен, в лог
  `COM-порты не найдены`.
- Выбор → `settings.programmer_port = "COM3"`, сохранить, лог
  `Программатор: COM3 — USB-SERIAL CH340`.

### Кнопка обновления (`#Icon`, 40×40, иконка `refresh`)

Рядом справа от пилюли программатора (шаг 8 px).

Алгоритм:

1. Запомнить текущее значение.
2. `ports = list_serial_ports()`.
3. Перестроить опции.
4. Если прежний порт есть в новом списке — восстановить выбор.
5. Если пропал — сбросить выбор, `settings.programmer_port = ""`,
   лог `Порт COM3 отключён` (`warn`).
6. Лог `Найдено портов: N`.
7. Кратковременная визуальная реакция: иконка **поворачивается на 360°
   за 300 мс** — `QTimer` с шагом ~30 мс и `QPixmap.transformed(
   QTransform().rotate(angle))`. Без `QGraphicsRotation`/`QGraphicsEffect`.
   Блокировки UI быть не должно.

Требования:

- Обновление **синхронное** и быстрое (перечисление портов — миллисекунды);
  в отдельный поток не выносить.
- Исключения pyserial не должны всплывать в UI: пустой список + запись в лог.
- При старте список заполняется автоматически, сохранённый порт
  восстанавливается, если он ещё существует.

### Необязательно (P2)

Автообновление раз в 3 секунды по `QTimer`, **только** если окно активно
и меню не открыто. Если делает — вынести интервал в константу и записать
в `08_DECISIONS.md`. Без этого пункта приёмка проходит.

## 5.4 Настройки

В `app/settings.py` (dataclass `Settings`) добавить поля:

```python
device_id: str = ""
programmer_port: str = ""
logs_expanded: bool = True
```

Загрузка/сохранение — как в референсе: JSON в `paths.settings_path()`,
неизвестные ключи игнорируются, ошибки чтения → значения по умолчанию.

## 5.5 Проверки (без реального железа)

1. `DEVICES` — ровно 2, тексты совпадают.
2. `format_port(SerialPort("COM3", "", "")) == "COM3"`.
3. `format_port(SerialPort("COM3", "USB-SERIAL CH340", "…")) ==
   "COM3 — USB-SERIAL CH340"`.
4. Сортировка: `COM1, COM2, COM10` (не `COM1, COM10, COM2`).
5. `list_serial_ports()` при `list_ports.comports`, бросающем исключение,
   возвращает `[]`.
6. Подмена `list_serial_ports` в smoke-тесте: пилюля получает N опций,
   после «обновления» с пустым списком появляется disabled-пункт
   «Нет доступных портов», выбор сброшен.
