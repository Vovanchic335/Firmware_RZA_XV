# -*- coding: utf-8 -*-
"""Конфигурация прошивки: устройства, пути, URLs, константы.

Перенесено из Firmware_OLD/imt_dev_init/bootloader/config.py и адаптировано
для Python 3. Логика и имена профилей оставлены без изменений, чтобы
marкеры вывода и протокол прошивки остались совместимыми со старым загрузчиком.
"""

from __future__ import annotations

import os
from pathlib import Path

# Папка STM32CubeProgrammer CLI (перезаписывается из настроек, если задано)
STLINK_DIRNAME = r"C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin"

# Источник файлов прошивок по умолчанию: 'gdrive' или 'local'
DEFAULT_FIRMWARE_FILES_SOURCE = "gdrive"

# Ключ сервисного аккаунта Google (лежит рядом с кодом или в data_dir)
JSON_FILE = "client_secrets1.json"

# Папка для скачанных файлов (относительно cwd загрузчика)
BIN_DIRNAME = "bin"

# Папка с локальными файлами (режим --fs local)
LOCAL_FIRMWARE_FILES_DIRNAME = r"\\Server2008\bzp_db"

# URL сервера cheblab (производство)
URL_SERVER = "http://cheblab.com:88/"
URL_LOGIN = "http://cheblab.com:88/accounts/login/"
URL_DEVUIDGEN = "http://cheblab.com:88/dev_uid_gen/"
URL_GRPXGEN = "http://cheblab.com:88/grpx_gen/"
URL_DEVUIDGEN_RESULT = "http://cheblab.com:88/result"
URL_GRPXGEN_RESULT = "http://cheblab.com:88/result_grpx"

# Строки, искомые в ответах сервера
RE_LOGIN_SUCCESS_TITLE = " *Настройка загрузчиков Алтей и Алтей ПУ"
RE_PRODINFO_GENERATION_SUCCESS_MSG = "^.*Файл с информацией о производстве успешно создан"
RE_GRPXGEN_GENERATION_SUCCESS_MSG = "^.*Файл ключей успешно создан"
RE_DEVICE_ALREADY_CONFIGURED_MSG = "^.*Error: OTP-memory already configured, use 'restore' cmd to generate new signature"

# Режимы повтора (из Plan.md §8.1)
GDRIVE_MAX_RETRIES = 5
GDRIVE_RETRY_BASE_DELAY = 2.0  # сек, экспоненциальный бэкофф 2^N

STLINK_MAX_RETRIES = 5
STLINK_RETRY_DELAY = 3.0  # сек

SECTOR_WRITE_MAX_RETRIES = 2

""" name - строковое имя устройства, должно соответствовать имени на сервере
srv_device_type - код устройства на сервере (поле device_type в POST)
code - код устройства, записываемый загрузчиком в блок информации о производителе
is_dual_core_h7 - признак двухъядерного H7 (отдельные CM4/CM7 образы)
cm7_boot_addr - стартовый адрес CM7 для двухъядерных устройств
bldr_file_template - шаблон файла загрузчика на Google Диске
fw_image_file_template - шаблон образа стартовой прошивки (для одноядерных)
cm4_fw_image_file_template / cm7_fw_image_file_template - для двухъядерных
"""
g_devices: dict[str, dict] = {
    "bzp_m7_pult": {
        "code": 1,
        "srv_device_type": 1,
        "name": "ПУ",
        "is_dual_core_h7": False,
        "mcu": "STM32F42xxx/F43xxx",
        "bldr_file_template": "firmware/bzp_m7_pult/btldr_altey_panel_*.bin",
        "fw_image_file_template": "firmware/bzp_m7_pult/imt_fw_bzp_m7_panel_*.enc",
    },
    "bzp_m7_pult_gd": {
        "code": 1,
        "srv_device_type": 7,
        "name": "ПУ(GD32)",
        "is_dual_core_h7": False,
        "mcu": "STM32F42xxx/F43xxx",
        "bldr_file_template": "firmware/bzp_m7_pult_gd/btldr_altey_panel_*.hex",
        "fw_image_file_template": "firmware/bzp_m7_pult_gd/imt_fw_bzp_gd32_panel_*.enc",
    },
    "bzp_m7_base": {
        "code": 2,
        "srv_device_type": 2,
        "name": "Алтей",
        "is_dual_core_h7": False,
        "mcu": "STM32F74x/STM32F75x",
        "bldr_file_template": "firmware/bzp_m7_base/btldr_altey_base_*.bin",
        "fw_image_file_template": "firmware/bzp_m7_base/imt_fw_altey_uzt_base_*.enc",
    },
    "limeplus": {
        "code": 3,
        "srv_device_type": 3,
        "name": "Лайм+",
        "is_dual_core_h7": True,
        "mcu": "STM32H7xx",
        "cm7_boot_addr": 0x080A,
        "bldr_file_template": "firmware/limeplus/btldr_lime_base_*.hex",
        "cm4_fw_image_file_template": "firmware/limeplus/imt_fw_limeplus_base-cm4_*.enc",
        "cm7_fw_image_file_template": "firmware/limeplus/imt_fw_limeplus_base-cm7_*.enc",
    },
    "arctium": {
        "code": 4,
        "srv_device_type": 4,
        "name": "Арктиум",
        "is_dual_core_h7": True,
        "mcu": "STM32H7xx",
        "cm7_boot_addr": 0x080A,
        "bldr_file_template": "firmware/arctium/imt_fw_arctium_bootloader_*.hex",
        "cm4_fw_image_file_template": "firmware/arctium/imt_fw_arctium_base-cm4_*.enc",
        "cm7_fw_image_file_template": "firmware/arctium/imt_fw_arctium_base-cm7_*.enc",
    },
    "altey_cm": {
        "code": 5,
        "srv_device_type": 5,
        "name": "Алтей КМ",
        "is_dual_core_h7": True,
        "mcu": "STM32H7xx",
        "cm7_boot_addr": 0x080A,
        "bldr_file_template": "firmware/altey_cm/btldr_altey_cm_*.hex",
        "cm4_fw_image_file_template": "firmware/altey_cm/imt_fw_altey_comm-cm4_*.enc",
        "cm7_fw_image_file_template": "firmware/altey_cm/imt_fw_altey_comm-cm7_*.enc",
    },
    "altey01_base": {
        "code": 6,
        "srv_device_type": 6,
        "name": "Алтей-01",
        "is_dual_core_h7": False,
        "mcu": "STM32F42xxx/F43xxx",
        "bldr_file_template": "firmware/altey01_base/altey_01_bootloader-emmc-fat-Release.hex",
        "fw_image_file_template": "firmware/altey01_base/imt_fw_altey01_master-emmc_*.enc",
    },
}

__all__ = [
    "STLINK_DIRNAME",
    "DEFAULT_FIRMWARE_FILES_SOURCE",
    "JSON_FILE",
    "BIN_DIRNAME",
    "LOCAL_FIRMWARE_FILES_DIRNAME",
    "URL_SERVER",
    "URL_LOGIN",
    "URL_DEVUIDGEN",
    "URL_GRPXGEN",
    "URL_DEVUIDGEN_RESULT",
    "URL_GRPXGEN_RESULT",
    "RE_LOGIN_SUCCESS_TITLE",
    "RE_PRODINFO_GENERATION_SUCCESS_MSG",
    "RE_GRPXGEN_GENERATION_SUCCESS_MSG",
    "RE_DEVICE_ALREADY_CONFIGURED_MSG",
    "GDRIVE_MAX_RETRIES",
    "GDRIVE_RETRY_BASE_DELAY",
    "STLINK_MAX_RETRIES",
    "STLINK_RETRY_DELAY",
    "SECTOR_WRITE_MAX_RETRIES",
    "g_devices",
]
