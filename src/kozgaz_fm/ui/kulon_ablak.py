from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import QFrame, QHBoxLayout, QVBoxLayout, QWidget

from kozgaz_fm.ui.elemek import cimke, gomb
from kozgaz_fm.ui.kereses import KeresoMezo
from kozgaz_fm.ui.tema import logo_ikon

NAGY = """
QListWidget, QTableWidget, QTreeWidget { font-size: 15pt; }
QListWidget::item { padding: 6px 4px; }
"""


class KulonAblak(QWidget):
    bezarva = Signal(int)

    def __init__(self, index: int, cim: str, oldal: QWidget) -> None:
        super().__init__(None, Qt.WindowType.Window)
        self.index = index
        self.oldal = oldal
        self.setWindowTitle(f"{cim} – Közgáz FM")
        self.setWindowIcon(logo_ikon())
        e = QVBoxLayout(self)
        e.setContentsMargins(0, 0, 0, 0)
        e.setSpacing(0)
        fej = QFrame()
        fej.setObjectName("fejlec")
        f = QHBoxLayout(fej)
        f.setContentsMargins(28, 10, 28, 10)
        f.setSpacing(14)
        f.addWidget(cimke(cim, "cim"))
        f.addStretch(1)
        self.kereso = KeresoMezo(lambda: self.oldal)
        f.addWidget(self.kereso)
        vissza = gomb("Vissza a főablakba", tipp="Az oldal visszakerül a főablakba")
        vissza.clicked.connect(self.close)
        f.addWidget(vissza)
        e.addWidget(fej)
        e.addWidget(oldal, 1)
        oldal.show()
        self.setStyleSheet(NAGY)
        QShortcut(QKeySequence.StandardKey.Find, self).activated.connect(
            lambda: (self.kereso.setFocus(), self.kereso.selectAll()))
        kepernyo = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(int(kepernyo.width() * 0.85), int(kepernyo.height() * 0.85))
        self.move(kepernyo.center() - self.rect().center())

    def closeEvent(self, esemeny: QCloseEvent) -> None:
        self.kereso.clear()
        self.bezarva.emit(self.index)
        super().closeEvent(esemeny)
