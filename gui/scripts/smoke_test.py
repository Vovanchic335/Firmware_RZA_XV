from __future__ import annotations

"""Постоян smoke-тесты GUI (офлайн, без сети и без железа).

Запуск из папки gui:  python scripts/smoke_test.py [--live]
--live дополнительно проверяет живую лицензию по таблице (нужен ключ и сеть).

Покрывает: лицензию (evaluate/парсинг/кэш на моках), апдейтер (ZIP-кейсы),
настройки (round-trip с bytes-геометрией), устройства, парсеры службы
прошивки (частичное приглашение серийника, двухядерные маркеры),
Laurel-парсер, smoke главного окна и диалогов на обеих темах.
"""

import datetime as dt
import json
import os
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Изолированный профиль данных: smoke не трогает настоящие настройки пользователя
_TMP_PROFILE = tempfile.mkdtemp(prefix="fwrzaxv_smoke_")
os.environ["LOCALAPPDATA"] = _TMP_PROFILE

PASS = 0


def ok(name: str) -> None:
    global PASS
    PASS += 1
    print(f"PASS {PASS:02d} {name}")


def main() -> int:
    live = "--live" in sys.argv
    from PySide6.QtWidgets import QApplication

    app = QApplication(sys.argv)

    # --- Лицензия: _evaluate / парсинг ---
    from app.license import (
        LicenseStatus, _evaluate, _find_row, check_license,
        parse_date, parse_version, version_is_newer,
    )

    cases = [
        (["Вкл", "2099-01-01", "Firmware_RZA_XV", "0.2"], LicenseStatus.OK),
        (["Выкл", "2099-01-01", "Firmware_RZA_XV", "0.2"], LicenseStatus.REVOKED),
        (["Вкл", "2000-01-01", "Firmware_RZA_XV", "0.2"], LicenseStatus.EXPIRED),
        (["Вкл", "2099-01-01", "Firmware_RZA_XV", "9.9"], LicenseStatus.UPDATE_REQUIRED),
        (["Вкл", "", "Firmware_RZA_XV", "0.2"], LicenseStatus.EXPIRED),
        (["Вкл", "2099-01-01", "Firmware_RZA_XV", ""], LicenseStatus.OK),
        (["Вкл", "2099-01-01", "Firmware_RZA_XV", "0.2", "колонка-E-секрет"], LicenseStatus.OK),
    ]
    for row, expected in cases:
        assert _evaluate(row).status is expected, (row, expected)
    ok("license _evaluate table + column E ignored")
    assert _find_row([["Вкл", "2099-01-01", "other-app", "0.2"]], "Firmware_RZA_XV") is None
    assert parse_version("0.02") == (0, 2) and parse_version("0.01") == parse_version("0.1")
    assert version_is_newer("0.10", "0.9") is True
    assert parse_date("31.12.2026") == parse_date("2026-12-31")
    ok("license parse_version/version_is_newer/parse_date")

    # --- Лицензия: кэш офлайн на моках ---
    from app import license as lic
    from app import paths

    cache_path = paths.license_cache_path()
    orig_read = lic._read_rows
    try:
        lic._read_rows = lambda: (_ for _ in ()).throw(RuntimeError("net down (mock)"))
        payload = {
            "status": "ok", "message": "Лицензия активна",
            "local_version": "0.2", "remote_version": "0.2",
            "expires_at": "2099-01-01",
            "checked_at": dt.datetime.now().isoformat(),
            "details": {},
        }
        cache_path.write_text(json.dumps(payload), encoding="utf-8")
        info = check_license()
        assert info.status is LicenseStatus.OK and info.from_cache
        payload["expires_at"] = "2000-01-01"
        cache_path.write_text(json.dumps(payload), encoding="utf-8")
        assert check_license().status is LicenseStatus.EXPIRED
        cache_path.unlink(missing_ok=True)
        assert check_license().status is LicenseStatus.NO_NETWORK
        ok("license cache ok/expired/no_network")
    finally:
        lic._read_rows = orig_read

    # --- Лицензия: без ключа -> CONFIG_ERROR (если ключа рядом нет) ---
    if not paths.credentials_path().is_file():
        info = check_license()
        assert info.status is LicenseStatus.CONFIG_ERROR
        assert "критически важный файл" in info.message
        ok("license CONFIG_ERROR without key file")
    else:
        print("SKIP license CONFIG_ERROR (ключ найден в окружении)")

    if live:
        info = check_license()
        assert info.status in (LicenseStatus.OK, LicenseStatus.UPDATE_REQUIRED), info.status
        ok(f"license LIVE status={info.status.value} remote={info.remote_version}")

    # --- Апдейтер офлайн ---
    from app import updater
    from app.updater import UpdateError

    tmp = Path(tempfile.mkdtemp(prefix="fwrzaxv_smoke_upd_"))

    def make_zip(name, entries):
        p = tmp / name
        with zipfile.ZipFile(p, "w") as zf:
            for arc, data in entries.items():
                zf.writestr(arc, data)
        return p

    staging = updater.extract_update(make_zip("n.zip", {"main.py": "x=1", "app/x.py": "y=2"}))
    assert (staging / "main.py").is_file()
    ok("updater extract normal zip")
    staging = updater.extract_update(make_zip("nested.zip", {"gui/main.py": "x=1", "gui/app/y.py": "y=2"}))
    assert (staging / "main.py").is_file()
    ok("updater nested folder lift")
    try:
        updater.extract_update(make_zip("evil.zip", {"../evil.txt": "boom"}))
        raise AssertionError("traversal must raise")
    except UpdateError:
        ok("updater traversal blocked")
    orig_download = updater.download_update
    try:
        updater.download_update = lambda progress=None: make_zip("empty.zip", {})
        try:
            updater.run_update(apply=False)
            raise AssertionError("empty zip must raise")
        except UpdateError:
            ok("updater empty archive rejected")
        updater.download_update = lambda progress=None: make_zip("n2.zip", {"main.py": "x=1"})
        result = updater.run_update(apply=False)
        assert result.files and not result.applied
        result2 = updater.install(result)
        assert result2.applied is False and "исходников" in result2.message
        ok("updater run_update + install-from-sources")
    finally:
        updater.download_update = orig_download

    # --- Настройки round-trip (bytes-геометрия, новый профиль) ---
    from app.settings import Settings, load, save

    s = Settings(theme="light", window_geometry=b"\x01\x02\x03", device_id="altea-01",
                 programmer_port="COM7", programmer2_port="COM8", manual_serial=True,
                 cheblab_user="u", cheblab_password="p", log_size="large")
    save(s)
    loaded = load()
    assert loaded.window_geometry == b"\x01\x02\x03"
    assert loaded.device_id == "altea-01" and loaded.programmer2_port == "COM8"
    assert loaded.manual_serial is True and loaded.log_size == "large"
    ok("settings round-trip incl bytes geometry")

    # --- Устройства ---
    from app.devices import DEVICES, device_by_id, device_has_serial, list_serial_ports

    assert len(DEVICES) == 8
    assert device_by_id("altei-pu").needs_progport is True
    assert device_has_serial("repey") and not device_has_serial("laurel-bw")
    assert isinstance(list_serial_ports(), list)
    ok("devices data + port listing")

    # --- Служба прошивки: парсеры ---
    from app.flasher import FlasherService

    svc = FlasherService()
    reqs, ops, progs = [], [], []
    svc.serial_requested.connect(lambda a, b: reqs.append((a, b)))
    svc.operator_action.connect(lambda k: ops.append(k))
    svc.progress_changed.connect(lambda v: progs.append(round(v, 3)))
    svc._feed_bytes("    Наибольший: 232690\n    Последний использованный: 24405\n".encode("utf-8"))
    svc._feed_bytes("Введите серийный номер: ".encode("utf-8"))  # без \n, как в скрипте
    assert reqs == [(24405, 232690)], reqs
    svc._feed_bytes(b"\n")
    assert len(reqs) == 1
    ok("flasher serial prompt from partial buffer")
    svc._feed_bytes("Передача в устройство файла стартовой прошивки для CM4: cm4.bin\n".encode("utf-8"))
    svc._feed_bytes(b"\r 50.00%   300 KiB   10.00 KiB/sec\r")
    assert 0.88 < progs[-1] < 0.93, progs
    svc._feed_bytes("Передача в устройство файла стартовой прошивки для CM7: cm7.bin\n".encode("utf-8"))
    svc._feed_bytes(b"\r 50.00%   500 KiB   10.00 KiB/sec\r")
    assert 0.93 < progs[-1] < 0.99, progs
    ok("flasher dual-core CM4/CM7 progress spans")

    # --- Laurel-парсер ---
    from app.laurel import LaurelService

    ls = LaurelService()
    from app.laurel import resolve_files

    files = resolve_files()
    assert len(files) == 3 and all(p.is_file() for _o, p in files)
    ls._files = files
    ls._file_sizes = [p.stat().st_size for _o, p in files]
    ls._total_size = sum(ls._file_sizes)
    fin = []
    ls.finished.connect(lambda ok_, msg: fin.append((ok_, msg)))
    ls._feed_bytes(b"\rWriting at 0x00001000... (100 %)\rWrote 25680 bytes at 0x00001000 in 2.0 seconds...\nHash of data verified.\n")
    ls._feed_bytes(b"\rWrote 598704 bytes at 0x00010000 in 55.0 seconds...\nHash of data verified.\n")
    ls._feed_bytes(b"\rWrote 3072 bytes at 0x00008000 in 0.3 seconds...\nHash of data verified.\nLeaving...\n")
    ls._on_process_finished(0, None)
    assert fin and fin[0][0] is True, fin
    ok("laurel parser full run -> success by exit+wrote count")

    # --- GUI smoke ---
    from app.ui.main_window import MainWindow
    from app.ui.dialogs import GateDialog, SettingsDialog, UpdateDialog
    from app.ui.theme import DARK, LIGHT
    from app.license import LicenseInfo

    w = MainWindow()
    w.show()
    app.processEvents()
    assert not w.center.start_btn.isEnabled(), "START must be disabled without selections (fresh profile)"
    w._on_theme_changed("light")
    app.processEvents()
    w._on_theme_changed("dark")
    app.processEvents()
    ok("GUI main window + theme switch")

    gate = GateDialog(LicenseInfo(LicenseStatus.EXPIRED, "Вышел срок действия ПО"), DARK)
    gate.show(); app.processEvents()
    assert gate.grab().width() > 0
    gate.reject()
    upd = UpdateDialog(
        LicenseInfo(LicenseStatus.UPDATE_REQUIRED, "Доступна новая версия: 9.9", remote_version="9.9"),
        LIGHT,
    )
    upd.show(); app.processEvents()
    upd._on_failed("тест")
    assert upd.update_button.text() == "Повторить"
    upd.reject()
    ok("GUI GateDialog + UpdateDialog states")

    dlg = SettingsDialog(load(), "COM1", w)
    dlg.show(); app.processEvents()
    assert dlg._logsize_combo.currentData() in ("none", "small", "standard", "large")
    dlg.reject()
    ok("GUI SettingsDialog smoke")

    print(f"\nSMOKE_OK {PASS} checks passed (profile: {_TMP_PROFILE})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
