import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel
from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication

app = QApplication([])

w = QWidget()
layout = QVBoxLayout()
label = QLabel('24449')
label.setObjectName('SerialValue')
label.setFont(QFont('Segoe UI', 30, 800))
label.setWordWrap(False)
label.setAlignment(Qt.AlignCenter)
label.setStyleSheet('color: #00ff88; font-size: 30px; font-weight: 800;')
label.adjustSize()

w = QWidget()
layout = QVBoxLayout()
label2 = QLabel('Номер устройства:')
layout.addWidget(label)
layout.addWidget(label)
w.setLayout(layout)
w.setFixedWidth(240)
w.show()

from PySide6.QtTest import QTest
QTest.qWait(100)

from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import QLabel

child = w.findChild(label.__class__, 'SerialValue')
if child:
    print('label width:', label.width())
    print('label text:', label.text())
    print('label geometry:', label.geometry())
    print('label minimumWidth:', label.minimumWidth())
    print('label sizeHint:', label.sizeHint())
else:
    print('label not found')

print('widget width:', w.width())
print('widget geometry:', w.geometry())
