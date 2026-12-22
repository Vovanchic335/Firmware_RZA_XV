#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Офлайн smoke-тесты для gui/app/flasher_backend (порт загрузчика на Python 3).

Без сети и без железа. Проверяет:
  - config: профили устройств, константы
  - xmodem: создание/проверка кадров, приём/передача (мок COM)
  - bootloader_cli: CRC, YMODEM кадры, прогресс
  - bootloader_svc: парсер строк, check_lines, send_cmd
  - main: разбор аргументов командной строки
  - stlink: класс существует, константы

Запуск: cd gui && python -m scripts.flasher_smoke_test
"""

from __future__ import annotations

import sys
import os

# Добавляем gui/ в путь импорта
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.flasher_backend import config, xmodem, bootloader_svc, bootloader_cli, main, stlink

FAILURES = 0


def check(name: str, condition: bool, detail: str = "") -> None:
    global FAILURES
    if condition:
        print(f"  OK: {name}")
    else:
        FAILURES += 1
        print(f"  FAIL: {name} {detail}")


def test_config():
    print("\n=== config.py ===")
    check("g_devices не пуст", len(config.g_devices) == 7)
    check("altey01_base в g_devices", "altey01_base" in config.g_devices)
    check("altey01_base name", config.g_devices["altey01_base"]["name"] == "Алтей-01")
    check("altey01_base code", config.g_devices["altey01_base"]["code"] == 6)
    check("altey01_base mcu", config.g_devices["altey01_base"]["mcu"] == "STM32F42xxx/F43xxx")
    check("altey01_base bldr template", config.g_devices["altey01_base"]["bldr_file_template"] ==
          "firmware/altey01_base/altey_01_bootloader-emmc-fat-Release.hex")
    check("altey01_base fw template", config.g_devices["altey01_base"]["fw_image_file_template"] ==
          "firmware/altey01_base/imt_fw_altey01_master-emmc_*.enc")
    check("limeplus dual core", config.g_devices["limeplus"]["is_dual_core_h7"] is True)
    check("limeplus cm7_boot_addr", config.g_devices["limeplus"]["cm7_boot_addr"] == 0x080A)
    check("BIN_DIRNAME", config.BIN_DIRNAME == "bin")
    check("JSON_FILE", config.JSON_FILE == "client_secrets1.json")
    check("URL_LOGIN", config.URL_LOGIN == "http://cheblab.com:88/accounts/login/")
    check("GDRIVE_MAX_RETRIES", config.GDRIVE_MAX_RETRIES == 5)
    check("STLINK_MAX_RETRIES", config.STLINK_MAX_RETRIES == 5)
    check("SECTOR_WRITE_MAX_RETRIES", config.SECTOR_WRITE_MAX_RETRIES == 2)


def test_xmodem():
    print("\n=== xmodem.py ===")
    # Проверка xmodem_check_frame
    frame_ok = bytearray(3 + 128 + 1)
    frame_ok[0] = xmodem.ASCII.SOH
    frame_ok[1] = 1
    frame_ok[2] = ~1 & 0xFF
    for i in range(128):
        frame_ok[3 + i] = 0x41
    frame_ok[3 + 128] = sum(frame_ok[3:-1]) & 0xFF
    check("xmodem_check_frame valid", xmodem.xmodem_check_frame(bytes(frame_ok)) is True)

    frame_bad = bytearray(frame_ok)
    frame_bad[3] = 0x42  # изменим данные → контрольная сумма не совпадёт
    check("xmodem_check_frame invalid checksum", xmodem.xmodem_check_frame(bytes(frame_bad)) is False)

    check("xmodem_check_frame None", xmodem.xmodem_check_frame(None) is False)
    check("xmodem_check_frame empty", xmodem.xmodem_check_frame(b"") is False)
    check("xmodem_check_frame EOT", xmodem.xmodem_check_frame(bytes([xmodem.ASCII.EOT])) is True)

    # Проверка xmodem_make_frame
    frame = xmodem.xmodem_make_frame(1, b"test data")
    check("xmodem_make_frame size", len(frame) == 3 + 128 + 1)
    check("xmodem_make_frame SOH", frame[0] == 0x01)
    check("xmodem_make_frame seq", frame[1] == 1)
    check("xmodem_make_frame seq_inv", frame[2] == (~1 & 0xFF))
    check("xmodem_make_frame padding", all(b == 0x1A for b in frame[3 + 9:3 + 128]))


def test_bootloader_cli():
    print("\n=== bootloader_cli.py ===")
    # CRC
    crc1 = bootloader_cli.ymodem_crc(b"")
    check("ymodem_crc empty", crc1 == 0)
    crc2 = bootloader_cli.ymodem_crc(b"\x01\x02\x03")
    check("ymodem_crc nonzero", isinstance(crc2, int) and 0 <= crc2 <= 0xFFFF)

    # Кадр
    frame = bootloader_cli.ymodem_make_frame(1, b"A" * 100)
    check("ymodem_make_frame size", len(frame) == 3 + 1024 + 2)
    check("ymodem_make_frame STX", frame[0] == 0x02)
    check("ymodem_make_frame seq", frame[1] == 1)

    # CRC таблицы
    check("crctable len", len(bootloader_cli.crctable) == 256)


def test_bootloader_svc():
    print("\n=== bootloader_svc.py ===")
    # check_lines
    lines = ["* Device UID: [12 34 56 78]", "* Some other line"]
    m = bootloader_svc.check_lines(r"^\* Device UID: \[", lines)
    check("check_lines match", m == "* Device UID: [12 34 56 78]")
    m2 = bootloader_svc.check_lines(r"^.*nonexistent", lines)
    check("check_lines no match", m2 is None)

    # print_char_to_stdout (не падает)
    import io
    old_stdout = sys.stdout
    sys.stdout = io.StringIO()
    bootloader_svc.print_char_to_stdout(65)  # 'A'
    bootloader_svc.print_char_to_stdout(10)   # \n
    bootloader_svc.print_char_to_stdout(0x01)  # непечатаемый
    out = sys.stdout.getvalue()
    sys.stdout = old_stdout
    check("print_char_to_stdout printable", "A" in out)
    check("print_char_to_stdout newline", "\n" in out)
    check("print_char_to_stdout special", "Got char: 0x01" in out)

    # send_cmd (не падает, просто пишет в stdout и порт)
    class FakePort:
        def write(self, data):
            pass

    bootloader_svc.send_cmd(FakePort(), "info")
    check("send_cmd no exception", True)


def test_main():
    print("\n=== main.py ===")
    # Разбор аргументов
    old_argv = sys.argv
    sys.argv = ["main.py", "-p", "COM50", "-b", "115200",
                "--user", "testuser", "--pwd", "testpass",
                "-d", "altey01_base"]
    try:
        opts = main.parse_command_line_arguments()
    finally:
        sys.argv = old_argv
    check("parse port", opts.port == "COM50")
    check("parse baud", opts.baud == "115200")
    check("parse user", opts.user == "testuser")
    check("parse pwd", opts.pwd == "testpass")
    check("parse dev_type", opts.dev_type == "altey01_base")

    # read_dev_uid
    lines = ["* Device UID: [29 72 53 4e  37 39 39 09  51 4c 38 30]"]
    uid = main.read_dev_uid(lines)
    check("read_dev_uid", uid == "2972534e37393909514c3830")

    # read_production_info
    lines = ["Device(6): serial number: 24511, production date: 2026-12-18 05:30"]
    info = main.read_production_info(lines)
    check("read_production_info", info is not None and info["serial_number"] == 24511)


def test_stlink():
    print("\n=== stlink.py ===")
    check("Stlink class exists", stlink.Stlink is not None)
    s = stlink.Stlink("altey01_base")
    check("Stlink init", s.device_type == "altey01_base")
    check("Stlink conargs", "port=SWD" in s.conargs)


def test_imports():
    print("\n=== Импорты ===")
    check("config импортируется", config is not None)
    check("xmodem импортируется", xmodem is not None)
    check("bootloader_svc импортируется", bootloader_svc is not None)
    check("bootloader_cli импортируется", bootloader_cli is not None)
    check("gdrive импортируется", __import__("app.flasher_backend.gdrive", fromlist=["GDrive"]) is not None)
    check("prodServer импортируется", __import__("app.flasher_backend.prodServer", fromlist=["authorize"]) is not None)
    check("main импортируется", main is not None)
    check("stlink импортируется", stlink is not None)


if __name__ == "__main__":
    test_imports()
    test_config()
    test_xmodem()
    test_bootloader_cli()
    test_bootloader_svc()
    test_main()
    test_stlink()

    print(f"\n{'=' * 40}")
    if FAILURES == 0:
        print("ВСЕ ТЕСТЫ ПРОЙДЕНЫ")
        sys.exit(0)
    else:
        print(f"ПРОВАЛОВ: {FAILURES}")
        sys.exit(1)
