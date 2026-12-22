# Сборка полного бандла для рабочего ПК:
#   1) exe через build_exe.ps1 (PyInstaller onedir -> ..\..\Firmware_RZA_XV_TEST_BUNDLE)
#   2) extras рядом с exe: bootloader/ (с патчем readchar), esp32_fw/, esptool/, README.txt
#   3) проверка состава; СЕКРЕТЫ в бандл НЕ кладутся (service_account.json,
#      client_secrets1.json, settings.json) — они provision'ятся на месте
#      и обновлением через Диск не затираются.
$ErrorActionPreference = "Stop"
$guiDir = $PSScriptRoot
$repoRoot = Split-Path $guiDir -Parent
$poxv = Split-Path $repoRoot -Parent
$bundleExe = Join-Path $poxv "Firmware_RZA_XV_TEST_BUNDLE\Firmware_RZA_XV"

Write-Host "== build exe =="
$buildScript = Join-Path $guiDir "build_exe.ps1"
& powershell.exe -ExecutionPolicy Bypass -File $buildScript
if ($LASTEXITCODE -ne 0) { throw "build_exe.ps1 failed with code $LASTEXITCODE" }
$spec = Join-Path $guiDir "Firmware_RZA_XV.spec"
if (Test-Path -LiteralPath $spec) { Remove-Item -LiteralPath $spec -Force }

# --- flasher_backend (Python 3 port of bootloader) ---
$flasherSrc = Join-Path $guiDir "app\flasher_backend"
$flasherDst = Join-Path $bundleExe "flasher_backend"
if (Test-Path -LiteralPath $flasherDst) { Remove-Item -LiteralPath $flasherDst -Recurse -Force }
New-Item -ItemType Directory -Path "$flasherDst\bin" -Force | Out-Null
$flasherFiles = @("main.py", "config.py", "gdrive.py", "prodServer.py", "stlink.py",
                 "bootloader_svc.py", "bootloader_cli.py", "xmodem.py", "__init__.py")
foreach ($f in $flasherFiles) { Copy-Item -LiteralPath (Join-Path $flasherSrc $f) -Destination $flasherDst -Force }

# --- esp32_fw (только .bin) ---
$fwDst = Join-Path $bundleExe "esp32_fw"
if (Test-Path -LiteralPath $fwDst) { Remove-Item -LiteralPath $fwDst -Recurse -Force }
New-Item -ItemType Directory -Path $fwDst -Force | Out-Null
Copy-Item -Path (Join-Path $guiDir "esp32_fw\*.bin") -Destination $fwDst -Force

# --- esptool runtime ---
$espDst = Join-Path $bundleExe "esptool"
if (Test-Path -LiteralPath $espDst) { Remove-Item -LiteralPath $espDst -Recurse -Force }
Copy-Item -LiteralPath (Join-Path $guiDir "esptool") -Destination $espDst -Recurse -Force

# --- README ---
Copy-Item -LiteralPath (Join-Path $guiDir "BUNDLE_README.txt") -Destination (Join-Path $bundleExe "README.txt") -Force

# --- secrets must NOT be in bundle ---
foreach ($secret in @("service_account.json", "settings.json", "bootloader\client_secrets1.json")) {
    $p = Join-Path $bundleExe $secret
    if (Test-Path -LiteralPath $p) { Remove-Item -LiteralPath $p -Force }
}

# --- verify ---
$checks = @(
    (Join-Path $bundleExe "Firmware_RZA_XV.exe"),
    (Join-Path $bundleExe "_internal\python3t.dll"),
    (Join-Path $bundleExe "_internal\MSVCP140.dll"),
    (Join-Path $flasherDst "main.py"),
    (Join-Path $flasherDst "bin"),
    (Join-Path $espDst "esptool.py"),
    (Join-Path $bundleExe "README.txt")
)
foreach ($c in $checks) {
    if (-not (Test-Path -LiteralPath $c)) { throw "bundle check FAILED, missing: $c" }
}
$secretsFound = Get-ChildItem -LiteralPath $bundleExe -Recurse -File | Where-Object { $_.Name -in @("service_account.json", "client_secrets1.json", "settings.json") }
if ($secretsFound) { throw "bundle check FAILED, secrets present: $($secretsFound.FullName -join ', ')" }
$sizeMb = [math]::Round(((Get-ChildItem -LiteralPath $bundleExe -Recurse -File | Measure-Object Length -Sum).Sum) / 1MB, 1)
Write-Host "BUNDLE_OK $bundleExe ($sizeMb MB)"
Get-ChildItem -LiteralPath $bundleExe | Select-Object Name
