# -*- coding: utf-8 -*-
"""Взаимодействие с сервером cheblab: авторизация, статистика серийных номеров,
генерация prod_info и key_grpx.

Перенесено из Firmware_OLD/imt_dev_init/bootloader/prodServer.py и адаптировано
для Python 3. URL-адреса и регулярные выражения оставлены без изменений.
Добавлены ретраи с экспоненциальным бэкоффом (Plan §8.1) при сетевых ошибках.
"""

from __future__ import annotations

import re
import time
import urllib.parse
from typing import Optional

import requests
from bs4 import BeautifulSoup

try:
    from . import config
except ImportError:
    import config

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/84.0.4147.105 Safari/537.36"
)


def _headers() -> dict[str, str]:
    return {"user-agent": USER_AGENT}


def _request_with_retry(
    session: requests.Session,
    method: str,
    url: str,
    **kwargs
) -> Optional[requests.Response]:
    """Выполнить HTTP запрос с ретраями и экспоненциальным бэкоффом."""
    last_exc = None
    for attempt in range(config.GDRIVE_MAX_RETRIES):
        try:
            resp = session.request(method, url, headers=_headers(), **kwargs)
            resp.raise_for_status()
            return resp
        except requests.RequestException as exc:
            last_exc = exc
            if attempt < config.GDRIVE_MAX_RETRIES - 1:
                delay = config.GDRIVE_RETRY_BASE_DELAY * (2 ** attempt)
                print(
                    u"\nПовтор запроса к cheblab (%d/%d) через %.1f сек..."
                    % (attempt + 2, config.GDRIVE_MAX_RETRIES, delay)
                )
                time.sleep(delay)
            else:
                print(u"\nОшибка соединения с cheblab: %s" % exc)
    if last_exc:
        print(u"\nПревышено число попыток соединения с cheblab")
    return None


def get_dev_type_name(dev_type_code: int) -> Optional[str]:
    for k, v in config.g_devices.items():
        if v["code"] == dev_type_code:
            return k
    return None


def download_file(url: str, local_dir: str) -> str:
    """Скачать файл по URL в local_dir. Возврат: имя файла."""
    local_filename = url.split("/")[-1]
    resp = _request_with_retry(requests.Session(), "GET", url, stream=True)
    if not resp:
        raise requests.ConnectionError("Download failed after retries")
    path = "%s/%s" % (local_dir, local_filename)
    with open(path, "wb") as f:
        for chunk in resp.iter_content(chunk_size=8192):
            f.write(chunk)
    return local_filename


def authorize(username: str, password: str) -> Optional[requests.Session]:
    """Авторизация на cheblab. Возврат: сессия с куками или None при ошибке."""
    datas = {
        "username": username,
        "password": password,
    }

    s = requests.Session()
    r = _request_with_retry(s, "GET", config.URL_LOGIN)
    if not r:
        return None
    csrf_token = r.cookies.get("csrftoken")
    if csrf_token:
        datas["csrfmiddlewaretoken"] = csrf_token
    loging = _request_with_retry(s, "POST", config.URL_LOGIN, data=datas)
    if not loging:
        return None
    soup = BeautifulSoup(loging.text, "html.parser")
    title = soup.title.string if soup.title else ""
    log_success_re = re.match(config.RE_LOGIN_SUCCESS_TITLE, title)
    if log_success_re is not None:
        return s
    else:
        print("Неправильные login или password")
        return None


def get_sn_stat(session: requests.Session, device: str) -> Optional[dict]:
    """Получить статистику серийных номеров для типа устройства."""
    r = _request_with_retry(session, "GET", config.URL_DEVUIDGEN)
    if not r:
        return None
    dev_name = config.g_devices[device]["name"]
    m = re.compile(
        r".+<td>" + dev_name + r"</td>.+?<td>([0-9]+)</td>.+?<td>([0-9]+)</td>",
        re.MULTILINE | re.DOTALL,
    ).match(r.text)
    if m is not None:
        return {"last": int(m.group(1)), "max": int(m.group(2))}
    return None


def generate_prod_info(
    session: requests.Session, device: str, serial_number: int | str, uid_str: str
) -> Optional[str]:
    """Запросить у сервера подписанный файл prod_info. Возврат: имя локального файла или None."""
    r = _request_with_retry(session, "GET", config.URL_DEVUIDGEN)
    if not r:
        return None
    datas = {
        "device_type": config.g_devices[device]["srv_device_type"],
        "serial_number": serial_number,
    }
    csrf_token = r.cookies.get("csrftoken")
    if csrf_token:
        datas["csrfmiddlewaretoken"] = csrf_token
    uid_filename = "dev_uid_" + uid_str + ".bin"
    file_path = "%s/%s" % (config.BIN_DIRNAME, uid_filename)
    files = {"dev_uid_file": (uid_filename, open(file_path, "rb"), "application/octet-stream")}
    try:
        p = _request_with_retry(session, "POST", config.URL_DEVUIDGEN_RESULT, data=datas, files=files)
    finally:
        files["dev_uid_file"][1].close()
    if not p:
        return None
    soup = BeautifulSoup(p.text, "html.parser")
    body_p = soup.body.p.string if soup.body and soup.body.p else ""
    success_re = re.match(
        config.RE_PRODINFO_GENERATION_SUCCESS_MSG, body_p, re.DOTALL
    )
    if success_re is not None:
        body_a = soup.body.a
        href = body_a["href"] if body_a and body_a.has_attr("href") else ""
        fname = download_file(urllib.parse.urljoin(config.URL_SERVER, href), config.BIN_DIRNAME)
        print(u"Сгенерирован файл информации о производстве: %s" % fname)
        return fname
    else:
        if re.findall(
            config.RE_DEVICE_ALREADY_CONFIGURED_MSG, body_p, re.DOTALL
        ):
            print(
                u"\n\nОШИБКА: Это устройство было прошито ранее, но не зарегестрировано в базе данных.\n Обратитесь к администратору БД."
            )
        else:
            print(
                u"При генерации файла информации о производстве возникла ошибка: %s"
                % body_p
            )
    return None


def generate_key_grpx(
    session: requests.Session, device: str, serial_number: int | str, uid_str: str
) -> Optional[str]:
    """Запросить у сервера файл ключей key_grpx. Возврат: имя локального файла или None."""
    r = _request_with_retry(session, "GET", config.URL_GRPXGEN)
    if not r:
        return None
    datas = {
        "device_type": config.g_devices[device]["srv_device_type"],
        "serial_number": serial_number,
    }
    csrf_token = r.cookies.get("csrftoken")
    if csrf_token:
        datas["csrfmiddlewaretoken"] = csrf_token
    uid_filename = "dev_info_" + uid_str + ".bin"
    file_path = "%s/%s" % (config.BIN_DIRNAME, uid_filename)
    files = {"dev_info_file": (uid_filename, open(file_path, "rb"), "application/octet-stream")}
    try:
        p = _request_with_retry(session, "POST", config.URL_GRPXGEN_RESULT, data=datas, files=files)
    finally:
        files["dev_info_file"][1].close()
    if not p:
        return None
    soup = BeautifulSoup(p.text, "html.parser")
    body_p = soup.body.p.string if soup.body and soup.body.p else ""
    success_re = re.match(
        config.RE_GRPXGEN_GENERATION_SUCCESS_MSG, body_p, re.DOTALL
    )
    if success_re is not None:
        body_a = soup.body.a
        href = body_a["href"] if body_a and body_a.has_attr("href") else ""
        fname = download_file(urllib.parse.urljoin(config.URL_SERVER, href), config.BIN_DIRNAME)
        print(u"Сгенерирован файл ключей: %s" % fname)
        return fname
    else:
        print(
            u"При генерации файла ключей возникла ошибка: %s" % body_p
        )
    return None


__all__ = [
    "USER_AGENT",
    "authorize",
    "get_sn_stat",
    "generate_prod_info",
    "generate_key_grpx",
    "download_file",
    "get_dev_type_name",
]
