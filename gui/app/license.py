"""Проверка лицензии через Google Таблицу.

Таблица (лист по умолчанию):
    A «Состояние»   — «Вкл» / «Выкл»
    B «Срок действия» — дата до которой ПО работает
    C «Название ПО»  — ищем здесь APP_NAME
    D «Версия ПО»    — актуальная версия

Порядок решений:
    1. строки нет            -> NOT_FOUND
    2. «Выкл»                -> REVOKED
    3. срок меньше сегодняшнего -> EXPIRED
    4. версия в таблице новее  -> UPDATE_REQUIRED
    5. иначе                 -> OK

Сеть доступна не всегда, поэтому последний успешный ответ кэшируется и
позволяет работать LICENSE_OFFLINE_GRACE_HOURS часов без связи.
"""

from __future__ import annotations

import datetime as dt
import json
import logging
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

from app import paths
from app.version import (
    APP_NAME,
    LICENSE_OFFLINE_GRACE_HOURS,
    LICENSE_SHEET_ID,
    VERSION,
)

log = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/spreadsheets.readonly"

COL_STATE = 0
COL_EXPIRY = 1
COL_NAME = 2
COL_VERSION = 3

STATE_ON = "вкл"
STATE_OFF = "выкл"


class LicenseStatus(Enum):
    OK = "ok"
    EXPIRED = "expired"
    REVOKED = "revoked"
    UPDATE_REQUIRED = "update_required"
    NOT_FOUND = "not_found"
    NO_NETWORK = "no_network"
    CONFIG_ERROR = "config_error"


@dataclass(slots=True)
class LicenseInfo:
    status: LicenseStatus
    message: str
    local_version: str = VERSION
    remote_version: str = ""
    expires_at: dt.date | None = None
    checked_at: dt.datetime | None = None
    from_cache: bool = False
    cache_age_hours: float = 0.0
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def allowed(self) -> bool:
        return self.status is LicenseStatus.OK


class LicenseError(Exception):
    """Лицензия не пройдена, запуск продолжен быть не может."""

    def __init__(self, info: LicenseInfo) -> None:
        super().__init__(info.message)
        self.info = info


def parse_version(raw: str) -> tuple[int, ...]:
    """«0.02» -> (0, 2). Нечисловые фрагменты игнорируются."""
    parts: list[int] = []
    for chunk in str(raw or "").strip().replace(",", ".").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)


def version_is_newer(remote: str, local: str = VERSION) -> bool:
    """Новее ли версия из таблицы по сравнению с локальной."""
    a, b = parse_version(remote), parse_version(local)
    size = max(len(a), len(b))
    a += (0,) * (size - len(a))
    b += (0,) * (size - len(b))
    return a > b


def parse_date(raw: str) -> dt.date | None:
    text = str(raw or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y.%m.%d", "%d-%m-%Y"):
        try:
            return dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _normalize(value: Any) -> str:
    return str(value if value is not None else "").strip()


def _find_row(rows: list[list[Any]], name: str) -> list[Any] | None:
    needle = name.strip().casefold()
    for row in rows:
        if len(row) > COL_NAME and _normalize(row[COL_NAME]).casefold() == needle:
            return row
    return None


def _read_rows() -> list[list[Any]]:
    import gspread
    from google.oauth2.service_account import Credentials

    credentials_path = paths.credentials_path()
    if not credentials_path.is_file():
        raise FileNotFoundError(credentials_path)

    credentials = Credentials.from_service_account_file(str(credentials_path), scopes=[SCOPE])
    client = gspread.authorize(credentials)
    spreadsheet = client.open_by_key(LICENSE_SHEET_ID)
    # Нужный лист называется «Лист1»: если перед ним появился другой лист,
    # индекс 0 укажет не туда. Ищем по имени, фолбэк — первый лист.
    sheets = spreadsheet.worksheets()
    sheet = next((s for s in sheets if s.title.strip() == "Лист1"), None)
    if sheet is None:
        sheet = sheets[0] if sheets else spreadsheet.get_worksheet(0)
    return sheet.get_values()


def _save_cache(info: LicenseInfo) -> None:
    payload = asdict(info)
    payload["status"] = info.status.value
    payload["expires_at"] = info.expires_at.isoformat() if info.expires_at else None
    payload["checked_at"] = (info.checked_at or dt.datetime.now()).isoformat()
    payload.pop("from_cache", None)
    payload.pop("cache_age_hours", None)
    try:
        paths.license_cache_path().write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError:
        log.exception("Не удалось записать кэш лицензии")


def _load_cache() -> LicenseInfo | None:
    path = paths.license_cache_path()
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        expires_raw = payload.get("expires_at")
        checked_raw = payload.get("checked_at")
        return LicenseInfo(
            status=LicenseStatus(payload.get("status", "ok")),
            message=_normalize(payload.get("message")),
            local_version=_normalize(payload.get("local_version")) or VERSION,
            remote_version=_normalize(payload.get("remote_version")),
            expires_at=parse_date(expires_raw) if expires_raw else None,
            checked_at=(
                dt.datetime.fromisoformat(checked_raw)
                if checked_raw
                else None
            ),
        )
    except (OSError, ValueError, KeyError, json.JSONDecodeError):
        log.exception("Кэш лицензии повреждён")
        return None


def _evaluate(row: list[Any]) -> LicenseInfo:
    now = dt.datetime.now()
    state = _normalize(row[COL_STATE]).casefold() if len(row) > COL_STATE else ""
    expires_at = parse_date(row[COL_EXPIRY]) if len(row) > COL_EXPIRY else None
    remote_version = _normalize(row[COL_VERSION]) if len(row) > COL_VERSION else ""

    base = {
        "local_version": VERSION,
        "remote_version": remote_version,
        "expires_at": expires_at,
        "checked_at": now,
        "details": {"state": state},
    }

    if state == STATE_OFF:
        return LicenseInfo(
            LicenseStatus.REVOKED, "Разрешение на запуск отозвано разработчиком", **base
        )

    if state != STATE_ON:
        return LicenseInfo(
            LicenseStatus.REVOKED,
            f"Разрешение на запуск отозвано разработчиком (состояние: «{_normalize(row[COL_STATE])}»)",
            **base,
        )

    if expires_at is None:
        return LicenseInfo(
            LicenseStatus.EXPIRED,
            "В таблице лицензий не указан срок действия",
            **base,
        )

    today = now.date()
    if expires_at < today:
        return LicenseInfo(
            LicenseStatus.EXPIRED,
            f"Вышел срок действия ПО ({expires_at.strftime('%d.%m.%Y')})",
            **base,
        )

    if version_is_newer(remote_version, VERSION):
        return LicenseInfo(
            LicenseStatus.UPDATE_REQUIRED,
            f"Доступна новая версия: {remote_version}",
            **base,
        )

    return LicenseInfo(LicenseStatus.OK, "Лицензия активна", **base)


def check_license(name: str = APP_NAME) -> LicenseInfo:
    """Проверяет лицензию. Никогда не бросает исключение — статус в возврате."""
    try:
        rows = _read_rows()
    except FileNotFoundError as exc:
        return LicenseInfo(
            LicenseStatus.CONFIG_ERROR,
            "Отсутствует критически важный файл доступа",
            details={"path": str(exc.filename or paths.credentials_path())},
        )
    except Exception as exc:  # сеть, права, доступ к таблице
        log.warning("Проверка лицензии не удалась: %s", exc)
        cached = _load_cache()
        if cached is not None and cached.allowed:
            checked_at = cached.checked_at or dt.datetime.min
            age = (dt.datetime.now() - checked_at).total_seconds() / 3600
            if age <= LICENSE_OFFLINE_GRACE_HOURS:
                if cached.expires_at is not None and cached.expires_at < dt.date.today():
                    return LicenseInfo(
                        LicenseStatus.EXPIRED,
                        f"Вышел срок действия ПО ({cached.expires_at.strftime('%d.%m.%Y')})",
                        remote_version=cached.remote_version,
                        expires_at=cached.expires_at,
                    )
                return LicenseInfo(
                    LicenseStatus.OK,
                    "Лицензия подтверждена по кэшу (нет связи с сервером)",
                    remote_version=cached.remote_version,
                    expires_at=cached.expires_at,
                    checked_at=cached.checked_at,
                    from_cache=True,
                    cache_age_hours=round(age, 1),
                )
        return LicenseInfo(
            LicenseStatus.NO_NETWORK,
            "Не удалось связаться с сервером лицензий",
            details={"error": f"{type(exc).__name__}: {exc}"},
        )

    row = _find_row(rows, name)
    if row is None:
        return LicenseInfo(
            LicenseStatus.NOT_FOUND,
            f"Приложение «{name}» не найдено в списке лицензий",
        )

    info = _evaluate(row)
    if info.status in (LicenseStatus.OK, LicenseStatus.UPDATE_REQUIRED):
        _save_cache(info)
    return info


def describe(info: LicenseInfo) -> str:
    """Короткая строка состояния для интерфейса."""
    parts = [info.message]
    if info.expires_at:
        left = (info.expires_at - dt.date.today()).days
        parts.append(f"осталось {left} дн." if left > 0 else "срок истёк")
    if info.from_cache:
        parts.append(f"кэш {info.cache_age_hours} ч")
    return " · ".join(parts)


__all__ = [
    "LicenseError",
    "LicenseInfo",
    "LicenseStatus",
    "check_license",
    "describe",
    "parse_date",
    "parse_version",
    "version_is_newer",
]
