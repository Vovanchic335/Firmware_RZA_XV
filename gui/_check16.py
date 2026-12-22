import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication
app = QApplication(sys.argv)
from app.flasher import FlasherService
from app.ui.main_window import MainWindow
from app.settings import load, save

# 1) Service: partial-buffer prompt (no newline) fires immediately, once
svc = FlasherService()
reqs, ops = [], []
svc.serial_requested.connect(lambda last, mx: reqs.append((last, mx)))
svc.operator_action.connect(lambda k: ops.append(k))
svc._feed_bytes("    Наибольший: 232690\n    Последний использованный: 24405\n".encode("utf-8"))
assert reqs == []
svc._feed_bytes("Введите серийный номер: ".encode("utf-8"))  # NO newline, as in real script
assert reqs == [(24405, 232690)], f"prompt must fire from partial buffer, got {reqs}"
svc._feed_bytes(b"\n")  # line completes later -> must not re-emit
assert len(reqs) == 1
svc._feed_bytes(b"* Now disconnect debugger and power off")  # device echo, no newline
assert ops and ops[-1] == "power", ops
print("PARTIAL_PROMPT_OK serial prompt fires without newline, no duplicate, disconnect marker works")

orig = load()
orig_vals = (orig.theme, orig.device_id, orig.programmer_port, orig.manual_serial)
try:
    w = MainWindow(license_info=None)
    w.show(); app.processEvents()

    # 2) Post-mortem guard: not running -> panel stays hidden
    w._flasher.serial_requested.emit(24405, 232690)
    app.processEvents()
    assert not w.center.serial_panel.isVisible()
    print("GUARD_OK no panel after finish")

    # 3) Positive path with fake running process + manual mode -> panel shows
    class FakeProc:
        def __init__(self): self.written = []
        def state(self): return QProcess.ProcessState.Running
        def write(self, data): self.written.append(bytes(data)); return len(data)
    fake = FakeProc()
    w._flasher._proc = fake
    w._settings.manual_serial = True
    w._flasher.serial_requested.emit(24405, 232690)
    app.processEvents()
    assert w.center.serial_panel.isVisible(), "panel must show while flashing (manual mode)"
    w._flasher._proc = None
    print("GUARD_POSITIVE_OK panel shows while running")
    print("CHECK16_OK")
finally:
    s = load()
    s.theme, s.device_id, s.programmer_port, s.manual_serial = orig_vals
    save(s)
    print("settings restored")
