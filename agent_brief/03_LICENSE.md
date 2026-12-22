# 03. Проверка лицензии (1:1 как в Stat-STP-XV)

Источник: `C:\Users\Vovanchic335\Desktop\POXV\Stat-STP-XV\app\license.py`
(+ `version.py`, `paths.py`, `dialogs.py`, `main.py`).

Задача — **перенести механизм без изменения логики**. Меняются только
константы и папка данных.

**Важно:** привязки по MAC, проверок «Идентификаторов устройства», паролей и
ролей **нет**. Из таблицы используются только состояние и срок действия
(плюс версия — для обновления). Никаких `hwid.py` и чтения колонок E…I.

---

## 3.1 Таблица лицензий

**Это отдельная таблица «Доступ к ПО "XB" МТ»**, НЕ та, что у `Stat-STP-XV`.
Её ID задаётся константой `LICENSE_SHEET_ID`. Реальный ID подставляет
заказчик — в коде оставить плейсхолдер и записать в `08_DECISIONS.md`.

Лист № 0. Первая строка — заголовки. Схема:

| Столбец | Заголовок | Используется | Пример |
|---|---|---|---|
| A | Состояние | да (`COL_STATE = 0`) | `Вкл` / `Выкл` (выпадающий список) |
| B | Срок действия | да (`COL_EXPIRY = 1`) | `2027-03-04` |
| C | Название ПО | да (`COL_NAME = 2`) | `Firmware_RZA_XV` |
| D | Версия ПО | да (`COL_VERSION = 3`) | `0.01` |
| E | Защита MAC address PC | **нет** | — |
| F | Идентификаторы устройства | **нет** | — |
| G | Пароли БОГА | **нет** | — |
| H | Пароли Админов | **нет** | — |
| I | Роли | **нет** | — |

Правила чтения:

- Столбцы **E…I игнорировать полностью**: не читать, не логировать,
  не показывать, не передавать в `LicenseInfo`. Это служебные данные заказчика.
  Индексы столбцев оставить как в референсе (`0..3`).
- Поиск строки — по колонке **C**, сравнение `strip().casefold()`.
- Даты в таблице хранятся в ISO (`2027-03-04`) — читаются `parse_date`
  (см. 3.6). Неразобранная дата прицравнивается к «срока нет» → `EXPIRED`.
- Значение «Состояние» приходит из валидации данных: `Вкл` / `Выкл`.

## 3.2 Порядок решений (не менять!)

1. Строки с таким названием нет → `NOT_FOUND`.
2. Состояние `Выкл` (или любое, кроме `Вкл`) → `REVOKED`.
3. Срок не указан или меньше сегодняшней даты → `EXPIRED`.
4. Версия в таблице **новее** локальной → `UPDATE_REQUIRED`.
5. Иначе → `OK`.

`allowed == True` только для `OK`.

## 3.3 Статусы

```python
class LicenseStatus(Enum):
    OK = "ok"
    EXPIRED = "expired"
    REVOKED = "revoked"
    UPDATE_REQUIRED = "update_required"
    NOT_FOUND = "not_found"
    NO_NETWORK = "no_network"
    CONFIG_ERROR = "config_error"
```

## 3.4 Константы нового приложения (`app/version.py`)

```python
APP_NAME = "Firmware_RZA_XV"     # строка поиска в таблице (колонка C)
APP_TITLE = "Firmware RZA XV"
APP_AUTHOR = "Made by XV"

VERSION = "0.1"
VERSION_TUPLE = (0, 1)

LICENSE_SHEET_ID = "<ID_ТАБЛИЦЫ_ИЗ_URL>"        # вводит заказчик
UPDATE_DRIVE_FILE_ID = "<ID_ФАЙЛА_ОБНОВЛЕНИЯ>"  # вводит заказчик
LICENSE_OFFLINE_GRACE_HOURS = 72
```

ID-шники **не выдумывать**: оставить явные плейсхолдеры в угловых скобках и
записать в `08_DECISIONS.md`, что их заполняет заказчик.

Про версию: в таблице для `Firmware_RZA_XV` стоит `0.01`.
`parse_version("0.01") == parse_version("0.1") == (0, 1)`, поэтому
ложного `UPDATE_REQUIRED` не будет. Локально держать `"0.1"` (как в макете),
при желании заказчика переключить на `"0.01"` — только константа и вывод.
Если колонку D оставят пустой — `UPDATE_REQUIRED` не срабатывает, это штатно.

## 3.5 Пути (`app/paths.py`)

Перенести из референса, убрать `sessions_dir()` и `database_path()`
(в этом приложении их нет), оставить:

```python
def is_frozen() -> bool
def app_root() -> Path                 # папка exe или корень gui/
def data_dir() -> Path                 # %LOCALAPPDATA%\Firmware_RZA_XV
def ensure_subdir(name) -> Path
def logs_dir() -> Path                 # data_dir/logs
def updates_dir() -> Path              # data_dir/updates
def license_cache_path() -> Path       # data_dir/license_cache.json
def settings_path() -> Path            # data_dir/settings.json
def credentials_path() -> Path         # см. ниже
```

`credentials_path()` — порядок поиска:

1. переменная окружения `FIRMWARE_RZA_GOOGLE_CREDENTIALS` (файл существует);
2. `app_root()/service_account.json`;
3. `data_dir()/service_account.json`;
4. вернуть `app_root()/service_account.json` (для текста ошибки).

Область доступа: `https://www.googleapis.com/auth/spreadsheets.readonly`.
Чтение: `gspread.authorize(Credentials.from_service_account_file(...))` →
`client.open_by_key(LICENSE_SHEET_ID).get_worksheet(0).get_values()`.

Доступ сервисного аккаунта к таблице выдаёт заказчик (чтение).
Если доступа нет — `gspread` вернёт ошибку прав, она трактуется как
«нет связи» (кэш → `NO_NETWORK`).

## 3.6 Кэш и офлайн-режим

- После статуса `OK` или `UPDATE_REQUIRED` ответ пишется в
  `license_cache.json` (`status, message, local_version, remote_version,
  expires_at, checked_at`).
- Если сеть/права/таблица недоступны:
  - кэш есть, статус `OK`, возраст ≤ 72 ч → `OK`
    («Лицензия подтверждена по кэшу (нет связи с сервером)», `from_cache=True`,
    `cache_age_hours`);
  - в кэше срок уже истёк → `EXPIRED`;
  - иначе → `NO_NETWORK`.
- Отсутствует файл ключа → `CONFIG_ERROR` («Не найден ключ доступа к таблице
  лицензий», `details["path"]`).
- `check_license()` **никогда не бросает исключение** — возвращает `LicenseInfo`.

## 3.7 Разбор версий и дат

Перенести `parse_version`, `version_is_newer`, `parse_date` без изменений.
Поддерживаемые форматы даты: `%Y-%m-%d`, `%d.%m.%Y`, `%d/%m/%Y`,
`%Y.%m.%d`, `%d-%m-%Y`. Версия сравнивается по кортежу чисел,
недостающие разряды — нули (`0.1` == `0.01` == `0.1.0`).

## 3.8 Окна (`app/ui/dialogs.py`)

Перенести `BaseDialog`, `GateDialog`, `UpdateDialog`, `_Worker` из референса
**без изменений**.

- `BaseDialog`: щит 40 px, заголовок `APP_TITLE`, подзаголовок `Версия 0.1`,
  разделитель, тело, кнопки справа. Ширина 520–560, модальное.
- `GateDialog`: заголовок по статусу красным, сообщение, дата окончания,
  пометка про кэш, `details["error"]/["path"]` мелким шрифтом, кнопка
  «Закрыть» (`#Ghost`).
- `UpdateDialog`: «Доступна новая версия», локальная и удалённая версии,
  `QProgressBar`, статус загрузки в МБ, кнопки «Закрыть» и «Обновить ПО»
  (`#Primary`). Скачивание — в `_Worker(QThread)`; по успеху — `accept()` +
  `QGuiApplication.quit()`; по ошибке — текст красным и кнопка «Повторить».

## 3.9 Порядок запуска (`gui/main.py`)

Точно как в референсе:

1. `_configure_logging()` → `data_dir/logs/app.log`.
2. `QApplication`, имя, версия, организация `VX`, шрифт `Segoe UI 10`.
3. `settings.load()` → палитра.
4. `check_license()` (синхронно, до окна).
5. `UPDATE_REQUIRED` → `UpdateDialog().exec()` → `return 0`.
6. `not info.allowed` → `GateDialog().exec()` → `return 1`.
7. Иначе `MainWindow(license_info=info).show()` → `app.exec()`.

## 3.10 Что показать в главном окне

В левой колонке внизу:

- `OK` + дата: `Лицензия до 04.03.2027 · осталось 450 дн.` (`success`);
- `OK` из кэша: `Лицензия подтверждена по кэшу` (`warning`);
- иначе — `info.message` (`danger`).

## 3.11 Проверки (без сети)

`license._evaluate()` вызывать напрямую на поддельных строках:

| Строка | Ожидание |
|---|---|
| `["Вкл", "2099-01-01", "Firmware_RZA_XV", "0.1"]` | `OK` |
| `["Выкл", "2099-01-01", "Firmware_RZA_XV", "0.1"]` | `REVOKED` |
| `["Вкл", "2000-01-01", "Firmware_RZA_XV", "0.1"]` | `EXPIRED` |
| `["Вкл", "2099-01-01", "Firmware_RZA_XV", "9.9"]` | `UPDATE_REQUIRED` |
| `["Вкл", "", "Firmware_RZA_XV", "0.1"]` | `EXPIRED` |
| `["Вкл", "2099-01-01", "Firmware_RZA_XV", ""]` | `OK` |
| `["Вкл", "2099-01-01", "other-app", "0.1"]` | `NOT_FOUND` (через `_find_row`) |

Плюс: `parse_version("0.02") == (0, 2)`,
`parse_version("0.01") == parse_version("0.1")`,
`version_is_newer("0.10", "0.9") is True`,
`parse_date("31.12.2026") == parse_date("2026-12-31")`.

Дополнительно: подставить в строку колонку E с любым содержимым —
результат **не должен измениться** (столбцы после D не читаются).
