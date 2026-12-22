# -*- coding: utf-8 -*-
"""Серийный слой прошивки: работа с COM-портом, парсер ответов загрузчика,
XMODEM-приём/передача файлов prod_info / dev_info / key_grpx.

Перенесено из Firmware_OLD/imt_dev_init/bootloader/bootloader_svc.py и
адаптировано для Python 3. Состояние парсера (BtldrParseState) и формат
вывода маркеров оставлены без изменений для совместимости с gui/app/flasher.py.
"""

from __future__ import annotations

import re
import sys
import time
from enum import Enum
from typing import Optional

import serial

try:
    from . import config
    from . import xmodem
except ImportError:
    import config
    import xmodem
except ImportError:
    import config
    import xmodem


class Terminal:
    """Цветной вывод в консоль (ansi-коды). В пайпе цвета игнорируются."""

    BTLDR_INFO = "\033[34m"
    BTLDR_LOG = "\033[94m"
    CMD = "\033[95m"
    LOG_INFO = "\033[37m"
    LOG_WARN = "\033[93m"
    LOG_ERR = "\033[31m"
    LOG_SUCC = "\033[92m"
    flag_enable_colors = False

    def __init__(self, enable_colors: bool | None = None) -> None:
        if enable_colors is not None:
            Terminal.flag_enable_colors = enable_colors

    @staticmethod
    def set_color(color: str) -> None:
        if Terminal.flag_enable_colors:
            sys.stdout.write(color)

    @staticmethod
    def reset_colors() -> None:
        if Terminal.flag_enable_colors:
            sys.stdout.write("\033[0m")


def log_info(msg: str) -> None:
    Terminal.set_color(Terminal.LOG_INFO)
    print("# %s" % msg)
    Terminal.reset_colors()


def log_warn(msg: str) -> None:
    Terminal.set_color(Terminal.LOG_WARN)
    print("# %s" % msg)
    Terminal.reset_colors()


def log_err(msg: str) -> None:
    Terminal.set_color(Terminal.LOG_ERR)
    print("# %s" % msg)
    Terminal.reset_colors()


def log_succ(msg: str) -> None:
    Terminal.set_color(Terminal.LOG_SUCC)
    print("# %s" % msg)
    Terminal.reset_colors()


def cmd_get_info(com_port: serial.Serial, flag_production_info_ready: bool, uid_str: str) -> bool:
    """Получить dev_uid или dev_info с устройства через XMODEM."""
    if not flag_production_info_ready:
        file_name = config.BIN_DIRNAME + "/dev_uid_%s.bin" % uid_str
        log_info("Read: %s" % file_name)
        send_cmd(com_port, "send_dev_uid")
    else:
        file_name = config.BIN_DIRNAME + "/dev_info_%s.bin" % uid_str
        log_info("Read: %s" % file_name)
        send_cmd(com_port, "send_dev_info")

    com_port.timeout = 5
    if read_from_serial_until_prompt(com_port, max_num_lines=3):
        log_err("Error: xmodem session wasn't started")
        return False

    data = xmodem.xmodem_receive(com_port, timeout=3.0)
    if data is None:
        log_err("Error: failed to get dev_info - empty response")
        return False
    sys.stdout.write("\n")
    log_succ("Write dev_uid to file: %s" % file_name)
    with open(file_name, "wb") as fd:
        fd.write(data)
    read_from_serial_until_prompt(com_port)
    return True


def cmd_set_prod_info(com_port: serial.Serial, flag_production_info_ready: bool, uid_str: str) -> bool:
    """Записать prod_info в устройство через XMODEM."""
    if flag_production_info_ready:
        log_err("Error: Device production info already configured")
        return False
    file_name = config.BIN_DIRNAME + "/dev_prod_info_%s.bin" % uid_str
    log_info("Write device production info from file: %s" % file_name)
    send_cmd(com_port, "write_dev_info")
    com_port.timeout = 3.0
    if not read_from_serial_until_eot(com_port, timeout=3):
        log_err("Error: xmodem session wasn't started")
        return False
    try:
        with open(file_name, "rb") as fd:
            data = fd.read()
            xmodem.xmodem_send(com_port, data, timeout=3)
    except OSError as ex:
        log_err("Error: %s" % str(ex))
        return False
    com_port.timeout = 5
    if not read_from_serial_until_reset(com_port):
        log_err("Error: failed to set production info")
        return False
    sys.stdout.write("\n")
    return True


def cmd_set_key(com_port: serial.Serial, flag_production_info_ready: bool, uid_str: str) -> bool:
    """Записать KEY_GRP_X в устройство через XMODEM."""
    if not flag_production_info_ready:
        log_err("Error: Device production info is not configured yet")
        return False
    file_name = config.BIN_DIRNAME + "/dev_key_grpX_%s.bin" % uid_str
    log_info("Write KEY_GRP_X from file: %s" % file_name)
    send_cmd(com_port, "write_key_grp_x")
    com_port.timeout = 3.0
    if not read_from_serial_until_eot(com_port, timeout=3):
        log_err("Error: xmodem session wasn't started")
        return False
    try:
        with open(file_name, "rb") as fd:
            data = fd.read()
            xmodem.xmodem_send(com_port, data, timeout=3)
    except OSError as ex:
        log_err("Error: %s" % str(ex))
        return False
    com_port.timeout = 5
    if not read_from_serial_until_reset(com_port):
        log_err("Error: failed to write KEY_GRP_X")
        return False
    sys.stdout.write("\n")
    return True


def cmd_erase_keys(com_port: serial.Serial, flag_production_info_ready: bool, uid_str: str) -> bool:
    """Стереть ключи в устройстве через XMODEM."""
    if not flag_production_info_ready:
        log_err("Error: Device production info is not configured yet")
        return False
    file_name = "dev_erase_cmd_%s.bin" % uid_str
    log_info("Erase KEYS: %s" % file_name)
    send_cmd(com_port, "erase_keys")
    com_port.timeout = 3.0
    if not read_from_serial_until_eot(com_port, timeout=3):
        log_err("Error: xmodem session wasn't started")
        return False
    try:
        with open(file_name, "rb") as fd:
            data = fd.read()
            xmodem.xmodem_send(com_port, data, timeout=3)
    except OSError as ex:
        log_err("Error: %s" % str(ex))
        return False
    com_port.timeout = 8
    if not read_from_serial_until_reset(com_port):
        log_err("Error: failed to erase keys")
        return False
    sys.stdout.write("\n")
    return True


def print_char_to_stdout(char: int) -> None:
    """Напечатать символ в stdout (с учетом управляющих кодов)."""
    if 32 <= char < 128:
        sys.stdout.write(chr(char))
    elif char == 0x0A:  # \n
        sys.stdout.write(chr(char))
    elif char == 0x08:  # \b
        sys.stdout.write(chr(char))
    elif char == 0x0D:  # \r
        pass
    else:
        print("Got char: 0x%02x" % char)


def read_char_from_com_port(com_port: serial.Serial) -> Optional[int]:
    """Прочитать один байт из COM-порта. Возврат: int (0..255) или None."""
    assert isinstance(com_port, serial.Serial)
    data = com_port.read(size=1)
    if len(data) == 0:
        return None
    return data[0]


class BtldrParseState(Enum):
    WAIT_CR = 0
    WAIT_LF = 1
    WAIT_PREFIX = 2
    PROMPT_FOUND = 3
    MSG_FOUND = 4
    LOG_FOUND = 5
    STR_BEG_FOUND = 6


def read_from_serial_until_prompt(
    com_port: serial.Serial, lines: Optional[list[str]] = None, max_num_lines: Optional[int] = None
) -> bool:
    """Читать до приглашения загрузчика '$ '."""
    if lines is None:
        lines = []
    assert isinstance(lines, list)
    state = BtldrParseState.WAIT_CR
    line_buf = ""
    while True:
        flag_print_to_stdout = True
        char = read_char_from_com_port(com_port)
        if char is None:
            return False
        if state == BtldrParseState.WAIT_CR:
            if char == 0x0D:  # \r
                state = BtldrParseState.WAIT_LF
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_LF:
            if char == 0x0A:  # \n
                Terminal.set_color(Terminal.BTLDR_LOG)
                state = BtldrParseState.WAIT_PREFIX
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_PREFIX:
            if char == 0x24:  # '$'
                flag_print_to_stdout = False
                state = BtldrParseState.PROMPT_FOUND
            elif char == 0x2A:  # '*'
                line_buf = chr(char)
                Terminal.set_color(Terminal.BTLDR_INFO)
                state = BtldrParseState.MSG_FOUND
            elif char == 0x3E:  # '>'
                line_buf = chr(char)
                Terminal.set_color(Terminal.BTLDR_LOG)
                state = BtldrParseState.LOG_FOUND
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.PROMPT_FOUND:
            if char == 0x20:  # ' '
                return True
            else:
                print_char_to_stdout(0x2A)  # '*'
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.MSG_FOUND:
            if char == 0x0D:  # \r
                lines.append(line_buf)
                if max_num_lines is not None:
                    if len(lines) == max_num_lines:
                        return False
                line_buf = ""
                state = BtldrParseState.WAIT_LF
            else:
                line_buf += chr(char)
        elif state == BtldrParseState.LOG_FOUND:
            if char == 0x0D:  # \r
                lines.append(line_buf)
                line_buf = ""
                state = BtldrParseState.WAIT_LF
        if flag_print_to_stdout:
            print_char_to_stdout(char)


def read_from_serial_until_pattern(com_port: serial.Serial, fin_line_pattern: str, lines: Optional[list[str]] = None) -> bool:
    """Читать до строки, соответствующей regex."""
    assert isinstance(fin_line_pattern, str)
    fin_line_patterns = [fin_line_pattern]
    return read_from_serial_until_patterns(com_port, fin_line_patterns, lines)


def read_from_serial_until_patterns(
    com_port: serial.Serial, fin_line_patterns: list[str], lines: Optional[list[str]] = None
) -> bool:
    if lines is None:
        lines = []
    assert isinstance(lines, list)
    if fin_line_patterns is None:
        return True
    state = BtldrParseState.WAIT_CR
    while True:
        flag_print_to_stdout = True
        char = read_char_from_com_port(com_port)
        if char is None:
            return False
        if state == BtldrParseState.WAIT_CR:
            if char == 0x0D:
                state = BtldrParseState.WAIT_LF
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_LF:
            if char == 0x0A:
                line_buf = ""
                state = BtldrParseState.STR_BEG_FOUND
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.STR_BEG_FOUND:
            if char == 0x0D:
                lines.append(line_buf)
                for fin_pattern in fin_line_patterns:
                    if re.findall(fin_pattern, line_buf):
                        return True
                state = BtldrParseState.WAIT_LF
            else:
                line_buf += chr(char)
        if flag_print_to_stdout:
            print_char_to_stdout(char)


def read_from_serial_until_line(com_port: serial.Serial, fin_line: str, lines: Optional[list[str]] = None) -> bool:
    """Читать до точной строки fin_line."""
    if lines is None:
        lines = []
    assert isinstance(lines, list)
    state = BtldrParseState.WAIT_CR
    line_buf = ""
    while True:
        flag_print_to_stdout = True
        char = read_char_from_com_port(com_port)
        if char is None:
            return False
        if state == BtldrParseState.WAIT_CR:
            if char == 0x0D:
                state = BtldrParseState.WAIT_LF
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_LF:
            if char == 0x0A:
                Terminal.set_color(Terminal.BTLDR_LOG)
                state = BtldrParseState.WAIT_PREFIX
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_PREFIX:
            if char == 0x24:  # '$'
                flag_print_to_stdout = False
                state = BtldrParseState.PROMPT_FOUND
            elif char == 0x2A:  # '*'
                line_buf = chr(char)
                Terminal.set_color(Terminal.BTLDR_INFO)
                state = BtldrParseState.MSG_FOUND
            elif char == 0x3E:  # '>'
                line_buf = chr(char)
                Terminal.set_color(Terminal.BTLDR_LOG)
                state = BtldrParseState.LOG_FOUND
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.PROMPT_FOUND:
            if char == 0x20:  # ' '
                return False
            else:
                print_char_to_stdout(0x2A)
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.MSG_FOUND:
            if char == 0x0D:
                lines.append(line_buf)
                if line_buf == fin_line:
                    return True
                line_buf = ""
                state = BtldrParseState.WAIT_LF
            else:
                line_buf += chr(char)
        elif state == BtldrParseState.LOG_FOUND:
            if char == 0x0D:
                lines.append(line_buf)
                line_buf = ""
                state = BtldrParseState.WAIT_LF
        if flag_print_to_stdout:
            print_char_to_stdout(char)


def read_from_serial_until_eot(com_port: serial.Serial, timeout: float = 3.0) -> bool:
    """Читать до символа EOT (0x15) или таймаута."""
    state = BtldrParseState.WAIT_CR
    line_buf = ""
    t0 = time.time()
    while True:
        flag_print_to_stdout = True
        char = read_char_from_com_port(com_port)
        if char is None:
            return False
        if state == BtldrParseState.WAIT_CR:
            if char == 0x0D:
                state = BtldrParseState.WAIT_LF
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_LF:
            if char == 0x0A:
                Terminal.set_color(Terminal.BTLDR_LOG)
                state = BtldrParseState.WAIT_PREFIX
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_PREFIX:
            if char == 0x24:  # '$'
                flag_print_to_stdout = False
                state = BtldrParseState.PROMPT_FOUND
            elif char == 0x2A:  # '*'
                line_buf = chr(char)
                Terminal.set_color(Terminal.BTLDR_INFO)
                state = BtldrParseState.MSG_FOUND
            elif char == 0x3E:  # '>'
                line_buf = chr(char)
                Terminal.set_color(Terminal.BTLDR_LOG)
                state = BtldrParseState.LOG_FOUND
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.PROMPT_FOUND:
            if char == 0x20:  # ' '
                return False
            else:
                print_char_to_stdout(0x2A)
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.MSG_FOUND:
            if char == 0x0D:
                line_buf = ""
                state = BtldrParseState.WAIT_LF
            else:
                line_buf += chr(char)
        elif state == BtldrParseState.LOG_FOUND:
            if char == 0x0D:
                line_buf = ""
                state = BtldrParseState.WAIT_LF
        if flag_print_to_stdout:
            print_char_to_stdout(char)
        if char == 0x15:  # EOT
            return True
        if time.time() - t0 > timeout:
            return False


def read_from_serial_until_reset(com_port: serial.Serial) -> bool:
    return read_from_serial_until_line(
        com_port, "* Reset - now rebooting to check and run firmware"
    )


def read_from_serial_until_eol(com_port: serial.Serial) -> bool:
    """Читать до конца строки (\r\n)."""
    state = 0
    while True:
        char = read_char_from_com_port(com_port)
        if char is None:
            return False
        print_char_to_stdout(char)
        if state == 0:
            if char == 0x0D:
                state = 1
            else:
                state = 0
        elif state == 1:
            if char == 0x0A:
                return True


def send_cmd(com_port: serial.Serial, cmd: str) -> None:
    """Отправить команду загрузчику (побайтово с задержкой)."""
    Terminal.set_color(Terminal.CMD)
    print("$ %s" % cmd)
    for c in cmd:
        com_port.write(bytes([ord(c)]))
        time.sleep(0.01)
    com_port.write(b"\r")


def change_baud(com_port: serial.Serial, baud: int) -> bool:
    """Сменить скорость COM-порта."""
    send_cmd(com_port, "baud %d" % baud)
    read_from_serial_until_eol(com_port)
    read_from_serial_until_eol(com_port)
    com_port.baudrate = baud
    com_port.write(b"\r")
    return read_from_serial_until_prompt(com_port)


def check_lines(reg_ex: str, lines_buf: list[str]) -> Optional[str]:
    """Найти в списке строк строку, соответствующей regex."""
    m = re.compile(reg_ex)
    for line in lines_buf:
        if m.match(line):
            return line
    return None


__all__ = [
    "Terminal",
    "log_info",
    "log_warn",
    "log_err",
    "log_succ",
    "cmd_get_info",
    "cmd_set_prod_info",
    "cmd_set_key",
    "cmd_erase_keys",
    "print_char_to_stdout",
    "read_char_from_com_port",
    "read_from_serial_until_prompt",
    "read_from_serial_until_pattern",
    "read_from_serial_until_patterns",
    "read_from_serial_until_line",
    "read_from_serial_until_eot",
    "read_from_serial_until_reset",
    "read_from_serial_until_eol",
    "send_cmd",
    "change_baud",
    "check_lines",
]
