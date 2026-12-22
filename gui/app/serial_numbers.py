from __future__ import annotations

"""Серийные номера устройств с cheblab (реестр /device_view).

GUI повторяет логин старого prodServer и читает реестр устройств:
тип / серийный номер / дата прошивки. Нужен для автоматики ввода номера:
последние 10 номеров по дате изменения проверяются на строгую
последовательность, следующий считается от последнего по дате + 1
(максимум в сводной статистике сервера засорён историческими опечатками,
например 232690 при нормальном последнем 24329, и не используется).
"""

import datetime as dt
import logging
import re
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

CHEBLAB_BASE = "http://cheblab.com:88"

_MONTHS = {
    "января": 1, "февраля": 2, "марта": 3, "апреля": 4,
    "мая": 5, "июня": 6, "июля": 7, "августа": 8,
    "сентября": 9, "октября": 10, "ноября": 11, "декабря": 12,
}
_DATE_RE = re.compile(r"(\d{1,2})\s+([а-яё]+)\s+(\d{4})\s+г\.\s+(\d{1,2}):(\d{2})", re.IGNORECASE)


class SerialsError(Exception):
    """Не удалось получить номера с cheblab."""


@dataclass(frozen=True, slots=True)
class SerialRecord:
    serial: int
    when: dt.datetime | None
    raw_date: str = ""


def parse_registry_date(raw: str) -> dt.datetime | None:
    """«10 декабря 2026 г. 9:05» -> datetime. Не разобрано -> None."""
    m = _DATE_RE.search(str(raw or ""))
    if not m:
        return None
    day, month_name, year, hour, minute = m.groups()
    month = _MONTHS.get(month_name.casefold())
    if month is None:
        return None
    try:
        return dt.datetime(int(year), month, int(day), int(hour), int(minute))
    except ValueError:
        return None


def _login(session: requests.Session, user: str, password: str) -> None:
    try:
        page = session.get(f"{CHEBLAB_BASE}/accounts/login/", timeout=30)
        page.raise_for_status()
    except requests.RequestException as exc:
        raise SerialsError(f"Нет связи с cheblab: {exc}") from exc
    soup = BeautifulSoup(page.text, "html.parser")
    csrf = soup.find("input", {"name": "csrfmiddlewaretoken"})
    token = csrf.get("value") if csrf else ""
    try:
        resp = session.post(
            f"{CHEBLAB_BASE}/accounts/login/",
            data={"username": user, "password": password, "csrfmiddlewaretoken": token},
            headers={"Referer": f"{CHEBLAB_BASE}/accounts/login/"},
            timeout=30,
        )
        resp.raise_for_status()
    except requests.RequestException as exc:
        raise SerialsError(f"Ошибка входа на cheblab: {exc}") from exc
    title = ""
    soup = BeautifulSoup(resp.text, "html.parser")
    if soup.title and soup.title.string:
        title = soup.title.string
    if "Настройка загрузчиков" not in title:
        raise SerialsError("Не удалось войти на cheblab (логин или пароль неверны)")


def fetch_recent(user: str, password: str, device_name: str, want: int = 10, max_pages: int = 12) -> list[SerialRecord]:
    """Свежие записи реестра по типу устройства, новые первыми.

    Идёт по страницам /device_view (реестр отдаётся от новых к старым)
    и останавливается, как только наберется want записей нужного типа.
    """
    session = requests.Session()
    _login(session, user, password)

    records: list[SerialRecord] = []
    for page_no in range(1, max_pages + 1):
        try:
            resp = session.get(f"{CHEBLAB_BASE}/device_view", params={"page": page_no}, timeout=30)
            resp.raise_for_status()
        except requests.RequestException as exc:
            raise SerialsError(f"Не удалось прочитать реестр устройств: {exc}") from exc
        soup = BeautifulSoup(resp.text, "html.parser")
        found_on_page = 0
        for row in soup.find_all("tr"):
            cells = [c.get_text(" ", strip=True) for c in row.find_all(["th", "td"])]
            if len(cells) < 4 or cells[0] != device_name:
                continue
            digits = "".join(ch for ch in cells[1] if ch.isdigit())
            if not digits:
                continue
            records.append(SerialRecord(int(digits), parse_registry_date(cells[3]), cells[3]))
            found_on_page += 1
        if len(records) >= want:
            break
        if found_on_page == 0 and page_no > 2 and len(records) >= 3:
            # дальше вглубь только старше того, что уже есть; но для полноты
            # окна не прерываемся раньше второй страницы
            pass

    # Сортировка по дате убыванием (страницы и так от новых к старым,
    # но не полагаемся на порядок сервера)
    records.sort(key=lambda r: (r.when is not None, r.when or dt.datetime.min), reverse=True)
    return records[:max(want, 0)] if want else records


def suggest_next(records_newest_first: list[SerialRecord], script_last: int | None) -> tuple[int | None, bool, str]:
    """Предложить следующий серийный номер и можно ли вводить автоматически.

    Решение заказчика (раунд grill-me): источник истины — реестр устройств
    на cheblab по дате изменения. Последние 10 по дате должны идти строго
    по +1; следующий = последний по дате + 1. Сводная статистика скрипта
    отстаёт от реестра на единицу и автоматику НЕ блокирует — только
    упоминается в пояснении как предупреждение.
    Возврат: (подсказка или None, автоматика разрешена, пояснение).
    """
    if not records_newest_first:
        return None, False, "Реестр пуст или записи не найдены"
    newest = records_newest_first[0].serial
    suggestion = newest + 1
    if suggestion in {r.serial for r in records_newest_first}:
        return suggestion, False, "Следующий номер уже встречается в реестре"
    chrono = [r.serial for r in reversed(records_newest_first)]
    window = chrono[-10:]
    sequential = len(window) >= 1 and all(b - a == 1 for a, b in zip(window, window[1:]))
    if not sequential:
        return suggestion, False, "Последние номера по дате идут не по порядку"
    reason = "Последние 10 по дате идут по порядку"
    if script_last is not None and script_last != newest:
        reason += f" (сводка скрипта отстаёт: {script_last} против {newest} в реестре)"
    return suggestion, True, reason


__all__ = [
    "SerialRecord",
    "SerialsError",
    "parse_registry_date",
    "fetch_recent",
    "suggest_next",
]
