# 01. Стек, структура, правила

## Стек

- Python **3.11+**
- **PySide6 >= 6.6** (Qt Widgets, не QML)
- **pyserial >= 3.5** — перечисление COM-портов
- **gspread >= 6.0**, **google-auth >= 2.0** — лицензия
- **requests >= 2.31** — обновления

`gui/requirements.txt`:

```
PySide6>=6.6
pyserial>=3.5
gspread>=6.0
google-auth>=2.0
requests>=2.31
```

## Размещение

```
Firmware_RZA_XV/
├── src/ include/ config/ tests/ ...   ← НЕ ТРОГАТЬ (C-прошивка)
├── shield.png                          ← исходная иконка (512×512)
└── gui/                                ← ВСЁ НОВОЕ ЗДЕСЬ
    ├── main.py
    ├── requirements.txt
    ├── README.md
    ├── service_account.json            ← не коммитить
    ├── assets/
    │   └── shield.png                  ← копия из корня
    ├── app/
    │   ├── __init__.py
    │   ├── version.py
    │   ├── paths.py
    │   ├── settings.py
    │   ├── license.py
    │   ├── updater.py
    │   ├── devices.py
    │   └── ui/
    │       ├── __init__.py
    │       ├── theme.py
    │       ├── widgets.py
    │       ├── dialogs.py
    │       └── main_window.py
    └── scripts/
        ├── smoke_test.py
        └── render_shots.py
```

Запуск:

```bash
cd gui
pip install -r requirements.txt
python main.py
```

## Стиль кода

Повторять стиль `Stat-STP-XV`:

- `from __future__ import annotations` в каждом модуле.
- `dataclass(slots=True)` для данных; `frozen=True` для палитры.
- Типизация аргументов и возвращаемых значений.
- Docstring модуля на русском: что делает, какие ограничения.
- Никаких «магических» строк по коду — константы в `version.py` / `devices.py`.
- Логирование через `logging`, не `print` (кроме скриптов).
- Приватные методы класса — `_имя`.
- Сигналы Qt объявлять на уровне класса, не создавать динамически.

## Обязательные технические требования

1. **Единая точка применения темы.** `theme.stylesheet(pal)` возвращает QSS
   целиком; окно вызывает `self.setStyleSheet(...)`. Никаких локальных
   `setStyleSheet` с цветами, кроме динамических свойств (hover/selected).
2. **Палитра — dataclass.** Все цвета только через `theme.Palette`.
   Жёстко прописанных hex в `main_window.py` быть не должно.
3. **Настройки переживают перезапуск**: тема, геометрия окна, выбранное
   устройство, выбранный порт, состояние панели логов.
4. **Данные приложения** — только `paths.data_dir()`.
5. **Никаких сетевых вызовов в UI-потоке.** Лицензия проверяется до показа
   главного окна (как в референсе). Скачивание обновления — в `QThread`.
6. **Устойчивость**: любая ошибка сети/порта/файла не должна ронять приложение;
   она показывается в логе и/или диалоге.
7. **High DPI**: `AA_EnableHighDpiScaling` и `AA_UseHighDpiPixmaps` до
   создания `QApplication`.
8. **Иконка приложения**: `QApplication.setWindowIcon(...)` из
   `assets/shield.png`; если файла нет — нарисованный щит (fallback из
   `widgets.shield_pixmap`).

## Что переиспользуем из референса

Файлы `license.py`, `updater.py`, `dialogs.py`, `theme.py`, `paths.py`,
`settings.py`, `widgets.py` (частично) переносятся из
`C:\Users\Vovanchic335\Desktop\POXV\Stat-STP-XV` с минимальными правками.
Точная карта — в `09_REFERENCE_MAP.md`.

## Запрещено

- Менять `CMakeLists.txt` и C-исходники.
- Добавлять зависимости, кроме перечисленных, без записи в `08_DECISIONS.md`.
- Хранить `service_account.json` в git (добавить в `.gitignore`).
- Использовать `QMessageBox` для основных сценариев (только для отладочных
  заглушек, которых к финалу быть не должно).
- Оставлять `TODO` без записи в `08_DECISIONS.md`.
