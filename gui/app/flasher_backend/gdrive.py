# -*- coding: utf-8 -*-
"""Работа с Google Диском: скачивание файлов прошивок по шаблонам.

Перенесено из Firmware_OLD/imt_dev_init/bootloader/gdrive.py и адаптировано
для Python 3. Вместь устаревшего PyDrive используется google-api-python-client
+ google-auth. Добавлены ретраи с экспоненциальным бэкоффом (Plan §8.1,
пункт 1) при ssl.SSLEOFError и других сетевых ошибках.
"""

from __future__ import annotations

import fnmatch
import time
from pathlib import Path
from typing import Optional

from google.oauth2.service_account import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

try:
    from . import config
except ImportError:
    import config

log = None  # будет установлено из main через logging.getLogger(__name__)

SCOPES = ["https://www.googleapis.com/auth/drive"]


class GDriveError(Exception):
    pass


class GDrive:
    """Клиент Google Drive с ретраями при сетевых ошибках."""

    def __init__(self) -> None:
        self._service = None

    def authenticate(self, json_file: str | Path) -> None:
        """Аутентификация через сервисный аккаунт Google."""
        creds = Credentials.from_service_account_file(str(json_file), scopes=SCOPES)
        self._service = build("drive", "v3", credentials=creds, cache_discovery=False)

    def _get_children(self, root_folder_id: str) -> list[dict]:
        """Получить список файлов в папке (sharedRoot или по ID)."""
        if root_folder_id == "sharedRoot":
            query = "sharedWithMe=true and trashed=false"
            results = (
                self._service.files()
                .list(q=query, fields="files(id, name)", supportsAllDrives=True, includeItemsFromAllDrives=True)
                .execute(num_retries=config.GDRIVE_MAX_RETRIES)
            )
        else:
            query = "'%s' in parents and trashed=false" % root_folder_id
            results = (
                self._service.files()
                .list(q=query, fields="files(id, name)", supportsAllDrives=True, includeItemsFromAllDrives=True)
                .execute(num_retries=config.GDRIVE_MAX_RETRIES)
            )
        return results.get("files", [])

    def get_folder_id(self, root_folder_id: str, root_folder_title: str) -> Optional[str]:
        file_list = self._get_children(root_folder_id)
        for fil in file_list:
            if fil["name"] == root_folder_title:
                return fil["id"]
        return None

    def get_dir_files(self, root_folder_id: str, path_str: str) -> Optional[list[dict]]:
        """Рекурсивно пройти по пути и вернуть список файлов в конечной папке."""
        file_list = self._get_children(root_folder_id)
        if path_str == "":
            return file_list
        sp = path_str.split("/", 1)
        if len(sp) == 1:
            sp.append("")
        for fil in file_list:
            if fil["name"] == sp[0]:
                return self.get_dir_files(fil["id"], sp[1])
        return None

    def get_matching_file_list(self, path_str: str) -> list[dict]:
        """Найти файлы по маске (шаблону) в указанной папке."""
        [path, name] = path_str.rsplit("/", 1)
        dir_files = self.get_dir_files("sharedRoot", path)
        out_list: list[dict] = []
        for fil in dir_files:
            if fnmatch.fnmatch(fil["name"], name):
                out_list.append(fil)
        return out_list

    def _download_file_with_retry(self, file_id: str, local_path: str | Path) -> None:
        """Скачать файл с ретраями при HttpError (SSL обрыв и т.п.)."""
        from googleapiclient.http import MediaIoBaseDownload
        import io

        request = self._service.files().get_media(fileId=file_id)
        fh = io.FileIO(str(local_path), "wb")
        downloader = MediaIoBaseDownload(fh, request)

        done = False
        last_exc = None
        for attempt in range(config.GDRIVE_MAX_RETRIES):
            try:
                while not done:
                    status, done = downloader.next_chunk(num_retries=config.GDRIVE_MAX_RETRIES)
                return
            except HttpError as exc:
                last_exc = exc
                if attempt < config.GDRIVE_MAX_RETRIES - 1:
                    delay = config.GDRIVE_RETRY_BASE_DELAY * (2 ** attempt)
                    print(
                        u"\nПовтор скачивания с Google Диска (%d/%d) через %.1f сек..."
                        % (attempt + 2, config.GDRIVE_MAX_RETRIES, delay)
                    )
                    time.sleep(delay)
                else:
                    raise
            except Exception as exc:
                last_exc = exc
                if attempt < config.GDRIVE_MAX_RETRIES - 1:
                    delay = config.GDRIVE_RETRY_BASE_DELAY * (2 ** attempt)
                    print(
                        u"\nПовтор скачивания с Google Диска (%d/%d) через %.1f сек..."
                        % (attempt + 2, config.GDRIVE_MAX_RETRIES, delay)
                    )
                    time.sleep(delay)
                else:
                    raise
        if last_exc:
            raise last_exc

    def get_file_by_template(self, template: str) -> Optional[str]:
        """Найти файл по шаблону, скачать в bin/, вернуть локальный путь."""
        files = self.get_matching_file_list(template)
        if len(files) == 1:
            print(u"\n Получаем файл %s с гугд-диска" % files[0]["name"])
            local_path = config.BIN_DIRNAME + "/%s" % files[0]["name"]
            self._download_file_with_retry(files[0]["id"], local_path)
            return local_path
        else:
            return None


__all__ = [
    "GDrive",
    "GDriveError",
    "SCOPES",
    "get_file_by_template",
]
