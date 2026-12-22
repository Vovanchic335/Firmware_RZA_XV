from __future__ import annotations

"""Прошивка Laurel BW (Модуль) через esptool v2.8 (Python 3).

Это НЕ самописный загрузчик: здесь официальный открытый esptool от Espressif
(GPLv2, см. esptool/LICENSE), а прошивка — три ESP32-бинарника с диска:
загрузчик (0x1000), приложение (0x10000), таблица разделов (0x8000).
БД и серийных номеров у Laurel нет — cheblab/serial/K5 здесь не участвуют.

Команда (тот же смысл, что в исходном flash_ESP_UART1_.bat, но порт —
из пилюли GUI, esptool.py — из поставки рядом с программой):
    <python3> -u esptool.py --port <COM> --no-stub write_flash
        --flash_mode dio --flash_freq 40m --flash_size detect
        0x1000 bootloader.bin 0x10000 lavr_esp32_*.bin 0x8000 partitions_singleapp.bin
cwd = папка esp32_fw с бинарниками.
"""

import datetime as dt
import logging
import os
import re
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, Signal

from app import paths
from app.flasher import resolve_python3

log = logging.getLogger(__name__)

# (офсет, имя файла или None для поиска приложения по маске lavr_esp32_*.bin)
_FILE_PLAN: tuple[tuple[str, str | None], ...] = (
    ("0x1000", "bootloader.bin"),
    ("0x10000", None),
    ("0x8000", "partitions_singleapp.bin"),
)
_APP_GLOB = "lavr_esp32_*.bin"

_WRITING_RE = re.compile(r"Writing at 0x[0-9a-fA-F]+\.\.\.\s*\((\d+)\s*%\)")
_WROTE_RE = re.compile(r"Wrote\s+(\d+)\s+bytes\s+at\s+0x([0-9a-fA-F]+)")
_MAC_RE = re.compile(r"MAC:\s*([0-9a-fA-F:]+)")


def resolve_fw_dir() -> Path:
    """Папка с .bin прошивки Laurel: рядом с exe / в gui исходников."""
    candidates = (
        paths.app_root() / "esp32_fw",
        paths.app_root() / "gui" / "esp32_fw",
        paths.data_dir() / "esp32_fw",
    )
    for cand in candidates:
        if (cand / "bootloader.bin").is_file():
            return cand
    return candidates[0]


def resolve_esptool() -> Path:
    """esptool.py из поставки: рядом с esp32_fw или в дереве приложения."""
    fw_dir = resolve_fw_dir()
    candidates = (
        fw_dir.parent / "esptool" / "esptool.py",
        paths.app_root() / "esptool" / "esptool.py",
        paths.app_root() / "gui" / "esptool" / "esptool.py",
    )
    for cand in candidates:
        if cand.is_file():
            return cand
    return candidates[0]


def resolve_files(fw_dir: Path | None = None) -> list[tuple[str, Path]]:
    """[(офсет, путь)] в порядке записи; приложение — по маске, самый свежий."""
    fw_dir = fw_dir or resolve_fw_dir()
    result: list[tuple[str, Path]] = []
    for offset, name in _FILE_PLAN:
        if name is not None:
            result.append((offset, fw_dir / name))
            continue
        apps = sorted(fw_dir.glob(_APP_GLOB), key=lambda p: p.stat().st_mtime, reverse=True)
        if apps:
            result.append((offset, apps[0]))
    return result


def preflight_laurel(settings, port: str) -> list[str]:
    """Проверки окружения Laurel до запуска. Пустой список = всё на месте."""
    errors: list[str] = []
    python_path = resolve_python3(settings)
    if not python_path.is_file():
        errors.append(f"Не найден Python 3: {python_path}")
    esptool = resolve_esptool()
    if not esptool.is_file():
        errors.append(f"Не найден esptool.py: {esptool}")
    fw_dir = resolve_fw_dir()
    for _offset, path in resolve_files(fw_dir):
        if not path.is_file():
            errors.append(f"Не найден файл прошивки: {path}")
    if not port:
        errors.append("Не выбран COM-порт программатора")
    return errors


def check_esp32(settings, port: str) -> tuple[bool, str]:
    """Связь с ESP32 напрямую через esptool flash_id (аналог проверки STM32).

    Выполняется в рабочем потоке (блокирующий вызов). Возврат: (связь есть, сообщение).
    Ретраи: до 3 попыток с паузой 2 сек при ошибках подключения.
    """
    python_path = resolve_python3(settings)
    if not python_path.is_file():
        return False, f"Не найден Python 3: {python_path}"
    esptool = resolve_esptool()
    if not esptool.is_file():
        return False, f"Не найден esptool.py: {esptool}"
    if not port:
        return False, "Не выбран COM-порт"
    
    max_retries = 3
    for attempt in range(max_retries):
        try:
            completed = subprocess.run(
                [str(python_path), "-u", str(esptool), "--port", port.lower(), "flash_id"],
                capture_output=True, timeout=30,
            )
        except Exception as exc:  # noqa: BLE001 — текст уходит оператору в лог
            if attempt < max_retries - 1:
                log.warning(f"ESP32 check attempt {attempt + 1}/{max_retries} failed: {exc}. Retrying in 2s...")
                time.sleep(2)
                continue
            return False, f"Ошибка проверки связи с ESP32: {exc}"
        text = (completed.stdout or b"").decode("utf-8", "replace") + \
            (completed.stderr or b"").decode("utf-8", "replace")
        mac = _MAC_RE.search(text)
        chip_line = next((ln.strip() for ln in text.splitlines() if "Chip is" in ln), "")
        if mac:
            suffix = f" ({chip_line})" if chip_line else ""
            return True, f"ESP32 на связи, MAC {mac.group(1)}{suffix}"
        err_line = next(
            (ln.strip() for ln in text.splitlines()
             if "error" in ln.casefold() or "failed" in ln.casefold() or "Failed" in ln),
            "",
        )
        if attempt < max_retries - 1:
            log.warning(f"ESP32 check attempt {attempt + 1}/{max_retries} failed: {err_line or 'No device found'}. Retrying in 2s...")
            time.sleep(2)
            continue
        return False, err_line or "ESP32 не ответил по выбранному порту"
    return False, "ESP32 не ответил после всех попыток"


class LaurelService(QObject):
    """Запуск esptool write_flash подчинённым процессом (как FlasherService, но без серийников/cheblab)."""

    line_received = Signal(str, str)
    progress_changed = Signal(float)
    finished = Signal(bool, str)
    flash_log_saved = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._buffer = b""
        self._progress = 0.0
        self._cancelled = False
        self._finished_emitted = False
        self._last_fail = ""
        self._files: list[tuple[str, Path]] = []
        self._file_sizes: list[int] = []
        self._total_size = 0
        self._done_size = 0
        self._wrote_count = 0
        self._flash_log = None
        self._flash_log_path: Path | None = None

    @property
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning

    # ── Файл лога сессии (тот же формат, что у FlasherService) ───────

    def _open_flash_log(self) -> None:
        self._close_flash_log()
        try:
            now = dt.datetime.now()
            stamp = now.strftime("%Y%m%d-%H%M%S") + f"-{now.microsecond // 1000:03d}"
            self._flash_log_path = paths.logs_dir() / f"flash-{stamp}.log"
            self._flash_log = open(self._flash_log_path, "a", encoding="utf-8")
            self._write_flash("=== Сессия прошивки Laurel (ESP32/UART) началась ===")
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

    # ── Запуск / отмена ───────────────────────────────────────────────

    def start(self, *, settings, port: str) -> bool:
        if self.is_running:
            return False
        self._open_flash_log()
        errors = preflight_laurel(settings, port)
        if errors:
            for err in errors:
                self.line_received.emit(err, "error")
                self._write_flash(err, "error")
            self._emit_finished(False, errors[0])
            return False

        fw_dir = resolve_fw_dir()
        self._files = resolve_files(fw_dir)
        self._file_sizes = [p.stat().st_size for _o, p in self._files]
        self._total_size = sum(self._file_sizes) or 1
        self._done_size = 0
        self._wrote_count = 0
        self._progress = 0.0
        self._cancelled = False
        self._finished_emitted = False
        self._last_fail = ""
        self._buffer = b""
        self.progress_changed.emit(0.0)

        baud = int(getattr(settings, "laurel_baud", 115200) or 115200)
        self._write_flash(f"Параметры: port={port.lower()} baud={baud} files={len(self._files)}")
        args = [
            str(resolve_esptool()), "--port", port.lower(), "--baud", str(baud), "--no-stub", "write_flash",
            "--flash_mode", "dio", "--flash_freq", "40m", "--flash_size", "detect",
        ]
        for offset, path in self._files:
            args += [offset, path.name]

        proc = QProcess(self)
        proc.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        proc.setProgram(str(resolve_python3(settings)))
        proc.setArguments(["-u"] + args)
        proc.setWorkingDirectory(str(fw_dir))
        env = QProcessEnvironment.systemEnvironment()
        env.insert("PYTHONIOENCODING", "utf-8")
        # Portable Python (Variant A): изолируем от системного Python и помогаем DLL-импорту.
        py_dir = Path(str(resolve_python3(settings))).parent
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
        if not self.is_running or self._proc is None:
            return
        self._cancelled = True
        pid = self._proc.processId()
        if pid:
            try:
                subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                               capture_output=True, timeout=15)
            except Exception:  # noqa: BLE001 — фолбэк ниже
                pass
        if self._proc is not None and self._proc.state() != QProcess.ProcessState.NotRunning:
            self._proc.kill()

    # ── Чтение вывода esptool ─────────────────────────────────────────

    def _emit_finished(self, success: bool, message: str) -> None:
        if self._finished_emitted:
            return
        self._finished_emitted = True
        status = "OK" if success else "FAIL"
        self._write_flash(f"=== Итог прошивки Laurel: {status}. {message} ===", "ok" if success else "error")
        self._close_flash_log()
        if self._flash_log_path is not None:
            self.flash_log_saved.emit(str(self._flash_log_path))
        self.finished.emit(success, message)

    def _set_progress(self, value: float) -> None:
        value = max(0.0, min(1.0, value))
        if value > self._progress:
            self._progress = value
            self.progress_changed.emit(value)

    def _on_ready_read(self) -> None:
        if self._proc is None:
            return
        self._feed_bytes(bytes(self._proc.readAll()))

    def _feed_bytes(self, data: bytes) -> None:
        """Сегменты по \n и \r: esptool пишет прогресс через \r без перевода строки."""
        self._buffer += data
        parts = re.split(rb"[\r\n]", self._buffer)
        self._buffer = parts.pop() if parts else b""
        for raw in parts:
            self._process_line(raw.decode("utf-8", "replace"))

    def _flush_buffer(self) -> None:
        if self._buffer.strip():
            self._process_line(self._buffer.decode("utf-8", "replace"))
        self._buffer = b""

    def _process_line(self, text: str) -> None:
        if not text.strip():
            return

        m_write = _WRITING_RE.search(text)
        if m_write and self._file_sizes:
            idx = min(self._wrote_count, len(self._file_sizes) - 1)
            pct = int(m_write.group(1)) / 100.0
            overall = (self._done_size + pct * self._file_sizes[idx]) / self._total_size
            self._set_progress(overall)

        m_wrote = _WROTE_RE.search(text)
        if m_wrote:
            idx = min(self._wrote_count, len(self._file_sizes) - 1)
            self._done_size += self._file_sizes[idx] if self._file_sizes else 0
            self._wrote_count += 1
            self._set_progress(self._done_size / self._total_size if self._total_size else 0.0)

        if "error" in text.casefold() or "failed" in text.casefold() or "Fatal" in text:
            self._last_fail = text.strip()

        if "error" in text.casefold() or "failed" in text.casefold() or "Fatal" in text:
            level = "error"
        elif "Hash of data verified" in text or "Wrote " in text or "Leaving" in text:
            level = "ok"
        else:
            level = "info"
        self._write_flash(text, level)
        self.line_received.emit(text, level)

    def _on_process_finished(self, exit_code: int, _exit_status) -> None:
        self._flush_buffer()
        if self._cancelled:
            self._emit_finished(False, "Прошивка отменена оператором")
        elif exit_code == 0 and self._wrote_count >= len(self._files) and self._files:
            self._set_progress(1.0)
            self._emit_finished(True, "Устройство готово")
        elif self._last_fail:
            self._emit_finished(False, self._last_fail)
        else:
            self._emit_finished(
                False,
                f"esptool завершился без полной записи файлов (код {exit_code}, записано {self._wrote_count} из {len(self._files)})",
            )

    def _on_process_error(self, _error) -> None:
        if self._proc is not None and self._proc.state() == QProcess.ProcessState.NotRunning:
            self._emit_finished(False, "Не удалось запустить esptool")


__all__ = [
    "LaurelService",
    "check_esp32",
    "preflight_laurel",
    "resolve_esptool",
    "resolve_files",
    "resolve_fw_dir",
]
