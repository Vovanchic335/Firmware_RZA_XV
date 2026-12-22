# 04. Автообновление (1:1 как в Stat-STP-XV)

Источник: `C:\Users\Vovanchic335\Desktop\POXV\Stat-STP-XV\app\updater.py`.
Переносится **без изменения логики**; меняются только константы из `version.py`.

---

## 4.1 Схема

1. Скачать ZIP по постоянному `UPDATE_DRIVE_FILE_ID` с Google Drive
   (`https://drive.usercontent.google.com/download?id=…&export=download`)
   в `%LOCALAPPDATA%\Firmware_RZA_XV\updates\`.
2. Если Drive вернул HTML-страницу подтверждения — вытащить `confirm`/`uuid`
   и повторить запрос. Если снова HTML — `UpdateError`
   («файл недоступен по прямой ссылке или требует подтверждения вручную»).
3. Распаковать в чистый `updates/staging` с защитой от path traversal
   (`..` в именах → `UpdateError`).
4. Если внутри одна папка — поднять её содержимое наверх (Drive так умеет).
5. Сформировать `updates/install_update.bat` (кодировка **cp866**):
   ждёт завершения PID текущего процесса, затем
   `xcopy staging\* <папка exe>\ /E /Y /I /R`, запускает exe, удаляет себя.
6. Запустить bat отсоединённым процессом
   (`DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP`), вернуть результат.
7. Приложение закрывается (`QGuiApplication.quit()` из `UpdateDialog`).

## 4.2 Ограничения

- Из исходников (`python main.py`, `paths.is_frozen() == False`) замена файлов
  **не выполняется**: архив распаковывается, возвращается сообщение
  «Обновление из исходников не выполняется: архив распакован в … Обновите
  репозиторий через git».
- Пустой архив (0 файлов) → `UpdateError`.
- Ошибки сети/диска → `UpdateError` с человекочитаемым текстом.
- Прогресс: `progress(name, done, total)`; в диалоге — проценты, если
  известен `Content-Length`, иначе бегущая полоса и «скачано X МБ».

## 4.3 API (сохранить)

```python
class UpdateError(Exception): ...
@dataclass(slots=True)
class UpdateResult:
    archive: Path
    staging: Path
    files: list[str]
    applied: bool = False
    message: str = ""

def download_update(progress=None) -> Path
def extract_update(archive: Path) -> Path
def list_files(staging: Path) -> list[str]
def install(result: UpdateResult) -> UpdateResult
def run_update(progress=None, apply=True) -> UpdateResult
```

`ProgressCallback = Callable[[str, int, int], None]`.
`USER_AGENT` оставить прежним формата
`Mozilla/5.0 (Windows NT 10.0; Win64; x64) …-Updater`.

## 4.4 Требования к ZIP

Архив обновления — содержимое папки `gui/` **без** вложенного `gui/`:

```
main.py
app/...
assets/shield.png
requirements.txt
```

`xcopy` копирует поверх; удалённые в новой версии файлы не удаляются —
это известное ограничение, зафиксировать в `08_DECISIONS.md`.

## 4.5 Проверки (без сети)

1. `extract_update()` на нормальном ZIP → файлы на месте, `list_files()`
   возвращает отсортированный список.
2. ZIP с записью `../evil.txt` → `UpdateError`.
3. ZIP с единственной вложенной папкой → содержимое поднято наверх.
4. `install()` при `is_frozen() == False` → `applied is False`,
   сообщение про исходники, файлы не тронуты.
5. `run_update(apply=False)` на подменённом `download_update` → `UpdateResult`
   с непустым `files`.
