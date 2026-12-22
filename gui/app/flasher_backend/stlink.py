# -*- coding: utf-8 -*-
"""Обёртка над STM32_Programmer_CLI.exe для работы с чипом через ST-Link.

Перенесено из Firmware_OLD/imt_dev_init/bootloader/stlink.py и адаптировано
для Python 3. Добавлены ретраи при сбоях подключения и стирания (Plan §8.1),
принудительный сброс RDP=0xAA и снятие nWRP перед mass erase.
"""

from __future__ import annotations

import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

try:
    from . import config
except ImportError:
    import config

log = None  # будет установлено из main через logging.getLogger(__name__)


class Stlink:
    APP_PATH = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "bootloader"
    )

    def __init__(self, device_type: str, cli_path: str = ""):
        self.output_str = ""
        self.err_str = ""
        self.device_type = device_type
        self.conargs = (
            " -c port=SWD mode=UR freq=4000 reset=Hwrst "
        )
        # Путь к STM32_Programmer_CLI.exe: из настроек или автоопределение
        if cli_path:
            self._cli_path = cli_path
        else:
            self._cli_path = os.path.join(config.STLINK_DIRNAME, "STM32_Programmer_CLI.exe")

    def __call_stlink_utility(
        self, argstr: str, success_string: str, timeout: int = 60
    ) -> bool:
        """Выполнить команду STM32_Programmer_CLI и проверить маркер успеха.

        Возврат: True при успехе, False при ошибке.
        """
        rc = True
        self.output_str = ""
        self.err_str = ""

        cmdstr = self._cli_path + argstr

        args = shlex.split(
            cmdstr, posix=(False if sys.platform == "win32" else True)
        )
        try:
            completed = subprocess.run(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                timeout=timeout,
            )
            self.output_str = completed.stdout
            self.err_str = completed.stderr
            rc = completed.returncode == 0
        except subprocess.TimeoutExpired:
            self.output_str += b" timeout! "
            rc = False
        except Exception:
            rc = False

        if rc and completed.returncode != 0:
            self.output_str += b" exit code: " + str(completed.returncode).encode()
            rc = False

        if rc:
            text = self.output_str.decode("utf-8", "replace")
            if len(re.findall(success_string, text)) == 0:
                rc = False

        if not rc:
            text = self.output_str.decode("utf-8", "replace")
            print(u"Ошибка исполнения команды \"%s\"" % cmdstr)
            print(u"Результат: \n%s" % text)

        return rc

    def check(self) -> bool:
        """Проверить связь с целевым устройством (ST-Link + имя чипа)."""
        expected = "Device name : " + config.g_devices[self.device_type]["mcu"]
        return self.__call_stlink_utility(self.conargs, expected)

    def clear_chip(self) -> bool:
        """Снять защиту (RDP=0xAA, nWRP) и выполнить mass erase.

        С ретраями (до config.STLINK_MAX_RETRIES Attempts с паузой
        config.STLINK_RETRY_DELAY сек) при сбоях стирания.
        """
        wrp_bits = 16
        if config.g_devices[self.device_type]["mcu"] == "STM32F42xxx/F43xxx":
            wrp_bits = 24

        # Сначала сбрасываем защиту (RDP + все nWRP биты)
        cmdarg_clear_wrp = " -ob"
        for i in range(wrp_bits):
            cmdarg_clear_wrp += " nWrp%d=1" % i

        cmdargs_rdp = " -ob RDP=0xaa"
        cmdargs_erase = " --erase all"

        full_args = self.conargs + cmdargs_rdp + cmdarg_clear_wrp + cmdargs_erase

        for attempt in range(config.STLINK_MAX_RETRIES):
            if self.__call_stlink_utility(full_args, "Mass erase successfully achieved"):
                return True
            if attempt < config.STLINK_MAX_RETRIES - 1:
                print(
                    u"\nПовтор стирания чипа (%d/%d) через %d сек..."
                    % (attempt + 2, config.STLINK_MAX_RETRIES, config.STLINK_RETRY_DELAY)
                )
                time.sleep(config.STLINK_RETRY_DELAY)

        return False

    def programm_verify(self, img_file_name: str) -> bool:
        """Прошить файл и проверить (--write --verify).

        При "Data mismatch" / "Download verified successfully" не найден —
        ретрай сектора до config.SECTOR_WRITE_MAX_RETRIES раз.
        """
        cmdargs = " --write " + img_file_name
        if img_file_name.endswith(".bin"):
            cmdargs += " 0x08000000"
        cmdargs += " --verify"

        for attempt in range(config.SECTOR_WRITE_MAX_RETRIES + 1):
            if self.__call_stlink_utility(self.conargs + cmdargs, "Download verified successfully"):
                return True
            if attempt < config.SECTOR_WRITE_MAX_RETRIES:
                text = self.output_str.decode("utf-8", "replace")
                if "data mismatch" in text.lower() or "verify failed" in text.lower():
                    print(
                        u"\nData mismatch при верификации, повтор сектора (%d/%d)..."
                        % (attempt + 1, config.SECTOR_WRITE_MAX_RETRIES)
                    )
                    time.sleep(1)
                    continue
            break
        return False

    def reset_and_run(self) -> bool:
        """Аппаратный сброс и запуск целевого устройства."""
        cmdargs = " -hardRst "
        return self.__call_stlink_utility(
            self.conargs + cmdargs, "Hard reset is performed."
        )

    def set_boot_address(self) -> bool:
        """Установить стартовый адрес CM7 (для двухъядерных H7)."""
        cm7_boot_addr = config.g_devices[self.device_type].get("cm7_boot_addr", None)
        if not cm7_boot_addr:
            return True
        cmdargs = " -OB BOOT_CM7_ADD0=" + hex(cm7_boot_addr)
        return self.__call_stlink_utility(
            self.conargs + cmdargs, "PROGRAMMING OPTION BYTES AREA"
        )

    def set_bor_level(self, bor_level: int) -> bool:
        cmdargs = " -OB BOR_LEV=" + str(bor_level)
        return self.__call_stlink_utility(
            self.conargs + cmdargs, "to be specyified"
        )


__all__ = ["Stlink"]
