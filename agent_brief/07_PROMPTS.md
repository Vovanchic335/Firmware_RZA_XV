# 07. Промты для агента-исполнителя

Кидать **по одному, по порядку**. Каждый промт самодостаточен, но опирается
на бриф. Если ответ агента расходится с брифом — прав бриф.

Перед началом: агент работает в
`C:\Users\Vovanchic335\Desktop\POXV\Firmware_RZA_XV`.

---

## Промт 0 — вводный (один раз)

```
Ты разрабатываешь GUI-приложение Firmware_RZA_XV на Python + PySide6.
Рабочая папка: C:\Users\Vovanchic335\Desktop\POXV\Firmware_RZA_XV

Прочитай ВСЕ файлы в папке agent_brief/ в порядке номеров:
README.md, 00_TASK.md, 01_STACK.md, 02_UI.md, 03_LICENSE.md,
04_UPDATER.md, 05_DEVICES_PORTS.md, 06_ACCEPTANCE.md, 09_REFERENCE_MAP.md.

Референс для копирования проверенной логики:
C:\Users\Vovanchic335\Desktop\POXV\Stat-STP-XV
(там же рабочий образец тем, лицензии, обновлений и диалогов).

Правила:
- C-часть прошивки (src/, include/, config/, tests/, lib/, CMakeLists.txt)
  не изменять вообще.
- Весь новый код — только в Firmware_RZA_XV/gui/.
- Никаких git-мутаций (commit/push/reset/rebase).
- Стиль кода, структура файлов и названия классов — как в Stat-STP-XV.
- Комментарии и docstring — на русском.
- Лицензии берутся из ОТДЕЛЬНОЙ таблицы «Доступ к ПО "XB" МТ»
  (не из таблицы Stat-STP-XV). Её ID и ID файла обновления подставляет
  заказчик: в коде остаются плейсхолдеры, не выдумывай их.

Сейчас ничего не пиши в код. Ответь:
1) списком файлов, которые создашь, с одной строкой назначения каждого;
2) какие вопросы/неоднозначности видишь (если нет — так и скажи);
3) подтверждением, что прочитал бриф и понял объём.
```

---

## Промт 1 — скелет проекта

```
Шаг 1. Создай скелет GUI по брифу (agent_brief/01_STACK.md).

Сделай:
1. Папку gui/ со структурой из брифа: main.py, requirements.txt, README.md,
   assets/, app/, app/ui/, scripts/.
2. Скопируй shield.png из корня проекта в gui/assets/shield.png.
3. gui/requirements.txt с зависимостями из брифа.
4. gui/.gitignore: .venv/, __pycache__/, *.pyc, service_account.json.
5. app/version.py — константы из брифа (APP_NAME=Firmware_RZA_XV,
   APP_TITLE, APP_AUTHOR="Made by XV", VERSION="0.1", VERSION_TUPLE=(0,1),
   плейсхолдеры LICENSE_SHEET_ID и UPDATE_DRIVE_FILE_ID,
   LICENSE_OFFLINE_GRACE_HOURS=72).
6. app/paths.py — как в брифе (data_dir = %LOCALAPPDATA%\Firmware_RZA_XV,
   logs_dir, updates_dir, license_cache_path, settings_path,
   credentials_path, app_root, is_frozen).
7. app/settings.py — Settings с полями theme/window_*/device_id/
   programmer_port/logs_expanded и load/save.
8. gui/main.py — минимальный запуск: логирование, QApplication с High DPI,
   шрифт Segoe UI 10, иконка из assets/shield.png, пустое окно-заглушка
   с заголовком "Firmware RZA XV 0.1".

Не подключай пока лицензию и обновления — только скелет.

Готово когда: `cd gui && python main.py` открывает окно без ошибок,
создаётся %LOCALAPPDATA%\Firmware_RZA_XV\logs\app.log,
`python -m compileall gui` чистый.
```

---

## Промт 2 — темы

```
Шаг 2. Реализуй две темы по agent_brief/02_UI.md (раздел 2.3).

Сделай:
1. app/ui/theme.py — dataclass Palette (frozen, slots) с ПОЛНЫМ набором полей
   из брифа, включая header_bg, header_text, pill, pill_hover, pill_text.
2. Палитры DARK и LIGHT с точными hex из брифа; THEME_DARK="dark",
   THEME_LIGHT="light", PALETTES, palette_for(), theme_names(),
   dump_palette(), FONT_FAMILY="Segoe UI", FONT_MONO="Consolas".
3. stylesheet(pal) — QSS, покрывающий всё из раздела "Что обязан покрывать QSS":
   окно/диалог, HeaderBar, Sidebar, BrandTitle/Sub/Version, базовые и
   именованные кнопки (Primary/Ghost/Danger/Icon), Pill/PillMenu,
   QPlainTextEdit, QMenu, QToolTip, QProgressBar, скроллбары, Chip,
   StatusOk/StatusBad/StatusWarn.
4. Скругления 8–12 px, скроллбары 10 px без стрелок, selection — accent.

Готово когда: в отдельном тестовом скрипте (не коммитить) QApplication
применяет stylesheet для обеих палитр без предупреждений Qt,
и QSS содержит цвета обеих тем.
```

---

## Промт 3 — главное окно

```
Шаг 3. Собери главное окно по agent_brief/02_UI.md.

Сделай app/ui/widgets.py:
1. shield_pixmap/shield_icon — перенеси из Stat-STP-XV
   (app/ui/widgets.py), путь к assets/shield.png через paths.app_root().
2. glyph_pixmap/glyph_icon — перенеси и добавь глифы refresh,
   chevron-down, chevron-up.
3. ThemeSwitch(QAbstractButton) 56x28 с анимацией ползунка 160 мс.
4. PillSelect(QPushButton + QMenu): API set_options/current_value/changed/
   set_placeholder, высота 44, min-width 300, max-width 420, радиус 12,
   disabled-пункты, описание справа.
5. StartButton(QPushButton) 300x300, круг, "СТАРТ" 40px 700, состояния
   normal/hover/pressed/disabled/работает.
6. LogPanel(QFrame + QPlainTextEdit): log(text, level), clear(),
   set_expanded(bool), expanded; свёрнуто 120 / развёрнуто 320 px;
   моноширинный шрифт; автоскролл.

Сделай app/ui/main_window.py:
7. Композиция: HeaderBar (зелёная полоса 56 px, заголовок по центру),
   левая Sidebar 232 px (3 щита, Made by XV, Version 0.1, ThemeSwitch,
   статус лицензии внизу), правая область с двумя PillSelect,
   кнопкой обновления 40x40, кругом СТАРТ и LogPanel.
8. Переключение темы: сохранить в settings, перекрасить всё
   (перестройка UI или unpolish/polish — на твой выбор, но полностью).
9. Сохранение/восстановление геометрии окна в closeEvent.
10. "СТАРТ": disabled, пока не выбраны устройство и программатор;
    при клике — 4 строки в лог и QTimer.singleShot(1500) для разблокировки.

Пока устройства и порты — временные заглушки (2 устройства, 1 фейковый порт),
чтобы проверить вид.

Готово когда: окно соответствует макету в обеих темах, ресайз 1024x640
ничего не ломает, "СТАРТ" блокируется корректно.
```

---

## Промт 4 — устройства и COM-порты

```
Шаг 4. Реализуй выбор устройств и программатора по
agent_brief/05_DEVICES_PORTS.md.

Сделай:
1. app/devices.py: DeviceOption, DEVICES (Алтей - 01, Laurel BW (Модуль)),
   device_by_id, SerialPort, list_serial_ports() через
   serial.tools.list_ports.comports(), format_port(), port_by_name(),
   человеческая сортировка COM2 < COM10.
2. Подключи к главному окну: PillSelect устройства с восстановлением
   из settings.device_id; PillSelect программатора с восстановлением
   settings.programmer_port.
3. Кнопка обновления справа от программатора: перечитать порты,
   сохранить выбор если порт на месте, сбросить если пропал
   (лог-предупреждение), показать "Нет доступных портов" (disabled),
   лог "Найдено портов: N", короткая анимация поворота иконки.
4. Логи: "Устройство: …", "Программатор: …", "Порт … отключён",
   "COM-порты не найдены".
5. Обнови доступность "СТАРТ" при любом изменении выбора.

Готово когда: список портов совпадает с реальными COM-портами ПК,
обновление работает, отключение выбранного порта корректно сбрасывает выбор,
выбор переживает перезапуск.
```

---

## Промт 5 — лицензия

```
Шаг 5. Перенеси проверку лицензии 1:1 из Stat-STP-XV по
agent_brief/03_LICENSE.md.

Сделай:
1. Скопируй app/license.py из
   C:\Users\Vovanchic335\Desktop\POXV\Stat-STP-XV\app\license.py
   без изменения логики (статусы, порядок решений, кэш, grace 72 ч,
   parse_version/version_is_newer/parse_date, check_license не бросает
   исключений).
2. Таблица лицензий — отдельная («Доступ к ПО "XB" МТ»). Используются ТОЛЬКО
   столбцы A-D (Состояние, Срок действия, Название ПО, Версия ПО) с теми же
   индексами, что в референсе. Столбцы E-I (Защита MAC address PC,
   Идентификаторы устройства, Пароли БОГА, Пароли Админов, Роли) НЕ читать,
   НЕ логировать, НЕ показывать. Привязки по MAC нет, hwid.py не создавать.
3. Скопируй app/ui/dialogs.py (BaseDialog, GateDialog, UpdateDialog,
   _Worker) и адаптируй под новое приложение (APP_TITLE/VERSION из version,
   shield_pixmap из widgets).
4. В gui/main.py реализуй порядок запуска из брифа: логирование →
   QApplication → settings → check_license → UPDATE_REQUIRED →
   UpdateDialog/exit 0 → not allowed → GateDialog/exit 1 → MainWindow.
5. В левой колонке главного окна показывай статус лицензии:
   "Лицензия до DD.MM.YYYY · осталось N дн." (success),
   "Лицензия подтверждена по кэшу" (warning), иначе info.message (danger).

Проверь на подставных строках таблицы (без сети): OK, Выкл, просрочено,
новая версия, нет строки, пустой срок — как в 03_LICENSE.md, п. 3.11.

Готово когда: без service_account.json показывается GateDialog
"Не найден ключ доступа…" и выход; при OK открывается главное окно;
кэш работает; проверки из 3.11 проходят; содержимое столбцов E-I ни на что
не влияет.
```

---

## Промт 6 — обновление

```
Шаг 6. Перенеси автообновление 1:1 из Stat-STP-XV по
agent_brief/04_UPDATER.md.

Сделай:
1. Скопируй app/updater.py из
   C:\Users\Vovanchic335\Desktop\POXV\Stat-STP-XV\app\updater.py
   без изменения логики (Drive download + confirm/uuid, безопасная
   распаковка, подъём вложенной папки, install_update.bat cp866,
   detached-запуск, UpdateError, UpdateResult, run_update).
2. Убедись, что UpdateDialog показывает прогресс в МБ/процентах,
   по ошибке — красный текст и "Повторить", по успеху — accept + quit.
3. Проверь: из исходников файлы не заменяются, архив распаковывается,
   сообщение про git; ZIP с "../" отклоняется.

Готово когда: проверки из 04_UPDATER.md, п. 4.5 проходят;
в исходниках приложение не ломается; при ошибке сети остаётся живым.
```

---

## Промт 7 — полировка, тесты, документация

```
Шаг 7. Финализация по agent_brief/06_ACCEPTANCE.md.

Сделай:
1. scripts/smoke_test.py — все 8 групп проверок из 6.9, offscreen,
   без сети и железа, exit code 0/1, вывод "OK/FAIL: <проверка>".
2. scripts/render_shots.py — скриншоты light_main, dark_main, gate, update
   в %LOCALAPPDATA%\Firmware_RZA_XV\shots.
3. gui/README.md — запуск, структура, лицензия, обновление, данные
   (по образцу README Stat-STP-XV, но короче).
4. Убери все временные заглушки и QMessageBox-заглушки.
5. Пройди чек-лист 6.1–6.10 и приложи отчёт: что проверено, чем,
   что осталось незакрытым.
6. Заполни agent_brief/08_DECISIONS.md фактическими решениями
   (анимация обновления, автотаймер портов или нет, и т.п.).

Готово когда: smoke_test зелёный, скриншоты обеих тем приложены,
чек-лист закрыт, C-часть не изменена (git status чист по src/ include/
config/ tests/ lib/ CMakeLists.txt).
```

---

## Промт «быстрая проверка» (для заказчика, после любого шага)

```
Проверь текущее состояние GUI по agent_brief/06_ACCEPTANCE.md,
только разделы, относящиеся к уже сделанным шагам.

Не меняй код. Ответь таблицей:
| Пункт | Статус (OK/FAIL/не проверено) | Чем проверено | Что не так |
В конце — 3 самых важных исправления, если есть FAIL.
```
