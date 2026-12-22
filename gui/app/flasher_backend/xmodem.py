# -*- coding: utf-8 -*-
"""XMODEM протокол (128-байт кадры) для передачи prod_info / dev_info / key_grpx.

Перенесено из Firmware_OLD/imt_dev_init/bootloader/xmodem.py и адаптировано
для Python 3. Логика протокола оставлена без изменений.
"""

from __future__ import annotations

import serial
from enum import Enum


class ASCII:
    SOH = 0x01
    STX = 0x02
    ETX = 0x03
    EOT = 0x04
    ACK = 0x06
    NAK = 0x15


def xmodem_check_frame(frame: bytes | None) -> bool:
    """Проверить XMODEM кадр: SOH, seq, ~seq, 128 data, checksum."""
    if frame is None:
        return False
    if len(frame) == 0:
        return False
    frame_type = frame[0]
    if len(frame) == 1:
        return frame_type == ASCII.EOT
    if len(frame) != 3 + 128 + 1:
        return False
    if frame_type != ASCII.SOH:
        return False
    if frame[1] != (~frame[2] & 0xFF):
        return False
    check_sum = 0
    for x in frame[3:-1]:
        check_sum = (check_sum + x) & 0xFF
    return check_sum == frame[-1]


def xmodem_send_resp(com_port: serial.Serial, val: int) -> None:
    """Отправить один байт ответа в COM-порт."""
    assert isinstance(com_port, serial.Serial)
    com_port.reset_input_buffer()
    buf = bytes([val])
    com_port.write(buf)
    com_port.flushOutput()


def xmodem_receive(com_port: serial.Serial, timeout: float) -> bytes | None:
    """Принять данные по XMODEM (128-байт кадры). Возврат: содержимое или None при ошибке."""
    assert isinstance(com_port, serial.Serial)
    com_port.timeout = timeout

    content = bytearray()
    prev_seq_num = 1
    exp_seq_num = 1
    retry_cnt = 0

    xmodem_send_resp(com_port, ASCII.NAK)

    while True:
        if retry_cnt > 3:
            return None
        frame = com_port.read(size=3 + 128 + 1)
        if not xmodem_check_frame(frame):
            retry_cnt += 1
            xmodem_send_resp(com_port, ASCII.NAK)
            continue
        if frame[0] == ASCII.EOT:
            xmodem_send_resp(com_port, ASCII.ACK)
            return bytes(content)
        seq_num = frame[1]
        if seq_num == exp_seq_num:
            retry_cnt = 0
            content.extend(frame[3:-1])
            prev_seq_num = exp_seq_num
            exp_seq_num = (exp_seq_num + 1) & 0xFF
            xmodem_send_resp(com_port, ASCII.ACK)
        else:
            retry_cnt += 1
            if seq_num == prev_seq_num:
                xmodem_send_resp(com_port, ASCII.ACK)
            else:
                xmodem_send_resp(com_port, ASCII.NAK)


def xmodem_make_frame(seq_num: int, data: bytes | bytearray) -> bytearray:
    """Сформировать XMODEM кадр SOH."""
    frame = bytearray(3 + 128 + 1)
    frame[0] = 0x01
    frame[1] = seq_num
    frame[2] = ~seq_num & 0xFF
    control_sum = 0
    for i in range(len(data)):
        frame[3 + i] = data[i]
        control_sum += data[i]
    for i in range(len(data), 128):
        frame[3 + i] = 0x1A
        control_sum += 0x1A
    frame[3 + 128] = control_sum & 0xFF
    return frame


def read_char_from_com_port(com_port: serial.Serial) -> int | None:
    """Прочитать один байт из COM-порта. Возврат: int (0..255) или None при таймауте."""
    assert isinstance(com_port, serial.Serial)
    data = com_port.read(size=1)
    if len(data) == 0:
        return None
    return data[0]


def xmodem_send(com_port: serial.Serial, data: bytes | bytearray, timeout: float) -> bool:
    """Отправить данные по XMODEM. Возврат: True при успехе."""
    assert isinstance(com_port, serial.Serial)
    retry_cnt = 0
    ofs = 0
    seq_num = 1

    com_port.timeout = 1
    while True:
        retry_cnt += 1
        if retry_cnt > 10:
            break
        char = read_char_from_com_port(com_port)
        if char is None:
            continue
        if char == ASCII.NAK:
            break

    com_port.timeout = timeout
    while ofs < len(data):
        block = data[ofs:ofs + 128]
        frame = xmodem_make_frame(seq_num, block)
        retry_cnt = 0
        while True:
            retry_cnt += 1
            if retry_cnt > 4:
                return False
            com_port.reset_input_buffer()
            com_port.write(frame)
            char = read_char_from_com_port(com_port)
            if char is None:
                continue
            if char == ASCII.ACK:
                seq_num = (seq_num + 1) & 0xFF
                ofs += 128
                break
            elif char == ASCII.NAK:
                continue
            elif char == ASCII.ETX:
                char = read_char_from_com_port(com_port)
                if char is None:
                    return False
                if char == ASCII.ETX:
                    return False

    retry_cnt = 0
    while True:
        retry_cnt += 1
        if retry_cnt > 4:
            return False
        com_port.reset_input_buffer()
        com_port.write(bytes([ASCII.EOT]))
        char = read_char_from_com_port(com_port)
        if char is None:
            return True
        if char == ASCII.ACK:
            return True


__all__ = [
    "ASCII",
    "xmodem_check_frame",
    "xmodem_send_resp",
    "xmodem_receive",
    "xmodem_make_frame",
    "read_char_from_com_port",
    "xmodem_send",
]
