# 00 — Диагноз: ПО не прошивает устройства (21.12.2026)

> Документ написан по результатам разбора логов заказчика
> (`Logs_21.12.2026/`) и кода `gui/`. Здесь **только факты и доказательства**,
> без плана действий — план в `01_TASK.md`.

## Кратко

Переход на Python 3 **не сломал код загрузчика** — сам загрузчик на Python 3
работает. Сломалось **три других места**, и они складываются в ровно тот
поведение, что видит заказчик:

| # | Что сломано | Следствие глазами заказчика |
|---|---|---|
| **1** | В `flasher.py` в качестве интерпретатора подпроцесса берётся `sys.executable`, а в exe-сборке это сам GUI-exe | Каждое нажатие «СТАРТ» запускает **ещё одно окно программы** вместо загрузчика |
| **2** | `main_window.py` содержит `NameError` в `hide_serial_panel()` | Исключение в обработчике завершения → UI **не возвращается в исходное состояние**, прогресс замирает на 0% |
| **3** | В бандл не попали зависимости бэкенда (`pyserial`, `bs4`, `lxml`, `pyaes`, `ecdsa`) и нет Python-рантайма | Даже если запустить загрузчик принудительно — он **не сможет открыть COM-порт** и скачать прошивку |

Ни одно из этих мест **не покрыто тестами**: smoke-тесты проверяют только
импорты модулей и разбор аргументов, но ни разу не запускают
`flasher_backend/main.py` как отдельный процесс.

---

## Доказательство 1. «Новое окно» = GUI запускает сам себя

### Что видно в логах

Каждая сессия прошивки (их 26 за 10 минут — 12:48:24 … 12:58:36) начинается
одинаково:

```
[12:54:10] [info] === Сессия прошивки началась ===
[12:54:10] [info] 2026-12-21 12:54:10 | INFO | root | === Firmware RZA XV 0.6.2 started ===
[12:54:10] [info] main.py:58: DeprecationWarning: Enum value 'Qt::ApplicationAttribute.AA_EnableHighDpiScaling' ...
[12:54:10] [info]   log = logging.getLogger(__name__)
[12:54:10] [info] main.py:59: DeprecationWarning: Enum value 'Qt::ApplicationAttribute.AA_UseHighDpiPixmaps' ...
[12:54:10] [info]   gdrv: Optional[gdrive.GDrive] = None
```

Строка `=== Firmware RZA XV 0.6.2 started ===` — это **лог самого GUI**, а не
загрузчика. Она печатается в `gui/main.py::_configure_logging()`. Загрузчик
(`flasher_backend/main.py`) такой строки не выводит никогда — у него первый
вывод это `***** Настройка устройств ООО НПП Микропроцессорные технологии *****`.

### Где именно код

`gui/app/flasher.py`, `resolve_python3()` (строки 69–76):

```python
def resolve_python3(settings) -> Path:
    """Интерпретатор Python 3: настройка → env → sys.executable."""
    if getattr(settings, "python3_path", ""):
        return Path(settings.python3_path)
    env_path = os.environ.get("FIRMWARE_RZA_PYTHON3")
    if env_path:
        return Path(env_path)
    return Path(sys.executable)          # ← вот здесь корень
```

И использование (строки 259–287):

```python
python_path = resolve_python3(settings)
...
proc.setProgram(str(python_path))        # ← в exe это путь САМОГО GUI-exe
args = ["-u", "main.py", "-p", port, ...]
proc.start()
```

### Почему это даёт «новое окно»

`settings.json` заказчика (из приложенных логов):

```
python3_path = ''        ← пусто
bootloader_dir = ''      ← пусто
```

Значит срабатывает фолбэк `sys.executable`. В source-режиме
(`python main.py`) это `C:\...\python.exe` — работает. В **frozen-сборке**
(PyInstaller, `--windowed`) `sys.executable` — это
`Firmware_RZA_XV.exe`, то есть **сам GUI**. Qt запускает копию GUI, она
проходит лицензию, открывает новое окно и ждёт нажатия «СТАРТ» уже в нём.
Отсюда рекурсия: новое окно → СТАРТ → третье окно.

Это ровно то, что заказчик описал словами: *«прошивка доходит до чего-то с
надписью гугл и открывается НОВОЕ окно прошивки. Если в новом окне нажать на
СТАРТ — открывается уже третье окно»*.

### Дополнительное доказательство — строка с «гуглом»

Заказчик сказал «доходит до чего-то с надписью гугл». Это **не** вывод
загрузчика про Google Диск. Это `DeprecationWarning` от PySide6:

```
main.py:58: DeprecationWarning: Enum value 'Qt::ApplicationAttribute.AA_EnableHighDpiScaling' ...
```

`AA_EnableHighDpiScaling` / `AA_UseHighDpiPixmaps` — атрибуты **Qt**, которые
`gui/main.py` выставляет в `_setup_high_dpi()`. Строка обрывается на «…» и в
логе выглядит как обрывок. Заказчик принял его за «что-то с гуглом».

### Побочный артефакт: строка `gdrv: Optional[gdrive.GDrive] = None`

После каждого предупреждения в лог попадает строка исходного кода — и вот
здесь возникает **конфликт имён**:

| Что в логе | Откуда на самом деле |
|---|---|
| `main.py:58: DeprecationWarning: ... AA_EnableHighDpiScaling` | `gui/main.py:58` — `QApplication.setAttribute(...)` |
| `  log = logging.getLogger(__name__)` | `flasher_backend/main.py:58` |
| `main.py:59: DeprecationWarning: ... AA_UseHighDpiPixmaps` | `gui/main.py:59` — `QApplication.setAttribute(...)` |
| `  gdrv: Optional[gdrive.GDrive] = None` | `flasher_backend/main.py:59` |

Текст предупреждения называет Qt-атрибуты, которые выставляет **только
GUI** (`gui/main.py`, `_setup_high_dpi()`), а строка кода рядом — из
**другого** `main.py` (бэкенда). Оба файла называются `main.py`, и подсистема
показа исходника при разборе предупреждений взяла строку не из того файла.

**Отсюда прямой вывод для разбора:** в логе прошивки перемешаны сообщения
двух разных процессов, и по строке `gdrv: ...` нельзя судить, запускался ли
бэкенд. Судить можно только по `=== Firmware RZA XV 0.6.2 started ===` —
этого строка в логе есть **всегда**, значит GUI-процесс поднимался каждый раз.

> **Важно:** сами по себе эти предупреждения прошивку не ломают. Но они
> (а) маскируют настоящую картину и (б) вводят в заблуждение при разборе —
> заказчик принял `Qt::ApplicationAttribute` за «что-то с надписью гугл».

### Ещё одно предупреждение, найденное при разборе

При запуске бэкенда **напрямую как скрипта** Python 3.15 выдаёт:

```
app/flasher_backend/main.py:39: ImportWarning: can't resolve package from
__spec__ or __package__, falling back on __name__ and __path__
  from . import config
```

Это следствие конструкции `try: from . import config / except ImportError:` —
при прямом запуске скрипта пакет не резолвится. Само по себе безвредно
(фолбэк срабатывает), но **мусорит лог** и должно быть убрано — см.
Задачу 5 в `01_TASK.md`.

---

## Доказательство 2. `NameError` — прогресс замирает

### Что видно в логах

Из 26 сессий в **8** в конце стоит одинаковый трейсбек:

```
[12:55:21] [error] Traceback (most recent call last):
[12:55:21] [info]   File "app\ui\main_window.py", line 1536, in _on_flasher_finished
[12:55:21] [info]   File "app\ui\main_window.py", line 1141, in _set_flashing_ui
[12:55:21] [info]   File "app\ui\main_window.py", line 549, in hide_serial_panel
[12:55:21] [info] NameError: name 'hint' is not defined. Did you mean: 'int'?
```

### Где именно код

`gui/app/ui/main_window.py`, строки 547–549:

```python
def hide_serial_panel(self) -> None:
    self.serial_panel.setVisible(False)
    self.serial_hint.setText(hint)        # ← 'hint' нигде не определён
```

Метод вызывается из `_set_flashing_ui(False)` (строка 1141), который в свою
очередь вызывается из `_on_flasher_finished()` (строка 1536) — то есть из
**самого главного обработчика завершения прошивки**.

### Почему прогресс не движется

Цепочка обрыва:

```
процесс завершился
  → _on_flasher_finished()
      → _set_flashing_ui(False)
          → hide_serial_panel()   ← NameError
```

Исключение вылетает **в середине** `_set_flashing_ui(False)`, до того как
выполнены строки после `hide_serial_panel()`:

```python
self.center.hide_operator_banner()
self.center.hide_serial_panel()      # ← здесь падаем
self._serial_timer.stop()            # ← не выполняется
if self._log_was_expanded:
    self.center.log_panel.set_expanded(True)   # ← не выполняется
```

Дальше в `_on_flasher_finished()` **тоже** не выполняется:

```python
self._set_flashing_ui(False)
self._update_start_enabled()         # ← не выполняется: START не разблокируется
if success: ... else: ...            # ← не выполняется: нет ни успеха, ни ошибки
```

Итог для оператора: кольцо замирает на 0%, кнопка «СТАРТ» неактивна,
красный баннер «Отменить прошивку» висит, в логе — тишина. При этом
**подпроцесс уже мёртв**. Ровно то, что заказчик описал: *«старое встаёт и
прогресс не движется»*.

### Почему в остальных 18 сессиях трейсбека нет

В тех сессиях процесс, скорее всего, не доходил до `finished` штатно (окно
закрывалось оператором) либо `hide_serial_panel()` вызывался раньше и уже
успевал отработать. Но баг детерминированный: **при любом штатном завершении
обработчик падает**.

---

## Доказательство 3. Бандл не содержит ни рантайма, ни зависимостей

### Что проверено на диске

Бандл: `C:\Users\Vovanchic335\Desktop\POXV\Firmware_RZA_XV_TEST_BUNDLE\Firmware_RZA_XV\`

```
Firmware_RZA_XV.exe
_internal/          ← только PySide6 + googleapiclient + dist-info
esp32_fw/
esptool/
flasher_backend/    ← 8 .py + client_secrets1.json + bin/
service_account.json
```

Поиск `python*.exe` во всём бандле — **ничего не найдено**.

Зависимости бэкенда в `_internal/`:

| Модуль | Нужен бэкенду | Есть в `_internal` |
|---|---|---|
| `serial` (pyserial) | да, `main.py` импортирует на строке 34 | **нет** |
| `bs4` | да, `prodServer.py` | **нет** |
| `lxml` | да (hidden-import в `build_exe.ps1`) | **нет** |
| `pyaes`, `ecdsa` | да, `esptool` | **нет** |
| `googleapiclient` | да | есть |
| `google.oauth2`, `google.auth` | да | только `dist-info`, не проверено |

### Почему это критично

`build_exe.ps1` объявляет `--hidden-import` для всех этих модулей, но
`hidden-import` работает только для модулей, **импортируемых из кода, который
попадает в сборку**. Бэкенд лежит рядом с exe как **обычные `.py`-файлы**
(`flasher_backend/`) и в сборку PyInstaller не входит вообще — он
предназначен запускаться внешним интерпретатором. Значит `hidden-import`
для него бесполезен: PyInstaller положил эти модули в сборку GUI, где они
не нужны, а внешнему интерпретатору они недоступны.

Итог: даже если починить `resolve_python3()` и указать на реальный
`python.exe`, загрузчик упадёт на `import serial` — а если повезёт и
пройдёт импорт, не сможет аутентифицироваться в Google Диске.

### Что говорит `BUNDLE_README.txt`

Инструкция для рабочего ПК всё ещё старая (эпоха Python 2.7):

```
1. Python 2.7 по пути C:\Python27\python.exe — нужен ТОЛЬКО старому загрузчику
   и esptool (GUI-exe работает без Python).
```

Про Python 3 там нет ничего. Заказчик на рабочем ПК, скорее всего, не знает,
куда класть Python 3.

---

## Что НЕ сломано (важно, чтобы агент этого не ломал)

Проверено запуском на машине разработчика:

1. **Сам бэкенд на Python 3 работает.**
   `python app/flasher_backend/main.py --help` отрабатывает штатно, выдаёт
   корректный `usage` со всеми 7 профилями устройств.
   `import main` проходит без ошибок.

2. **Бэкенд доходит до интерактивного приглашения.**
   Запуск `python app/flasher_backend/main.py -p COM99 -d altey01_base
   --user x --pwd y` выводит:
   ```
   ***** Настройка устройств ООО НПП Микропроцессорные технологии *****
   Начинаем прошивку устройства "Алтей-01" ?
   (для подтверждения нажмите 'Y')
   ```
   и корректно блокируется на `input()` — именно так и задумано. Патч
   `readchar` действительно больше не нужен.

3. **Проверка ST-Link у заказчика работает** — это отдельный код
   (`_check_stm32`), она не зависит от трёх багов выше. Заказчик это
   подтвердил: *«Проверка STlink при этом работает успешно и находит
   программатор»*.

4. **Протокол прошивки, маркеры стадий, retry-логика** — не тронуты.

> **Вывод:** чинить надо не загрузчик, а «мост» между GUI и загрузчиком
> (`flasher.py`), обработчик завершения в UI и состав бандла.

---

## Почему это не поймали тесты

`gui/scripts/smoke_test.py` — 17 проверок, `gui/scripts/flasher_smoke_test.py`
— ещё несколько групп. Все они проверяют:

- константы в `config.py`;
- кадры XMODEM/YMODEM, CRC;
- парсер строк `bootloader_svc`;
- **импорты модулей** (`check("config импортируется", config is not None)`);
- разбор аргументов командной строки.

**Ни одна проверка не запускает `flasher_backend/main.py` как отдельный
процесс** и ни одна не проверяет, что `resolve_python3()` в frozen-режиме
указывает на настоящий интерпретатор. Между тем именно там и сломалось.

`Progres.md` §23 это честно фиксирует: *«Следующий шаг: офлайн-тест запуска
`flasher_backend/main.py` через Python 3»* — этот шаг **не был сделан**, и
сборка ушла на железо без него.

---

## Сводная таблица дефектов

| ID | Файл | Строки | Дефект | Тяжесть |
|---|---|---|---|---|
| **B1** | `app/flasher.py` | 69–76 | `resolve_python3()` возвращает `sys.executable` → в exe это сам GUI | **Блокирующая** |
| **B2** | `app/ui/main_window.py` | 547–549 | `NameError: name 'hint' is not defined` в `hide_serial_panel()` | **Блокирующая** |
| **B3** | бандл / `build_exe.ps1` | — | Нет Python-рантайма и зависимостей бэкенда в доставке | **Блокирующая** |
| B4 | `app/laurel.py` | 128, 145 | `time.sleep()` при не импортированном `time` → `NameError` в ретраях ESP32 | Высокая |
| B5 | `app/ui/main_window.py` | 559–625 | Дубли методов `hide_serial_display`, `_position_serial_display`, `resizeEvent` | Средняя |
| B6 | `app/ui/widgets.py` | 972, 988 | `Palette` не определён в аннотациях сигнатур | Низкая |
| B7 | `flasher_backend/gdrive.py` | 147 | `get_file_by_template` в `__all__`, но не определён | Низкая |
| B8 | `flasher_backend/stlink.py` | 28 | `APP_PATH` указывает на несуществующий `../bootloader` | Низкая |
| B9 | `BUNDLE_README.txt` | — | Инструкция требует Python 2.7, про Python 3 ничего | Средняя |
| B10 | `gui/README.md` | — | Описывает эпоху Python 2.7, нет `flasher_backend` | Средняя |
| B11 | `Progres.md` | — | Два раздела «## 22», сбит порядок разделов | Низкая |
| B12 | `Plan.md` | — | §1.5/§6 описывают Python 2.7 + патч readchar как актуальные | Средняя |
| B13 | `settings.json` | — | Пароль cheblab открытым текстом; он же передаётся в `argv` | Безопасность |

> B4 — это тот же класс бага, что B2: обращение к имени, которого нет в
> модуле. Проявится только на железе при первой неудачной попытке связи с
> ESP32, поэтому «тихо» до живого теста и не проявился.

---

## Что делать

Порядок исправлений и критерии приёмки — в `01_TASK.md`.
Промты для исполнителя — в `02_PROMPTS.md`.