# Сборка GUI exe (PyInstaller onedir) в ..\..\Firmware_RZA_XV_TEST_BUNDLE рядом с репозиторием
# (gui\ -> корень репозитория -> POXV\: бандл НЕ внутри рабочего дерева git).
# ВАЖНО: python3t.dll (abi3t-compat шим для cryptography 51) и MSVCP140.dll
# PyInstaller сам не подхватывает — без них на чистом ПК импорт cryptography
# падает (DLL load failed _rust) и лицензия уходит в ложный NO_NETWORK.
# Hidden imports для flasher_backend (подпроцесс, не импортируется статически):
#   googleapiclient.*, google.oauth2.*, google.auth.*, bs4, requests, urllib.parse,
#   app.flasher_backend.* модули.
$ErrorActionPreference = "Stop"
Set-Location -LiteralPath $PSScriptRoot
$dist = Join-Path $PSScriptRoot "..\..\Firmware_RZA_XV_TEST_BUNDLE"
$work = Join-Path $env:TEMP "pyinstaller_work\Firmware_RZA_XV"
python -m PyInstaller --noconfirm --windowed --name Firmware_RZA_XV `
    --icon assets\shield.png `
    --add-data "assets;assets" `
    --add-binary "C:\Python315\abi3t-compat\python3t.dll;." `
    --add-binary "C:\Windows\System32\MSVCP140.dll;." `
    --hidden-import "googleapiclient.discovery" `
    --hidden-import "googleapiclient.errors" `
    --hidden-import "googleapiclient.http" `
    --hidden-import "google.oauth2.service_account" `
    --hidden-import "google.auth" `
    --hidden-import "google.auth.transport.requests" `
    --hidden-import "bs4" `
    --hidden-import "bs4.builder" `
    --hidden-import "bs4.dammit" `
    --hidden-import "lxml" `
    --hidden-import "lxml.etree" `
    --hidden-import "requests" `
    --hidden-import "urllib.parse" `
    --hidden-import "app.flasher_backend.config" `
    --hidden-import "app.flasher_backend.gdrive" `
    --hidden-import "app.flasher_backend.prodServer" `
    --hidden-import "app.flasher_backend.stlink" `
    --hidden-import "app.flasher_backend.bootloader_svc" `
    --hidden-import "app.flasher_backend.bootloader_cli" `
    --hidden-import "app.flasher_backend.xmodem" `
    --distpath $dist `
    --workpath $work `
    main.py
