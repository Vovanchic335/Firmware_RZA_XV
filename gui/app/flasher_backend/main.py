# -*- coding: utf-8 -*-
"""Главный модуль прошивки (порт на Python 3).

Оркестрирует весь процесс прошивки устройства РЗА:
  1. Подтверждение старта (Y)
  2. Проверка ST-Link и COM-порта
  3. Проверка Google Диска
  4. Стирание чипа (ST-Link, с ретраями и сбросом RDP/nWRP)
  5. Прошивка загрузчика (ST-Link, с верификацией)
  6. Запуск загрузчика и ожидание перезапуска по питанию
  7. Генерация ключей RSA в устройстве
  8. Идентификация (UID, проверка prod_info)
  9. Скачивание dev_uid, вход на cheblab
  10. Ввод серийного номера (только для новых устройств)
  11. Генерация и запись prod_info (XMODEM)
  12. Чтение dev_info и генерация key_grpx (XMODEM)
  13. Передача образа прошивки (YMODEM)
  14. Финал: "Устройство готово."

Маркеры вывода оставлены идентичными старому загрузчику, чтобы
gui/app/flasher.py мог парсить стадии без изменений.
"""

from __future__ import annotations

import argparse
import getpass
import glob
import logging
import os
import re
import sys
import time
from typing import Optional

import serial

try:
    from . import config
    from . import gdrive
    from . import prodServer
    from . import stlink
    from . import bootloader_svc
    from . import bootloader_cli
    from . import xmodem
except ImportError:
    # Запуск как автономный скрипт (через батник): добавляем родительскую
    # папку в sys.path и используем абсолютные импорты.
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import config
    import gdrive
    import prodServer
    import stlink
    import bootloader_svc
    import bootloader_cli
    import xmodem

log = logging.getLogger(__name__)
gdrv: Optional[gdrive.GDrive] = None
fw_files_source = config.DEFAULT_FIRMWARE_FILES_SOURCE


def clear_work_directory() -> None:
    """Очистить папку bin/ от старых файлов."""
    files = glob.glob("%s/*" % config.BIN_DIRNAME)
    for f in files:
        try:
            os.remove(f)
        except OSError:
            pass


def get_file_by_template(template: str) -> Optional[str]:
    global fw_files_source, gdrv
    if fw_files_source == "gdrive":
        if gdrv is None:
            return None
        return gdrv.get_file_by_template(template)
    else:
        res = glob.glob(config.LOCAL_FIRMWARE_FILES_DIRNAME + "/" + template)
        if len(res) == 1:
            return res[0]
        else:
            return None


def get_bootloader_file(device: str) -> Optional[str]:
    templ_string = config.g_devices[device]["bldr_file_template"]
    res = get_file_by_template(templ_string)
    if not res:
        print(
            "Для устройства {0} не удалось выбрать файл загрузчика по шаблону {1}".format(
                device, templ_string
            )
        )
    return res


def is_2core_device(device: str) -> bool:
    return config.g_devices[device]["is_dual_core_h7"]


def get_fw_image_file(device: str) -> Optional[str]:
    templ_string = config.g_devices[device]["fw_image_file_template"]
    res = get_file_by_template(templ_string)
    if not res:
        print(
            "Для устройства {0} не удалось выбрать файл образа стартовой прошивки по шаблону {1}".format(
                device, templ_string
            )
        )
    return res


def get_fw_image_2core_files(device: str) -> list:
    templ_string = config.g_devices[device]["cm4_fw_image_file_template"]
    cm4_img = get_file_by_template(templ_string)
    if cm4_img:
        templ_string = config.g_devices[device]["cm7_fw_image_file_template"]
        cm7_img = get_file_by_template(templ_string)
    else:
        cm7_img = None

    if not (cm4_img and cm7_img):
        print(
            "Для устройства {0} не удалось выбрать файл образа стартовой прошивки".format(
                device
            )
        )
    return [cm4_img, cm7_img]


def parse_command_line_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("-p", "--port", action="store", required=True, help="COM-port")
    parser.add_argument("-b", "--baud", action="store", required=False, help="Baud")
    parser.add_argument("--progport", action="store", required=False, help="COM-port for firmware download")
    parser.add_argument("--user", action="store", required=False, help="Specify production server user name")
    parser.add_argument("--pwd", action="store", required=False, help="Specify production server user password")
    parser.add_argument("--fs", action="store", required=False, choices=["gdrive", "local"], help="Specify firmware files source")
    parser.add_argument("-d", "--dev_type", action="store", required=True, choices=list(config.g_devices.keys()), help="Specify type of device")
    parser.add_argument("--stm32cli", action="store", required=False, help="Path to STM32_Programmer_CLI.exe")
    opts = parser.parse_args()
    return opts


def read_production_info(lines_buf: list[str]) -> Optional[dict]:
    line = bootloader_svc.check_lines(
        r"^.*Device\(\d+\): serial number: \d+, production date: [\d\- :]*", lines_buf
    )
    if line is not None:
        m = re.match(
            r"^.*Device\((\d+)\): serial number: +(\d+), production date: +(\d{1,4}-\d{1,2}-\d{1,2} \d{1,2}:\d{1,2})",
            line,
        )
        if m is not None:
            return {
                "dev_type_code": int(m.group(1)),
                "serial_number": int(m.group(2)),
                "production_date": m.group(3),
            }
    return None


def read_dev_uid(lines_buf: list[str]) -> Optional[str]:
    line_uid = bootloader_svc.check_lines(r"^\* Device UID: \[", lines_buf)
    if line_uid is None:
        return None
    uid_str = re.match(r"^\* Device UID: \[([\s0-9a-fA-F]*)\]", line_uid).group(1)
    uid_str = "".join(x if x != " " else "" for x in uid_str)
    return uid_str


def kick_connection(com_port: serial.Serial, retry_count: int) -> bool:
    """Переподключиться к загрузчику. При неудаче — попросить перезапуск по питанию."""
    tmp_port_timeout = com_port.timeout
    com_port.timeout = 1
    com_port.close()
    com_port.open()
    com_port.write(b"\r")
    success = bootloader_svc.read_from_serial_until_prompt(com_port)
    while retry_count > 0 and not success:
        print(u"Произведите рестарт по питанию.")
        com_port.timeout = 30
        success = bootloader_svc.read_from_serial_until_prompt(com_port)
        retry_count -= 1
    com_port.timeout = tmp_port_timeout
    if not success:
        print(u"\nНе удалось восстановить соединение.")
    return success


def download_firmware(device: str, com_port: serial.Serial, new_baudrate: Optional[str]) -> bool:
    """Передать образ стартовой прошивки по YMODEM."""
    if new_baudrate is not None and int(new_baudrate) != 115200:
        print(u"\n Изменение скорости обмена на {}".format(new_baudrate))
        bootloader_cli.change_baud(com_port, int(new_baudrate))

    com_port.timeout = 1

    if is_2core_device(device):
        [cm4_fw_img_filename, cm7_fw_img_filename] = get_fw_image_2core_files(device)
        if not (cm4_fw_img_filename and cm7_fw_img_filename):
            return False

        print(
            u"\n Передача в устройство файла стартовой прошивки для CM4: {}".format(
                re.split(r"/|\\\\", cm4_fw_img_filename)[-1]
            )
        )
        if not kick_connection(com_port, 3):
            return False
        if not bootloader_cli.ymodem_send(com_port, cm4_fw_img_filename, "ymodem_cm4"):
            return False
        com_port.timeout = 3
        if not bootloader_svc.read_from_serial_until_pattern(
            com_port, r".*Flash updating finished successfully.*"
        ):
            return False

        print(
            u"\n Передача в устройство файла стартовой прошивки для CM7: {}".format(
                re.split(r"/|\\\\", cm7_fw_img_filename)[-1]
            )
        )
        if not kick_connection(com_port, 3):
            return False
        if not bootloader_cli.ymodem_send(com_port, cm7_fw_img_filename, "ymodem_cm7"):
            return False
        com_port.timeout = 3
        if not bootloader_svc.read_from_serial_until_pattern(
            com_port, r".*Flash updating finished successfully.*"
        ):
            return False
    else:
        fw_img_filename = get_fw_image_file(device)
        if not fw_img_filename:
            return False
        print(
            u"\n Передача в устройство файла стартовой прошивки: {}".format(
                re.split(r"/|\\\\", fw_img_filename)[-1]
            )
        )
        time.sleep(1)
        if not kick_connection(com_port, 3):
            return False
        com_port.timeout = 0.5
        time.sleep(2)
        if not bootloader_cli.ymodem_send(com_port, fw_img_filename, "ymodem"):
            return False
        com_port.timeout = 3
        if not bootloader_svc.read_from_serial_until_pattern(
            com_port, r".*Flash updating finished successfully.*"
        ):
            return False

    return True


def main() -> None:
    opts = parse_command_line_arguments()

    clear_work_directory()

    device = opts.dev_type

    print(u"\n\t***** Настройка устройств ООО НПП Микропроцессорные технологии *****")

    # 1. Подтверждение старта (Y) — чтение строки вместо readchar.readkey()
    print(
        u"\nНачинаем прошивку устройства \"{}\" ?\n(для подтверждения нажмите 'Y')".format(
            config.g_devices[device]["name"]
        )
    )
    try:
        key_pressed = input()
    except EOFError:
        return
    if key_pressed.strip().lower() != "y":
        return

    # 2. Проверка ST-Link
    stlink_cli_path = getattr(opts, "stm32cli", "") or ""
    stlink_dev = stlink.Stlink(device, stlink_cli_path)
    if not stlink_dev.check():
        print(
            u"\nНе удалось подключиться к устройству через St-Link. Проверьте подключение адаптера ST-Link."
        )
        return
    print(u"\nПроверка ST-Link: ОК")

    # 3. Проверка COM-порта
    try:
        com_port = serial.Serial(port=opts.port, baudrate=115200)
    except serial.SerialException as ex:
        print(u"\nНе удалось открыть COM-port %s," % opts.port)
        print(u"возникло исключение: %s" % ex)
        return

    com_port.close()
    print(u"\nПроверка {}: ОК".format(com_port.port))

    # 4. Проверка Google Диска
    global fw_files_source, gdrv
    if opts.fs:
        fw_files_source = opts.fs

    if fw_files_source == "gdrive":
        print(u"\nПроверка соединения c google диск")
        global gdrv
        try:
            gdrv = gdrive.GDrive()
            gdrv.authenticate(config.JSON_FILE)
        except Exception as e:
            print(u"\nНе удалось установить соединение c google диск по причине: {}".format(e))
            gdrv = None

        if gdrv:
            try:
                if gdrv.get_dir_files("sharedRoot", "") is None:
                    gdrv = None
            except Exception as e:
                print(u"\nОшибка доступа к google диск: {}".format(e))
                gdrv = None

        if not gdrv:
            print(u"\nGoogle диск не доступен.")
            return

    # 5. Авторизация на cheblab
    if opts.user:
        username = opts.user
    else:
        username = input("\nusername: ")
    if opts.pwd:
        password = opts.pwd
    else:
        password = getpass.getpass(prompt="password:")
    password = password.rstrip("\r")

    com_port.timeout = 1
    com_port.baudrate = 115200

    com_port.open()

    print(u"\nУстановка соединения с устройством.")
    res = stlink_dev.clear_chip()
    print(u"\nОчистка памяти чипа: {}".format(u"ОК" if res else u"FAIL"))
    if not res:
        return

    btldr_file_name = get_bootloader_file(device)
    if btldr_file_name is None:
        return
    res = stlink_dev.programm_verify(btldr_file_name)
    print(u"\nПрошивка загрузчика: {}".format(u"ОК" if res else u"FAIL"))
    if not res:
        return

    if "cm7_boot_addr" in config.g_devices[device]:
        res = stlink_dev.set_boot_address()
        print(u"\nУстановка стартового адреса: {}".format(u"ОК" if res else u"FAIL"))
        if not res:
            return

    if device != "bzp_m7_pult":
        res = stlink_dev.reset_and_run()
    else:
        res = True
    res = res and bootloader_svc.read_from_serial_until_pattern(
        com_port, r".*Now disconnect debugger and power off.*"
    )
    print(u"\nЗапуск загрузчика: {}".format(u"ОК" if res else u"FAIL"))
    if not res:
        return

    # 8. Ожидание перезапуска по питанию (до 20 попыток)
    com_port.timeout = 5
    res = False
    for i in range(20):
        deadline = time.time() + (com_port.timeout - 1)
        try:
            res = bootloader_svc.read_from_serial_until_pattern(
                com_port, r".*Activating Bootloader interactive mode.*"
            )
        except Exception:
            res = False
        if res:
            break
        if time.time() > deadline:
            com_port.timeout = 15
            print(u"\nВыключите и включите устройство.")

    if not res:
        print(u"\nИстек таймаут ручного рестарта устройства.")
        return

    # 9. Ожидание генерации ключей RSA (до 8 минут)
    print(u"\n\nОжидание генерации ключей RSA загрузчиком (может занять до 8 минут).")
    try:
        deadline = time.time() + 8 * 60
        res = bootloader_svc.read_from_serial_until_prompt(com_port)
        while not res and time.time() < deadline:
            res = bootloader_svc.read_from_serial_until_prompt(com_port)
    except Exception:
        print(u"Истек таймаут генерации ключей.")
        res = False
        return

    if not res:
        print(u"Истек таймаут генерации ключей.")
        return

    com_port.timeout = 1

    if not kick_connection(com_port, 3):
        return

    # 10. Идентификация загрузчика
    bootloader_svc.send_cmd(com_port, "info")
    lines_buf: list[str] = []
    res = bootloader_svc.read_from_serial_until_prompt(com_port, lines_buf)
    print(u"\nПроверка отклика загрузчика: {}".format(u"ОК" if res else u"FAIL"))
    if not res:
        return

    uid_str = read_dev_uid(lines_buf)
    if uid_str is None:
        print(u"Ошибка: не удаось получить UID устройства")
        return
    uid_str = uid_str[0:8] + "_" + uid_str[8:16] + "_" + uid_str[16:24]

    is_new_device = True

    if bootloader_svc.check_lines(r"^.*WARNING: Device production info is empty", lines_buf) is not None:
        print(u"\nЭто новое устройство (или информация о производстве была удалена)")
    elif bootloader_svc.check_lines(r"^.*WARNING: Device production info is not valid", lines_buf) is not None:
        print(
            u"\nУ этого устройства разрушена информация о производстве, будет произведена попытка прошить его как новое"
        )
    elif bootloader_svc.check_lines(
        r"^.*WARNING: Device production info is valid but not signed", lines_buf
    ) is not None:
        is_new_device = False
    else:
        is_new_device = False

    serialnum: Optional[int] = None
    if not is_new_device:
        prod_info = read_production_info(lines_buf)
        if prod_info:
            print(
                u"\nЭто устройство (код: {0}) было впервые прошито {1}".format(
                    prod_info["dev_type_code"], prod_info["production_date"]
                )
            )
            print(u"Устройству уже присвоен серийный номер {}".format(prod_info["serial_number"]))
            serialnum = prod_info["serial_number"]
        else:
            print(u"\nНе удалось определить серийный номер ранее у выпущенного устройтсва")
            return

    print("")

    # 11. dev_uid и вход на cheblab (только для новых устройств)
    for i in range(3):
        if not kick_connection(com_port, 3):
            res = False
            break
        res = bootloader_svc.cmd_get_info(com_port, False, uid_str)
        if res:
            break
    print(
        u"\nПолучение файла dev_uid от устройства: {}".format(u"ОК" if res else u"FAIL")
    )
    if not res:
        return

    s = prodServer.authorize(username, password)
    print(u"\nВход на сервер: {}".format(u"ОК" if s is not None else u"FAIL"))
    if s is None:
        return

    dev_type = config.g_devices[device]["code"]
    if dev_type is None:
        print("Invalid device type")
        return

    if serialnum is None:
        ser_stat = prodServer.get_sn_stat(s, device)
        if ser_stat is not None:
            print(u"Статистика серийных номеров для устройств %s" % config.g_devices[device]["name"])
            print(u"\tНаибольший: %d" % ser_stat["max"])
            print(u"\tПоследний использованный: %d" % ser_stat["last"])
        sys.stdout.write(u"Введите серийный номер: ")
        serialnum_input = input()
        try:
            serialnum = int(serialnum_input.strip())
        except ValueError:
            print(u"Ошибка: серийный номер должен быть числом")
            return

    res = prodServer.generate_prod_info(s, device, serialnum, uid_str)
    print(u"\n Получениe файла prod_info от сервера: {}".format(u"ОК" if res else u"FAIL"))
    if not res:
        return

    time.sleep(10)

    for i in range(3):
        if not kick_connection(com_port, 3):
            res = False
            break
        res = bootloader_svc.cmd_set_prod_info(com_port, False, uid_str)
        if res:
            break

    print(
        u"\n Передача файла prod_info устройству: {}".format(u"ОК" if res else u"FAIL")
    )
    if not res:
        return

    time.sleep(10)

    for i in range(3):
        if not kick_connection(com_port, 3):
            res = False
            break
        res = bootloader_svc.cmd_get_info(com_port, True, uid_str)
        if res:
            break
    print(
        u"\n Получение файла dev_info от устройства: {}".format(u"ОК" if res else u"FAIL")
    )
    if not res:
        return

    res = prodServer.generate_key_grpx(s, device, serialnum, uid_str)
    print(u"\n Получениe файла key_grpx от сервера: {}".format(u"ОК" if res else u"FAIL"))
    if not res:
        return

    time.sleep(10)

    for i in range(3):
        if not kick_connection(com_port, 3):
            res = False
            break
        res = bootloader_svc.cmd_set_key(com_port, True, uid_str)
        if res:
            break
    print(
        u"\n Передача файла key_grpx устройству: {}".format(u"ОК" if res else u"FAIL")
    )
    if not res:
        return

    time.sleep(5)

    # 15. Передача образа прошивки (или восстановление из бэкапа)
    com_port.timeout = 30
    restored_from_backup = False
    if bootloader_svc.read_from_serial_until_pattern(com_port, r".*Image is valid. Programming.*"):
        restored_from_backup = bootloader_svc.read_from_serial_until_pattern(
            com_port, r".*Flash updating finished successfully.*"
        )

    if restored_from_backup:
        print(u"\n\n\nУстройство восстановило прошивку из резервной копии")
    else:
        if opts.progport:
            try:
                progcom_port = serial.Serial(port=opts.progport, baudrate=115200)
            except serial.SerialException as ex:
                print(u"\nНе удалось открыть COM-port %s," % opts.progport)
                print(u"возникло исключение: %s" % ex)
                return

            print(u"\nПроверка {}: ОК".format(com_port.port))
            if not download_firmware(device, progcom_port, opts.baud):
                return
        else:
            if not download_firmware(device, com_port, opts.baud):
                return

        print(u"\n\n\nУстройство готово.")


if __name__ == "__main__":
    main()
    print(u"\n\n\t***** Работа скрипта завершена *****")
