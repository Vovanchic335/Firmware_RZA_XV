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
label.setWordWrap(True)
label.setStyleSheet('color: #00ff88; font-size: 30px; font-weight: 800;')
label.setAlignment(Qt.AlignCenter)
label.adjustSize()

w = QWidget()
layout2 = QVBoxLayout()
layout.addWidget(label)
w.setLayout(layout)
w.setFixedWidth(210)
w.show()

from PySide6.QtTest import QTest
QTest.qWait(100)

from PySide6.QtWidgets import QApplication
child = w.findChild(label.__class__, 'SerialValue')
print('label width:', label.width())
print('label text:', label.text())
print('label rect:', label.rect())
print('label minimumWidth:', label.minimumWidth())
print('label sizePolicy:', label.sizePolicy())
