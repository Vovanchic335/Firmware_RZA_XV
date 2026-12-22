from __future__ import annotations

"""Счётчик прошитых плат в таблице лицензий (ячейка K5, лист «Лист1»).

Чтение — тем же путём, что лицензия (read-only scope через _read_rows);
запись — отдельный authorize с полным доступом к таблице.
Ячейка фиксированная (K5), значение — целое число.
Инкремент делается сразу после успешной прошивки (не при закрытии,
чтобы не потерять счёт при аварии приложения).
"""

import logging

log = logging.getLogger(__name__)


def _parse_count(raw) -> int:
    digits = "".join(ch for ch in str(raw or "") if ch.isdigit())
    return int(digits) if digits else 0


def read_counter() -> int:
    """Текущее значение K5 (0, если ячейка пуста)."""
    from app.license import _read_rows

    rows = _read_rows()
    if len(rows) > 4 and len(rows[4]) > 10:
        return _parse_count(rows[4][10])
    return 0


def increment_counter(delta: int = 1) -> int:
    """Прибавить delta к K5 и вернуть новое значение. Бросает при сетевых ошибках."""
    import gspread
    from google.oauth2.service_account import Credentials

    from app import paths
    from app.license import LICENSE_SHEET_ID, SCOPE

    credentials = Credentials.from_service_account_file(
        str(paths.credentials_path()), scopes=["https://www.googleapis.com/auth/spreadsheets"]
    )
    client = gspread.authorize(credentials)
    spreadsheet = client.open_by_key(LICENSE_SHEET_ID)
    sheets = spreadsheet.worksheets()
    sheet = next((s for s in sheets if s.title.strip() == "Лист1"), None)
    if sheet is None:
        sheet = sheets[0] if sheets else spreadsheet.get_worksheet(0)

    current = _parse_count(sheet.cell(5, 11).value)
    new_value = current + int(delta)
    sheet.update_cell(5, 11, new_value)
    return new_value


__all__ = ["read_counter", "increment_counter"]
