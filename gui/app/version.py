from __future__ import annotations

"""Константы версии и идентификаторы внешних сервисов.

Все значения, которые может менять заказчик, собраны здесь.
ID таблицы лицензий и ID файла обновления — плейсхолдеры,
реальные значения подставляет заказчик.
"""

APP_NAME = "Firmware_RZA_XV"
APP_TITLE = "Firmware RZA XV"
APP_AUTHOR = "Made by XV"

VERSION = "0.6.2"
VERSION_TUPLE = (0, 6, 2)

# ID таблицы лицензий «Доступ к ПО "XB" МТ» (из URL таблицы, внесён заказчиком)
LICENSE_SHEET_ID = "1Ug78JhYpGruH3FqupN-a2g2QP6NhG91tJUifvQnQ2Jo"

# ID файла обновления на Google Drive (прямая ссылка на ZIP)
UPDATE_DRIVE_FILE_ID = "<ID_ФАЙЛА_ОБНОВЛЕНИЯ>"

# Офлайн-грация лицензии в часах (кэш считается валидным это время без сети)
LICENSE_OFFLINE_GRACE_HOURS = 72