# Firmware_RZA_XV — GUI часть

Приложение для прошивки/проверки устройств РЗА на Python + PySide6.

## Структура

```
gui/
├── main.py                 # Точка входа
├── requirements.txt        # Зависимости
├── .gitignore
├── assets/
│   └── shield.png          # Иконка приложения (512×512)
├── app/
│   ├── version.py          # Версия, ID таблицы лицензий, ID обновления
│   ├── paths.py            # Пути (%LOCALAPPDATA%\Firmware_RZA_XV)
│   ├── settings.py         # Настройки (тема, геометрия, выборы)
│   ├── license.py          # Проверка лицензии через Google Sheets
│   ├── updater.py          # Автообновление через Google Drive
│   ├── devices.py          # Устройства и COM-порты
│   └── ui/
│       ├── theme.py        # Палитры и QSS
│       ├── widgets.py      # Кастомные виджеты
│       ├── dialogs.py      # Диалоги (лицензия, обновление)
│       └── main_window.py  # Главное окно
└── scripts/
    ├── smoke_test.py       # Автотесты без сети/железа
    └── render_shots.py     # Рендер скриншотов
```

## Запуск

```bash
cd gui
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Данные

Все пользовательские данные хранятся в `%LOCALAPPDATA%\Firmware_RZA_XV`:
- `logs/app.log` — лог приложения
- `settings.json` — тема, геометрия окна, выбранное устройство и порт
- `license_cache.json` — кэш лицензии (72 часа офлайн-грации)
- `updates/` — скачанные и распакованные обновления
- `service_account.json` — ключ сервисного аккаунта (опционально, можно через ENV)

## Лицензия

Проверка через Google Таблицу «Доступ к ПО "XB" МТ» (отдельная таблица, не Stat-STP-XV).
Используются только столбцы A–D: Состояние, Срок действия, Название ПО, Версия ПО.
Привязки по MAC, пароли и роли не используются.

ID таблицы задаётся в `app/version.py` константой `LICENSE_SHEET_ID` (плейсхолдер).

## Обновление

ZIP-архив на Google Drive, ID файла в `UPDATE_DRIVE_FILE_ID` (плейсхолдер).
Архив содержит содержимое папки `gui/` без вложенного `gui/`.
Из исходников (`python main.py`) обновление не применяется — только распаковывается.
В frozen-сборке создаётся `install_update.bat`, заменяет файлы и перезапускает.

## Сборка исполняемого файла (опционально)

```bash
pip install pyinstaller
pyinstaller --noconfirm --windowed --icon=assets/shield.png --name Firmware_RZA_XV main.py
```

Результат в `dist/Firmware_RZA_XV.exe`.