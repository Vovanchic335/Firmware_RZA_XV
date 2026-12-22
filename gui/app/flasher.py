from __future__ import annotations

"""Служба прошивки: запуск Python 3 загрузчика подчинённым процессом.

Контракт запуска (см. gui/app/flasher_backend/main.py):
    <python3> -u main.py -p <COM> -b 115200 --user … --pwd … -d <профиль>
cwd = папка flasher_backend, PYTHONIOENCODING=utf-8, stdin/stdout — пайпы.
Подтверждение Y и ввод серийного номера передаются в stdin процесса.

Служба только запускает процесс, читает вывод по строкам (и по '\r' —
прогресс YMODEM), отвечает скрипту на подтверждении и серийном номере
и ведёт конечный автомат по маркерам вывода. Успех определяется по
маркерной строке готовности, а не по коду возврата (скрипт на ошибках
выходит с кодом 0).
"""

import datetime as dt
import logging
import os
import re
import subprocess
import sys
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from app import paths

log = logging.getLogger(__name__)

# Путь к STM32_Programmer_CLI из config.py старого загрузчика
STM32_CLI = Path(r"C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe")
BAUD = "115200"

# Маркеры этапов: подстрока вывода -> доля прогресса кольца START
_STAGE_MARKERS: tuple[tuple[str, float], ...] = (
    ("Проверка ST-Link:", 0.05),
    ("Проверка соединения c google диск", 0.10),
    ("Очистка памяти чипа:", 0.18),
    ("Прошивка загрузчика:", 0.28),
    ("Установка стартового адреса:", 0.32),
    ("Запуск загрузчика:", 0.35),
    ("Ожидание генерации ключей RSA", 0.50),
    ("Проверка отклика загрузчика:", 0.58),
    ("Получение файла dev_uid", 0.65),
    ("Вход на сервер:", 0.68),
    ("Введите серийный номер", 0.70),
    ("файла prod_info от сервера:", 0.74),
    ("Передача файла prod_info устройству:", 0.78),
    ("Получение файла dev_info", 0.82),
    ("файла key_grpx от сервера:", 0.84),
    ("Передача файла key_grpx устройству:", 0.87),
    ("Передача в устройство файла стартовой прошивки для CM4:", 0.88),
    ("Передача в устройство файла стартовой прошивки для CM7:", 0.93),
    ("Передача в устройство файла стартовой прошивки:", 0.88),
)

_YMODEM_RE = re.compile(r"(\d+)\.(\d+)%\s+\d+\s+KiB")
_STATS_MAX_RE = re.compile(r"Наибольший:\s*(\d+)")
_STATS_LAST_RE = re.compile(r"Последний использованный:\s*(\d+)")

_SUCCESS_MARKERS = (
    "Устройство готово.",
    "Устройство восстановило прошивку из резервной копии",
)


def _bundled_python_candidates() -> list[Path]:
    """Кандидаты на встроенный Python (Variant A: portable runtime в бандле)."""
    roots = [paths.app_root(), paths.data_dir()]
    names = ("python/python.exe", "python3/python.exe", "python.exe")
    out: list[Path] = []
    for root in roots:
        for name in names:
            out.append(root / name)
    return out


def resolve_python3(settings) -> Path:
    """Интерпретатор Python 3: настройка → env → bundled python → (source: sys.executable)."""
    configured = getattr(settings, "python3_path", "")
    if configured:
        return Path(configured)
    env_path = os.environ.get("FIRMWARE_RZA_PYTHON3")
    if env_path:
        return Path(env_path)
    for cand in _bundled_python_candidates():
        if cand.is_file():
            return cand
    # В exe-сборке sys.executable указывает на сам exe, что вызывает рекурсию.
    if not paths.is_frozen():
        return Path(sys.executable)
    raise RuntimeError(
        "Python 3 interpreter path not found. Set python3_path in settings, "
        "export FIRMWARE_RZA_PYTHON3, or place portable Python at <bundle>/python/python.exe."
    )


def resolve_python27(settings) -> Path:
    """Интерпретатор Python 3 (ранее Python 2.7 для Laurel): настройка → env → bundled python → sys.executable."""
    if getattr(settings, "python3_path", ""):
        return Path(settings.python3_path)
    env_path = os.environ.get("FIRMWARE_RZA_PYTHON3")
    if env_path:
        return Path(env_path)
    for cand in _bundled_python_candidates():
        if cand.is_file():
            return cand
    return Path(sys.executable)


def resolve_bootloader_dir(settings) -> Path:
    """Папка загрузчика (Python 3 бэкенд): настройка → env → типовые места."""
    if getattr(settings, "bootloader_dir", ""):
        return Path(settings.bootloader_dir)
    env_path = os.environ.get("FIRMWARE_RZA_BOOTLOADER_DIR")
    if env_path:
        return Path(env_path)
    # В source mode: gui/app/flasher_backend
    # В frozen mode: рядом с exe (копируется assemble_bundle.ps1)
    candidates = (
        paths.app_root() / "gui" / "app" / "flasher_backend",
        paths.app_root() / "flasher_backend",
        paths.app_root().parent / "flasher_backend",
        paths.data_dir() / "flasher_backend",
    )
    for cand in candidates:
        if (cand / "main.py").is_file():
            return cand
    return candidates[0]


def resolve_stm32_cli(settings) -> Path:
    """Путь к STM32_Programmer_CLI.exe: настройка → жёсткий дефолт."""
    if getattr(settings, "stm32_cli_path", ""):
        return Path(settings.stm32_cli_path)
    return Path(r"C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe")


def preflight(settings, port: str) -> list[str]:
    """Проверки окружения до запуска. Пустой список = всё на месте."""
    errors: list[str] = []
    python_path = resolve_python3(settings)
    if not python_path.is_file():
        errors.append(f"Не найден Python 3: {python_path}")
    boot_dir = resolve_bootloader_dir(settings)
    if not (boot_dir / "main.py").is_file():
        errors.append(f"Не найдена папка загрузчика (main.py): {boot_dir}")
    stm32_cli = resolve_stm32_cli(settings)
    if not stm32_cli.is_file():
        errors.append(f"Не найден STM32_Programmer_CLI.exe: {stm32_cli}")
    if not getattr(settings, "cheblab_user", "") or not getattr(settings, "cheblab_password", ""):
        errors.append("Не заполнен аккаунт cheblab (шестерёнка → Настройки)")
    if not port:
        errors.append("Не выбран COM-порт программатора")
    return errors


def check_stm32(settings, mcu_expected: str = "") -> tuple[bool, str]:
    """Проверить связь с STM32 напрямую через CLI (как stlink.check в старом коде).

    Возврат: (связь есть, сообщение). Выполняется в рабочем потоке (блокирующий вызов).
    Таймаут 5 сек — достаточно для подключенного устройства, не вешает UI при отсутствии.
    """
    stm32_cli = resolve_stm32_cli(settings)
    if not stm32_cli.is_file():
        return False, f"Не найден STM32_Programmer_CLI.exe: {stm32_cli}"
    
    try:
        completed = subprocess.run(
            [str(stm32_cli), "-c", "port=SWD", "mode=UR", "freq=4000", "reset=Hwrst", "-getchipid"],
            capture_output=True, timeout=5,
        )
    except subprocess.TimeoutExpired:
        return False, "STM32 не ответил за 5 сек (нет связи или устройство не подключено)"
    except Exception as exc:  # noqa: BLE001 — текст уходит оператору в лог
        return False, f"Ошибка проверки связи с STM32: {exc}"
    
    text = (completed.stdout or b"").decode("utf-8", "replace") + \
        (completed.stderr or b"").decode("utf-8", "replace")
    device_line = next((ln.strip() for ln in text.splitlines() if "Device name" in ln), "")
    if mcu_expected:
        if mcu_expected in text:
            return True, device_line or "Связь с STM32 установлена"
    elif device_line:
        return True, device_line
    err_line = next(
        (ln.strip() for ln in text.splitlines()
         if "Error" in ln or "error" in ln or "No device" in ln or "failed" in ln.casefold()),
        "",
    )
    return False, err_line or "STM32 не ответил ожидаемым именем чипа"


class FlasherService(QObject):
    """Запуск загрузчика и автомат по маркерам его вывода."""

    line_received = Signal(str, str)        # текст, уровень (info/ok/warn/error)
    progress_changed = Signal(float)        # 0..1 кольца START
    operator_action = Signal(str)           # "power" | "rsa" | "none"
    serial_requested = Signal(int, int)     # (последний по статистике скрипта, максимальный) или -1)
    finished = Signal(bool, str)            # успех, сообщение
    serial_assigned = Signal(str)           # номер уже в устройстве (прочитан скриптом)
    flash_log_saved = Signal(str)           # путь к файлу лога этой сессии прошивки

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._flash_log = None
        self._flash_log_path: Path | None = None
        self._proc: QProcess | None = None
        self._buffer = b""
        self._progress = 0.0
        self._success = False
        self._cancelled = False
        self._finished_emitted = False
        self._y_answered = False
        self._op_state = "none"
        self._last_fail = ""
        self._stats_last: int | None = None
        self._stats_max: int | None = None
        self._in_ymodem = False
        self._ymodem_span = (0.88, 0.98)
        self._serial_prompt_seen = False

    # ------------------------------------------------------------------
    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning

    # ── Файл лога сессии ─────────────────────────────────────────────

    def _open_flash_log(self) -> None:
        """Открыть сессионный файл лога прошивки в logs/ (приносимый с рабочей машины)."""
        self._close_flash_log()
        try:
            now = dt.datetime.now()
            stamp = now.strftime("%Y%m%d-%H%M%S") + f"-{now.microsecond // 1000:03d}"
            self._flash_log_path = paths.logs_dir() / f"flash-{stamp}.log"
            self._flash_log = open(self._flash_log_path, "a", encoding="utf-8")
            self._write_flash("=== Сессия прошивки началась ===")
        except OSError:
            self._flash_log = None
            self._flash_log_path = None

    def _write_flash(self, text: str, level: str = "info") -> None:
        if self._flash_log is None:
            return
        try:
            stamp = dt.datetime.now().strftime("%H:%M:%S")
            self._flash_log.write(f"[{stamp}] [{level}] {text}\n")
            self._flash_log.flush()
        except OSError:
            self._flash_log = None

    def _close_flash_log(self) -> None:
        if self._flash_log is not None:
            try:
                self._flash_log.close()
            except OSError:
                pass
            self._flash_log = None

    def start(self, *, settings, port: str, profile: str, progport: str = "") -> bool:
        """Запустить прошивку. False — предусловия/предпроверка не пройдены
        (причина уже ушла сигналами line_received/finished)."""
        if self.is_running:
            return False
        self._open_flash_log()
        if not profile:
            self.line_received.emit("Профиль прошивки для выбранного устройства не задан", "error")
            self._write_flash("Профиль прошивки для выбранного устройства не задан", "error")
            self._emit_finished(False, "Профиль прошивки не задан")
            return False
        errors = preflight(settings, port)
        if errors:
            for err in errors:
                self.line_received.emit(err, "error")
                self._write_flash(err, "error")
            self._emit_finished(False, errors[0])
            return False

        python_path = resolve_python3(settings)
        boot_dir = resolve_bootloader_dir(settings)
        self._reset_run_state()

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.setProgram(str(python_path))
        args = [
            "-u", "main.py",
            "-p", port, "-b", BAUD,
            "--user", settings.cheblab_user,
            "--pwd", settings.cheblab_password,
            "-d", profile,
        ]
        if progport:
            args += ["--progport", progport]
        # Путь к STM32_Programmer_CLI.exe из настроек
        if getattr(settings, "stm32_cli_path", ""):
            args += ["--stm32cli", settings.stm32_cli_path]
        proc.setArguments(args)
        proc.setWorkingDirectory(str(boot_dir))
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        # Portable Python (Variant A): изолируем от системного Python и помогаем DLL-импорту.
        py_dir = python_path.parent
        if (py_dir / "python315.dll").is_file() or (py_dir / "Lib").is_dir():
            env.insert("PYTHONHOME", str(py_dir))
            env.insert("PYTHONNOUSERSITE", "1")
            dlls = py_dir / "DLLs"
            path_parts = [str(py_dir)]
            if dlls.is_dir():
                path_parts.append(str(dlls))
            old_path = env.value("PATH")
            if old_path:
                path_parts.append(old_path)
            env.insert("PATH", os.pathsep.join(path_parts))
        proc.setProcessEnvironment(env)
        proc.readyRead.connect(self._on_ready_read)
        proc.finished.connect(self._on_process_finished)
        proc.errorOccurred.connect(self._on_process_error)
        self._proc = proc
        proc.start()
        return True

    def cancel(self) -> None:
        """Отменить прошивку: убить дерево процессов (иначе STM32_Programmer_CLI
        может остаться и держать ST-Link)."""
        if not self.is_running or self._proc is None:
            return
        self._cancelled = True
        pid = self._proc.processId()
        if pid:
            try:
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    capture_output=True, timeout=15,
                )
            except Exception:  # noqa: BLE001 — фолбэк ниже
                pass
        if self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning:
            self._proc.kill()

    def write_serial(self, number: str) -> bool:
        """Отправить серийный номер в stdin загрузчика."""
        if not self.is_running or self._proc is None:
            return False
        self._proc.write(f"{number}\n".encode("utf-8"))
        return True

    # ------------------------------------------------------------------
    def _reset_run_state(self) -> None:
        self._buffer = b""
        self._progress = 0.0
        self._success = False
        self._cancelled = False
        self._finished_emitted = False
        self._y_answered = False
        self._op_state = "none"
        self._last_fail = ""
        self._stats_last = None
        self._stats_max = None
        self._in_ymodem = False
        self._ymodem_span = (0.88, 0.98)
        self._serial_prompt_seen = False

    def _emit_finished(self, success: bool, message: str) -> None:
        if self._finished_emitted:
            return
        self._finished_emitted = True
        status = "OK" if success else "FAIL"
        self._write_flash(f"=== Итог прошивки: {status}. {message} ===", "ok" if success else "error")
        self._close_flash_log()
        if self._flash_log_path is not None:
            self.flash_log_saved.emit(str(self._flash_log_path))
        self.finished.emit(success, message)

    def _set_progress(self, value: float) -> None:
        value = max(0.0, min(1.0, value))
        if value > self._progress:
            self._progress = value
            self.progress_changed.emit(value)

    def _set_operator(self, state: str) -> None:
        if state != self._op_state:
            self._op_state = state
            self.operator_action.emit(state)

    # ------------------------------------------------------------------
    def _on_ready_read(self) -> None:
        if self._proc is None:
            return
        self._feed_bytes(bytes(self._proc.readAll()))

    def _feed_bytes(self, data: bytes) -> None:
        """Буфер → сегменты по \n и \r (YMODEM-прогресс идёт через \r).

        ВАЖНО (найдено по логам с рабочего ПК): приглашение «Введите
        серийный номер: » загрузчик печатает через sys.stdout.write БЕЗ
        перевода строки и блокируется на вводе. Один только разбор
        завершённых строк поэтому срабатывал лишь при убийстве процесса
        (flush на finish) — панель номера появлялась постфактум.
        Дополнительно проверяем незавершённый остаток буфера на приглашения
        без перевода строки и срабатываем сразу, не дожидаясь \n.
        """
        self._buffer += data
        parts = re.split(rb"[\r\n]", self._buffer)
        self._buffer = parts.pop() if parts else b""
        for raw in parts:
            self._process_line(raw.decode("utf-8", "replace"))
        self._check_partial_prompts()

    def _check_partial_prompts(self) -> None:
        """Приглашения без перевода строки в незавершённом буфере."""
        if not self._buffer:
            return
        partial = self._buffer.decode("utf-8", "replace")
        if "Введите серийный номер" in partial and not self._serial_prompt_seen:
            self._serial_prompt_seen = True
            self.serial_requested.emit(
                self._stats_last if self._stats_last is not None else -1,
                self._stats_max if self._stats_max is not None else -1,
            )
        if "Now disconnect debugger and power off" in partial:
            self._set_operator("power")

    def _flush_buffer(self) -> None:
        if self._buffer.strip():
            self._process_line(self._buffer.decode("utf-8", "replace"))
        self._buffer = b""

    def _process_line(self, text: str) -> None:
        if not text.strip():
            return

        # Подтверждение старта: отвечаем один раз (патч загрузчика ждёт строку)
        if "нажмите 'Y'" in text and not self._y_answered:
            self._y_answered = True
            if self._proc is not None and self.is_running:
                self._proc.write(b"y\n")

        # Существующее устройство: скрипт печатает уже присвоенный номер
        m_assigned = re.search(r"уже присвоен серийный номер\s*(\d+)", text, re.IGNORECASE)
        if m_assigned:
            self.serial_assigned.emit(m_assigned.group(1))

        # Статистика серийных номеров, которую печатает сам скрипт
        m_last = _STATS_LAST_RE.search(text)
        if m_last:
            self._stats_last = int(m_last.group(1))
        m_max = _STATS_MAX_RE.search(text)
        if m_max:
            self._stats_max = int(m_max.group(1))
        if "Введите серийный номер" in text and not self._serial_prompt_seen:
            self._serial_prompt_seen = True
            self.serial_requested.emit(
                self._stats_last if self._stats_last is not None else -1,
                self._stats_max if self._stats_max is not None else -1,
            )

        # Операторские подсказки
        if "Запуск загрузчика:" in text and "ОК" in text:
            self._set_operator("power")
        if "Выключите и включите устройство." in text or "Произведите рестарт по питанию." in text:
            self._set_operator("power")
        if "Ожидание генерации ключей RSA" in text:
            self._set_operator("rsa")
        if "Проверка отклика загрузчика:" in text:
            self._set_operator("none")

        # Этапы прогресса
        for marker, value in _STAGE_MARKERS:
            if marker in text:
                self._set_progress(value)
                if "для CM4:" in text:
                    self._ymodem_span = (0.88, 0.93)
                    self._in_ymodem = True
                elif "для CM7:" in text:
                    self._ymodem_span = (0.93, 0.99)
                    self._in_ymodem = True
                elif "Передача в устройство файла стартовой прошивки:" in text:
                    self._ymodem_span = (0.88, 0.98)
                    self._in_ymodem = True
                break

        # Настоящий процент YMODEM-передачи внутри финальной стадии
        # (у двухядерных H7 процент перезапускается на каждом образе CM4/CM7,
        # поэтому общий диапазон делится на два поддиапазона)
        if self._in_ymodem:
            m = _YMODEM_RE.search(text)
            if m:
                pct = int(m.group(1)) + int(m.group(2)) / 100.0
                lo, hi = self._ymodem_span
                self._set_progress(lo + (pct / 100.0) * (hi - lo))

        # Успех / последняя ошибка — для классификации финала
        if any(marker in text for marker in _SUCCESS_MARKERS):
            self._success = True
            self._set_progress(1.0)
        if "FAIL" in text or "Traceback" in text or "Error" in text:
            self._last_fail = text.strip()

        if "FAIL" in text or "Traceback" in text:
            level = "error"
        elif "ОК" in text or "готово" in text.casefold():
            level = "ok"
        else:
            level = "info"
        self._write_flash(text, level)
        self.line_received.emit(text, level)

    def _on_process_finished(self, exit_code: int, _exit_status) -> None:
        self._flush_buffer()
        self._set_operator("none")
        if self._cancelled:
            self._emit_finished(False, "Прошивка отменена оператором")
        elif self._success:
            self._emit_finished(True, "Устройство готово")
        elif self._last_fail:
            self._emit_finished(False, self._last_fail)
        else:
            self._emit_finished(
                False,
                f"Процесс завершился без признака готовности устройства (код {exit_code})",
            )

    def _on_process_error(self, _error) -> None:
        if self._proc is not None and self._proc.state() == QProcess.ProcessState.NotRunning:
            if not self._finished_emitted:
                self._emit_finished(False, "Не удалось запустить процесс прошивки")


__all__ = [
    "FlasherService",
    "preflight",
    "check_stm32",
    "resolve_bootloader_dir",
    "resolve_python3",
    "resolve_python27",
]
