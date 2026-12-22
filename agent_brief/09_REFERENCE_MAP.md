# 09. Карта референса

Референс: `C:\Users\Vovanchic335\Desktop\POXV\Stat-STP-XV`.

Принцип: **сначала копировать рабочий файл, потом менять минимум**.
Не переписывать логику «по памяти».

## Соответствие файлов

| Новый файл | Откуда | Что менять |
|---|---|---|
| `gui/main.py` | `main.py` | убрать storage/sessions, подключить `MainWindow` нового вида |
| `gui/app/version.py` | `app/version.py` | все константы (см. `03_LICENSE.md`, 3.4) |
| `gui/app/paths.py` | `app/paths.py` | папка `Firmware_RZA_XV`, env `FIRMWARE_RZA_GOOGLE_CREDENTIALS`, убрать sessions/database |
| `gui/app/settings.py` | `app/settings.py` | убрать `last_scan_dir/causes`, добавить `device_id/programmer_port/logs_expanded` |
| `gui/app/license.py` | `app/license.py` | **без изменений** (все константы приходят из `version.py`/`paths.py`) |
| `gui/app/updater.py` | `app/updater.py` | **без изменений** |
| `gui/app/ui/theme.py` | `app/ui/theme.py` | новые поля палитры + hex из `02_UI.md` + QSS под новые виджеты |
| `gui/app/ui/widgets.py` | `app/ui/widgets.py` | взять `shield_pixmap/shield_icon/glyph_pixmap/glyph_icon/Chip`; `SessionRow/NavButton` не нужны; добавить `ThemeSwitch/PillSelect/StartButton/LogPanel` |
| `gui/app/ui/dialogs.py` | `app/ui/dialogs.py` | **без изменений** (кроме импортов, если поменялись имена) |
| `gui/app/ui/main_window.py` | `app/ui/main_window.py` | переписать композицию под `02_UI.md`, сохранить `_apply_theme/_rebuild_ui/closeEvent` |
| `gui/app/devices.py` | — | новый, по `05_DEVICES_PORTS.md` |
| `gui/scripts/smoke_test.py` | `scripts/smoke_test.py` | переписать под новые проверки (`06_ACCEPTANCE.md`, 6.9) |
| `gui/scripts/render_shots.py` | `scripts/render_shots.py` | адаптировать под новое окно и диалоги |
| `gui/README.md` | `README.md` | сократить под новый продукт |

## Критичные зависимости между файлами

`dialogs.py` ожидает:

- `theme.Palette`, `theme.stylesheet`, `theme.THEME_DARK/THEME_LIGHT`;
- `widgets.shield_pixmap(color, size, emblem)`;
- `updater.run_update(progress=..., apply=True)`, `updater.UpdateResult`;
- `version.APP_TITLE`, `version.VERSION`;
- `license.LicenseInfo`, `LicenseStatus`.

`updater.py` ожидает:

- `paths.is_frozen()`, `paths.app_root()`, `paths.updates_dir()`;
- `version.APP_NAME`, `version.UPDATE_DRIVE_FILE_ID`.

`license.py` ожидает:

- `paths.credentials_path()`, `paths.license_cache_path()`;
- `version.APP_NAME`, `version.VERSION`, `version.LICENSE_SHEET_ID`,
  `version.LICENSE_OFFLINE_GRACE_HOURS`.

Если переименовываешь что-то из этого — правь всех потребителей сразу.

## Полезные фрагменты референса

| Что нужно | Где смотреть |
|---|---|
| Палитра и QSS | `app/ui/theme.py` (DARK/LIGHT, `stylesheet`) |
| Щит и глифы | `app/ui/widgets.py` (`shield_pixmap`, `glyph_pixmap`) |
| Бренд-панель, левая колонка | `app/ui/main_window.py` (`SidebarRail`, `BrandPanel`) |
| Переключение темы | `app/ui/main_window.py` (`toggle_theme`, `_rebuild_ui`) |
| Сохранение геометрии | `app/ui/main_window.py` (`closeEvent`) |
| Диалоги защиты/обновления | `app/ui/dialogs.py` (`BaseDialog`, `GateDialog`, `UpdateDialog`, `_Worker`) |
| Проверка лицензии | `app/license.py` (`check_license`, `_evaluate`, `_save_cache`) |
| Обновление | `app/updater.py` (`run_update`, `extract_update`, `install`) |
| Порядок запуска | `main.py` |
| Smoke-тест | `scripts/smoke_test.py` |
| Скриншоты | `scripts/render_shots.py` |

## Чего в референсе НЕТ (делать с нуля)

- `devices.py` и перечисление COM-портов (pyserial).
- `PillSelect` (в референсе были обычные `QPushButton`).
- `ThemeSwitch` с анимацией (в референсе — кнопка-иконка).
- Круглая кнопка «СТАРТ».
- `LogPanel` (в референсе логов не было).
- Зелёная шапка-полоса с заголовком по центру.
