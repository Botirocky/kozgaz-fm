from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import QLineEdit, QListWidget, QTableWidget, QTreeWidget, QTreeWidgetItem, QWidget

from kozgaz_fm.szuro import egyszerusit


def _illik(szavak: list[str], szoveg: str) -> bool:
    egyszeru = egyszerusit(szoveg)
    return all(w in egyszeru for w in szavak)


def _fa_szoveg(elem: QTreeWidgetItem | None) -> str:
    if elem is None:
        return ""
    return " ".join([elem.text(c) for c in range(elem.columnCount())]
                    + [_fa_szoveg(elem.child(i)) for i in range(elem.childCount())])


def szur(gyoker: QWidget | None, szoveg: str) -> int:
    if gyoker is None:
        return 0
    szavak = egyszerusit(szoveg).split()
    lathato = 0
    for lista in gyoker.findChildren(QListWidget):
        for i in range(lista.count()):
            elem = lista.item(i)
            jo = not szavak or _illik(szavak, f"{elem.text()} {elem.toolTip()}")
            if elem.isHidden() == jo:
                elem.setHidden(not jo)
            lathato += jo
    for tabla in gyoker.findChildren(QTableWidget):
        for s in range(tabla.rowCount()):
            cellak = (tabla.item(s, o) for o in range(tabla.columnCount()))
            jo = not szavak or _illik(szavak, " ".join(c.text() for c in cellak if c is not None))
            if tabla.isRowHidden(s) == jo:
                tabla.setRowHidden(s, not jo)
            lathato += jo
    for fa in gyoker.findChildren(QTreeWidget):
        for i in range(fa.topLevelItemCount()):
            elem = fa.topLevelItem(i)
            if elem is None:
                continue
            jo = not szavak or _illik(szavak, _fa_szoveg(elem))
            if elem.isHidden() == jo:
                elem.setHidden(not jo)
            lathato += jo
    return lathato


class KeresoMezo(QLineEdit):
    def __init__(self, gyoker: Callable[[], QWidget | None], szulo: QWidget | None = None) -> None:
        super().__init__(szulo)
        self._gyoker = gyoker
        self.setPlaceholderText("Keresés az oldalon…")
        self.setClearButtonEnabled(True)
        self.setMinimumWidth(220)
        self.setMaximumWidth(320)
        self.setToolTip("Szűri az oldal listáit és táblázatait (Ctrl+F, Esc: törlés)")
        self.textChanged.connect(lambda _s: self.alkalmaz(True))
        self._ora = QTimer(self)
        self._ora.setInterval(700)
        self._ora.timeout.connect(self.alkalmaz)
        self._ora.start()

    def alkalmaz(self, mindig: bool = False) -> None:
        if self.text() or mindig:
            szur(self._gyoker(), self.text())

    def keyPressEvent(self, esemeny: QKeyEvent) -> None:
        if esemeny.key() == Qt.Key.Key_Escape:
            self.clear()
            return
        super().keyPressEvent(esemeny)
