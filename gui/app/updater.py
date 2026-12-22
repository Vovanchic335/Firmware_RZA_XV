"""Автообновление через Google Drive.

Схема:
    1. Скачиваем архив по постоянному id файла на Drive в каталог updates.
    2. Распаковываем в updates/staging.
    3. Пишем батник, который ждёт завершения процесса, заменяет файлы и
       запускает приложение снова.
    4. Запускаем батник и выходим.

Для запуска из исходников (не exe) замена файлов не производится: там
«обновление» означает git pull, поэтому только распаковываем и сообщаем путь.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import requests

from app import paths
from app.version import APP_NAME, UPDATE_DRIVE_FILE_ID

log = logging.getLogger(__name__)

DOWNLOAD_URL = "https://drive.usercontent.google.com/download"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) FirmwareRZAXV-Updater"

ProgressCallback = Callable[[str, int, int], None]


class UpdateError(Exception):
    """Обновление не удалось."""


@dataclass(slots=True)
class UpdateResult:
    archive: Path
    staging: Path
    files: list[str]
    applied: bool = False
    message: str = ""


def _filename_from_headers(headers: dict[str, str]) -> str:
    disposition = headers.get("Content-Disposition", "")
    marker = 'filename="'
    if marker in disposition:
        name = disposition.split(marker, 1)[1].split('"', 1)[0].strip()
        if name:
            return name
    return "update.zip"


def _extract_attr(page: str, marker: str) -> str | None:
    if marker not in page:
        return None
    return page.split(marker, 1)[1].split('"', 1)[0] or None


def _is_html(response: requests.Response) -> bool:
    return "text/html" in response.headers.get("Content-Type", "")


def _resolve_request(session: requests.Session) -> requests.Response:
    """Для крупных файлов Drive отдаёт страницу-предупреждение вместо файла."""
    params = {"id": UPDATE_DRIVE_FILE_ID, "export": "download"}
    response = session.get(
        DOWNLOAD_URL, params=params, stream=True, timeout=60, allow_redirects=True
    )
    if not _is_html(response):
        return response

    page = response.text
    response.close()

    token = _extract_attr(page, 'name="confirm" value="')
    if token is None and "confirm=t" in page:
        token = "t"
    if token:
        params["confirm"] = token
    uuid_value = _extract_attr(page, 'name="uuid" value="')
    if uuid_value:
        params["uuid"] = uuid_value

    retry = session.get(
        DOWNLOAD_URL, params=params, stream=True, timeout=60, allow_redirects=True
    )
    if _is_html(retry):
        retry.close()
        raise UpdateError(
            "Google Drive отказал в скачивании: файл недоступен по прямой ссылке "
            "или требует подтверждения вручную."
        )
    return retry


def download_update(progress: ProgressCallback | None = None) -> Path:
    """Скачивает архив обновления. Возвращает путь к файлу."""
    target_dir = paths.updates_dir()
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    try:
        response = _resolve_request(session)
    except requests.RequestException as exc:
        raise UpdateError(f"Нет связи с Google Drive: {exc}") from exc

    target = target_dir / _filename_from_headers(dict(response.headers))
    total = int(response.headers.get("Content-Length") or 0)
    downloaded = 0

    try:
        with target.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=256 * 1024):
                if not chunk:
                    continue
                handle.write(chunk)
                downloaded += len(chunk)
                if progress:
                    progress(target.name, downloaded, total)
    except requests.RequestException as exc:
        target.unlink(missing_ok=True)
        raise UpdateError(f"Скачивание прервано: {exc}") from exc
    finally:
        response.close()

    if downloaded == 0:
        target.unlink(missing_ok=True)
        raise UpdateError("Получен пустой файл обновления")

    log.info("Архив обновления сохранён: %s (%d байт)", target, downloaded)
    return target


def extract_update(archive: Path) -> Path:
    """Распаковывает архив в чистый staging."""
    if not zipfile.is_zipfile(archive):
        raise UpdateError("Файл обновления не является ZIP-архивом")

    staging = paths.updates_dir() / "staging"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True, exist_ok=True)

    root = staging.resolve()
    try:
        with zipfile.ZipFile(archive) as zf:
            for member in zf.infolist():
                destination = (staging / member.filename).resolve()
                if root not in destination.parents and destination != root:
                    raise UpdateError(f"Архив содержит недопустимый путь: {member.filename}")
            zf.extractall(staging)
    except zipfile.BadZipFile as exc:
        raise UpdateError("Архив повреждён") from exc

    # Drive иногда кладёт содержимое в одну вложенную папку — поднимаем её наверх.
    entries = [p for p in staging.iterdir() if not p.name.startswith("__MACOSX")]
    if len(entries) == 1 and entries[0].is_dir():
        inner = entries[0]
        for item in inner.iterdir():
            shutil.move(str(item), str(staging / item.name))
        inner.rmdir()

    return staging


def list_files(staging: Path) -> list[str]:
    return sorted(p.name for p in staging.rglob("*") if p.is_file())


def _write_installer_bat(staging: Path, target: Path, exe_name: str) -> Path:
    script = paths.updates_dir() / "install_update.bat"
    body = f"""@echo off
chcp 866 >nul
setlocal
set "WAIT_PID={os.getpid()}"
:loop
tasklist /FI "PID eq %WAIT_PID%" 2>nul | findstr /R "\\<%WAIT_PID%\\>" >nul
if not errorlevel 1 (
    timeout /t 1 /nobreak >nul
    goto loop
)
xcopy "{staging}\\*" "{target}\\" /E /Y /I /R >nul 2>&1
start "" "{target}\\{exe_name}"
del "%~f0"
"""
    script.write_text(body, encoding="cp866")
    return script


def install(result: UpdateResult) -> UpdateResult:
    """Заменяет файлы и перезапускает приложение."""
    if not paths.is_frozen():
        result.applied = False
        result.message = (
            "Обновление из исходников не выполняется: архив распакован в "
            f"{result.staging}. Обновите репозиторий через git."
        )
        return result

    target = paths.app_root()
    exe_name = Path(sys.executable).name
    script = _write_installer_bat(result.staging, target, exe_name)

    detached = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(  # noqa: S603 — путь к нашему собственному батнику
        ["cmd", "/c", str(script)],
        cwd=str(paths.updates_dir()),
        creationflags=detached,
        close_fds=True,
    )
    result.applied = True
    result.message = f"Установщик запущен, {APP_NAME} будет закрыт"

    # ВАЖНО: выходим из процесса, чтобы батник мог дождаться завершения PID
    # и скопировать файлы. sys.exit(0) корректно завершает Qt event loop.
    sys.exit(0)


def run_update(progress: ProgressCallback | None = None, apply: bool = True) -> UpdateResult:
    """Полный цикл: скачать, распаковать, установить."""
    archive = download_update(progress)
    staging = extract_update(archive)
    result = UpdateResult(
        archive=archive, staging=staging, files=list_files(staging), message="Загружено"
    )
    if not result.files:
        raise UpdateError("Архив обновления пуст")
    return install(result) if apply else result
