# -*- coding: utf-8 -*-
"""YMODEM протокол (1024-байт кадры) для передачи образа стартовой прошивки.

Перенесено из Firmware_OLD/imt_dev_init/bootloader/bootloader_cli.py и
адаптировано для Python 3. Логика протокола, формат вывода прогресса
(\rNN.NN%) и маркеры оставлены без изменений для совместимости с gui/flasher.py.
"""

from __future__ import annotations

import math
import sys
import time
from enum import Enum
from typing import Optional

import serial

try:
    from . import bootloader_svc
except ImportError:
    import bootloader_svc


crctable = [
    0x0000, 0x1021, 0x2042, 0x3063, 0x4084, 0x50A5, 0x60C6, 0x70E7,
    0x8108, 0x9129, 0xA14A, 0xB16B, 0xC18C, 0xD1AD, 0xE1CE, 0xF1EF,
    0x1231, 0x0210, 0x3273, 0x2252, 0x52B5, 0x4294, 0x72F7, 0x62D6,
    0x9339, 0x8318, 0xB37B, 0xA35A, 0xD3BD, 0xC39C, 0xF3FF, 0xE3DE,
    0x2462, 0x3443, 0x0420, 0x1401, 0x64E6, 0x74C7, 0x44A4, 0x5485,
    0xA56A, 0xB54B, 0x8528, 0x9509, 0xE5EE, 0xF5CF, 0xC5AC, 0xD58D,
    0x3653, 0x2672, 0x1611, 0x0630, 0x76D7, 0x66F6, 0x5695, 0x46B4,
    0xB75B, 0xA77A, 0x9719, 0x8738, 0xF7DF, 0xE7FE, 0xD79D, 0xC7BC,
    0x48C4, 0x58E5, 0x6886, 0x78A7, 0x0840, 0x1861, 0x2802, 0x3823,
    0xC9CC, 0xD9ED, 0xE98E, 0xF9AF, 0x8948, 0x9969, 0xA90A, 0xB92B,
    0x5AF5, 0x4AD4, 0x7AB7, 0x6A96, 0x1A71, 0x0A50, 0x3A33, 0x2A12,
    0xDBFD, 0xCBDC, 0xFBBF, 0xEB9E, 0x9B79, 0x8B58, 0xBB3B, 0xAB1A,
    0x6CA6, 0x7C87, 0x4CE4, 0x5CC5, 0x2C22, 0x3C03, 0x0C60, 0x1C41,
    0xEDAE, 0xFD8F, 0xCDEC, 0xDDCD, 0xAD2A, 0xBD0B, 0x8D68, 0x9D49,
    0x7E97, 0x6EB6, 0x5ED5, 0x4EF4, 0x3E13, 0x2E32, 0x1E51, 0x0E70,
    0xFF9F, 0xEFBE, 0xDFDD, 0xCFFC, 0xBF1B, 0xAF3A, 0x9F59, 0x8F78,
    0x9188, 0x81A9, 0xB1CA, 0xA1EB, 0xD10C, 0xC12D, 0xF14E, 0xE16F,
    0x1080, 0x00A1, 0x30C2, 0x20E3, 0x5004, 0x4025, 0x7046, 0x6067,
    0x83B9, 0x9398, 0xA3FB, 0xB3DA, 0xC33D, 0xD31C, 0xE37F, 0xF35E,
    0x02B1, 0x1290, 0x22F3, 0x32D2, 0x4235, 0x5214, 0x6277, 0x7256,
    0xB5EA, 0xA5CB, 0x95A8, 0x8589, 0xF56E, 0xE54F, 0xD52C, 0xC50D,
    0x34E2, 0x24C3, 0x14A0, 0x0481, 0x7466, 0x6447, 0x5424, 0x4405,
    0xA7DB, 0xB7FA, 0x8799, 0x97B8, 0xE75F, 0xF77E, 0xC71D, 0xD73C,
    0x26D3, 0x36F2, 0x0691, 0x16B0, 0x6657, 0x7676, 0x4615, 0x5634,
    0xD94C, 0xC96D, 0xF90E, 0xE92F, 0x99C8, 0x89E9, 0xB98A, 0xA9AB,
    0x5844, 0x4865, 0x7806, 0x6827, 0x18C0, 0x08E1, 0x3882, 0x28A3,
    0xCB7D, 0xDB5C, 0xEB3F, 0xFB1E, 0x8BF9, 0x9BD8, 0xABBB, 0xBB9A,
    0x4A75, 0x5A54, 0x6A37, 0x7A16, 0x0AF1, 0x1AD0, 0x2AB3, 0x3A92,
    0xFD2E, 0xED0F, 0xDD6C, 0xCD4D, 0xBDAA, 0xAD8B, 0x9DE8, 0x8DC9,
    0x7C26, 0x6C07, 0x5C64, 0x4C45, 0x3CA2, 0x2C83, 0x1CE0, 0x0CC1,
    0xEF1F, 0xFF3E, 0xCF5D, 0xDF7C, 0xAF9B, 0xBFBA, 0x8FD9, 0x9FF8,
    0x6E17, 0x7E36, 0x4E55, 0x5E74, 0x2E93, 0x3EB2, 0x0ED1, 0x1EF0,
]


def print_char_to_stdout(char: int) -> None:
    """Напечатать символ в stdout (с учетом управляющих кодов)."""
    if 32 <= char < 128:
        sys.stdout.write(chr(char))
    elif char == 0x0A:
        sys.stdout.write(chr(char))
    elif char == 0x08:
        sys.stdout.write(chr(char))
    elif char == 0x0D:
        pass
    else:
        print("Got char: 0x%02x" % char)


def read_char_from_com_port(com_port: serial.Serial) -> Optional[int]:
    """Прочитать один байт из COM-порта."""
    assert isinstance(com_port, serial.Serial)
    data = com_port.read(size=1)
    if len(data) == 0:
        return None
    return data[0]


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


class BtldrParseState(Enum):
    WAIT_CR = 0
    WAIT_LF = 1
    WAIT_PREFIX = 2
    PROMPT_FOUND = 3
    MSG_FOUND = 4
    LOG_FOUND = 5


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
            if char == 0x0D:
                state = BtldrParseState.WAIT_LF
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_LF:
            if char == 0x0A:
                state = BtldrParseState.WAIT_PREFIX
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.WAIT_PREFIX:
            if char == 0x24:  # '$'
                flag_print_to_stdout = False
                state = BtldrParseState.PROMPT_FOUND
            elif char == 0x2A:  # '*'
                line_buf = chr(char)
                state = BtldrParseState.MSG_FOUND
            elif char == 0x3E:  # '>'
                line_buf = chr(char)
                state = BtldrParseState.LOG_FOUND
            else:
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.PROMPT_FOUND:
            if char == 0x20:  # ' '
                return True
            else:
                print_char_to_stdout(0x2A)
                state = BtldrParseState.WAIT_CR
        elif state == BtldrParseState.MSG_FOUND:
            if char == 0x0D:
                lines.append(line_buf)
                if max_num_lines is not None:
                    if len(lines) == max_num_lines:
                        return False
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


def read_from_serial_until_c(com_port: serial.Serial) -> None:
    """Ждать символ 'C' (начало YMODEM сессии от устройства)."""
    while True:
        char = read_char_from_com_port(com_port)
        if char is None:
            continue
        print_char_to_stdout(char)
        if char == 0x43:  # 'C'
            return


def send_cmd(com_port: serial.Serial, cmd: str) -> None:
    """Отправить команду загрузчику."""
    print("$ %s" % cmd)
    for c in cmd:
        com_port.write(bytes([ord(c)]))
        time.sleep(0.01)
    com_port.write(b"\r")


def change_baud(com_port: serial.Serial, baud: int) -> None:
    """Сменить скорость COM-порта."""
    send_cmd(com_port, "baud %d" % baud)
    read_from_serial_until_eol(com_port)
    read_from_serial_until_eol(com_port)
    com_port.baudrate = baud
    com_port.write(b"\r")
    read_from_serial_until_prompt(com_port)


def ymodem_crc(buf: bytes | bytearray, crc: int = 0) -> int:
    """Вычислить CRC-16 для буфера."""
    for char in bytearray(buf):
        crctbl_idx = ((crc >> 8) ^ char) & 0xFF
        crc = ((crc << 8) ^ crctable[crctbl_idx]) & 0xFFFF
    return crc


def ymodem_make_frame(seq_num: int, data: bytes | bytearray) -> bytearray:
    """Сформировать YMODEM кадр SOH с 1024 байтами данных."""
    frame = bytearray(3 + 1024 + 2)
    frame[0] = 0x02  # STX
    frame[1] = seq_num
    frame[2] = ~seq_num & 0xFF
    for i in range(len(data)):
        frame[3 + i] = data[i]
    for i in range(len(data), 128):
        frame[3 + i] = 0x1A
    # YMODEM использует 1024-байт блоки с STX, но 나머지 заполняется 0x1A
    crc = ymodem_crc(frame[3:3 + 1024])
    frame[3 + 1024] = (crc >> 8) & 0xFF
    frame[4 + 1024] = crc & 0xFF
    return frame


def print_progress(delta: float, cnt: int, size: int) -> None:
    """Напечатать прогресс в формате \rNN.NN% NNN KiB N.NN KiB/sec."""
    percent = float(cnt) / size * 100
    percent = math.modf(percent)
    percent1 = int(percent[1])
    percent2 = int(math.modf(percent[0] * 100)[1])
    speed = (float(cnt) / delta) * 1000 / 1024
    speed = math.modf(speed)
    speed1 = int(speed[1])
    speed2 = int(math.modf(speed[0] * 100)[1])
    sys.stdout.write("\r%3d.%02d%%  %5d KiB    %4d.%02d KiB/sec" % (percent1, percent2, cnt / 1024, speed1, speed2))
    sys.stdout.flush()


def ymodem_send(com_port: serial.Serial, file_name: str, cmd_string: str) -> bool:
    """Передать файл прошивки по YMODEM (1024-байт кадры).

    Возврат: True при успехе. Прогресс печатается через \r раз в секунду.
    Ретраи при NAK/таймауте: до 3 попыток на кадр.
    """
    assert isinstance(com_port, serial.Serial)
    try:
        with open(file_name, "rb") as fd:
            data = bytearray(fd.read())
    except OSError as ex:
        sys.stderr.write("Error[%d]: Can't open file %s: %s\n" % (ex.errno, ex.filename, ex.strerror))
        return False

    print("Read file, size=%d" % len(data))
    send_cmd(com_port, cmd_string)
    read_from_serial_until_c(com_port)

    block_size = 1024
    ofs = 0
    seq_num = 1
    prev_delta = 0
    t0 = time.monotonic()
    block = data[ofs:ofs + block_size]
    next_frame = ymodem_make_frame(seq_num, block)

    while ofs < len(data):
        com_port.reset_input_buffer()
        com_port.write(next_frame)
        prev_frame = next_frame
        seq_num = (seq_num + 1) & 0xFF
        ofs += block_size
        block = data[ofs:ofs + block_size]
        next_frame = ymodem_make_frame(seq_num, block)
        
        frame_retries = 0
        max_frame_retries = 3
        while True:
            char = read_char_from_com_port(com_port)
            if char is None:
                frame_retries += 1
                if frame_retries > max_frame_retries:
                    print(u"\nПревышено число попыток передачи кадра")
                    return False
                com_port.reset_input_buffer()
                com_port.write(prev_frame)
                continue
            if char == 0x06:  # ACK
                break
            elif char == 0x15:  # NAK
                frame_retries += 1
                if frame_retries > max_frame_retries:
                    print(u"\nПревышено число NAK на кадр")
                    return False
                com_port.reset_input_buffer()
                com_port.write(prev_frame)
                continue
            elif char == 0x03:  # ETX
                char = read_char_from_com_port(com_port)
                if char is None:
                    return False
                if char == 0x03:
                    return False
        delta = time.monotonic() - t0
        if delta - prev_delta >= 1.0:
            print_progress(delta, ofs, len(data))
            prev_delta = delta

    # EOT phase with retries
    eot_retries = 0
    while True:
        com_port.reset_input_buffer()
        com_port.write(bytes([0x04]))  # EOT
        char = read_char_from_com_port(com_port)
        if char is None:
            eot_retries += 1
            if eot_retries > 5:
                return False
            continue
        if char == 0x06:  # ACK
            break

    delta = time.monotonic() - t0
    print_progress(delta, len(data), len(data))
    sys.stdout.write("\n")
    delta_parts = math.modf(float(delta))
    delta1 = int(delta_parts[1])
    delta2 = int(math.modf(delta_parts[0] * 10)[1])
    print("Firmware image was transferred for %d.%01d seconds" % (delta1, delta2))
    return True


__all__ = [
    "crctable",
    "print_char_to_stdout",
    "read_char_from_com_port",
    "read_from_serial_until_eol",
    "read_from_serial_until_prompt",
    "read_from_serial_until_c",
    "send_cmd",
    "change_baud",
    "ymodem_crc",
    "ymodem_make_frame",
    "print_progress",
    "ymodem_send",
]
