__lazy_modules__ = ["PySide6.QtCore", "PySide6.QtWidgets", "kozgaz_fm.ui.tema"]

from PySide6.QtCore import QEvent, QObject, QSize, Qt, QTime, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QAbstractSpinBox,
    QApplication,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QListView,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSlider,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from kozgaz_fm.ui.tema import GOMB_IKON, GOMB_RES, SZIN, gomb_ikon, ikon


def cimke(szoveg: str = "", szerep: str = "", sortores: bool = False) -> QLabel:
    c = QLabel(szoveg)
    if szerep:
        c.setProperty("szerep", szerep)
    c.setWordWrap(sortores)
    return c


def perc_mp(ms: int) -> str:
    mp = max(0, ms // 1000)
    return f"{mp // 60}:{mp % 60:02d}"


class SzamHaladas(QWidget):
    def __init__(self, zene, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.zene = zene
        self.sav = QProgressBar()
        self.sav.setTextVisible(False)
        self.sav.setRange(0, 1000)
        self.sav.setFixedHeight(4)
        self.eltelt = cimke("", "halvany")
        self.hossz = cimke("", "halvany")
        for c in (self.eltelt, self.hossz):
            c.setMinimumWidth(40)
        self.hossz.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        doboz = QHBoxLayout(self)
        doboz.setContentsMargins(0, 0, 0, 0)
        doboz.setSpacing(10)
        doboz.addWidget(self.eltelt)
        doboz.addWidget(self.sav, 1)
        doboz.addWidget(self.hossz)
        self._ido = QTimer(self)
        self._ido.timeout.connect(self.frissit)
        self._ido.start(500)
        self.frissit()

    def frissit(self) -> None:
        h = self.zene.haladas()
        self.setVisible(h is not None)
        if h is None:
            return
        poz, hossz, _fut = h
        self.sav.setValue(int(poz * 1000 / hossz))
        self.eltelt.setText(perc_mp(poz))
        self.hossz.setText(perc_mp(hossz))
        self.setToolTip(f"Még {perc_mp(hossz - poz)} van hátra a számból")


def gomb(szoveg: str, ikon_nev: str = "", szerep: str = "", tipp: str = "", szin: str | None = None) -> QPushButton:
    g = QPushButton(szoveg)
    if ikon_nev:
        alap = {"fo": "#FFFFFF", "adas": SZIN["kiemelt_szoveg"], "veszely": SZIN["veszely_szoveg"]}.get(szerep,
                                                                                                SZIN["szoveg"])
        if szoveg:
            g.setIcon(gomb_ikon(ikon_nev, szin or alap))
            g.setIconSize(QSize(GOMB_IKON + GOMB_RES, GOMB_IKON))
        else:
            g.setIcon(ikon(ikon_nev, szin or alap))
            g.setIconSize(QSize(GOMB_IKON, GOMB_IKON))
    if szerep:
        g.setProperty("szerep", szerep)
    if tipp:
        g.setToolTip(tipp)
    g.setCursor(Qt.CursorShape.PointingHandCursor)
    return g


def ikon_gomb(ikon_nev: str, tipp: str, szerep: str = "kerek", meret: int = 20, szin: str | None = None
              ) -> QPushButton:
    g = QPushButton()
    g.setIcon(ikon(ikon_nev, szin or SZIN["szoveg"]))
    g.setIconSize(QSize(meret, meret))
    g.setProperty("szerep", szerep)
    g.setToolTip(tipp)
    g.setAccessibleName(tipp)
    g.setCursor(Qt.CursorShape.PointingHandCursor)
    return g


class Kartya(QFrame):
    def __init__(self, cim: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setProperty("szerep", "kartya")
        self.elrendezes = QVBoxLayout(self)
        self.elrendezes.setContentsMargins(20, 16, 20, 18)
        self.elrendezes.setSpacing(12)
        if cim:
            self.cim = cimke(cim, "szekcio")
            self.elrendezes.addWidget(self.cim)
        self.elrendezes.addStretch(1)

    def add(self, elem, nyujt: int = 0) -> None:
        hely = self.elrendezes.count() - 1
        if nyujt:
            self.elrendezes.takeAt(hely)
            self.elrendezes.addWidget(elem, nyujt)
        elif isinstance(elem, QWidget):
            self.elrendezes.insertWidget(hely, elem)
        else:
            self.elrendezes.insertLayout(hely, elem)


def sor(*elemek, terkoz: int = 10, nyujt: bool = False) -> QHBoxLayout:
    s = QHBoxLayout()
    s.setSpacing(terkoz)
    for e in elemek:
        if e is None:
            s.addStretch(1)
        elif isinstance(e, QWidget):
            s.addWidget(e)
        else:
            s.addLayout(e)
    if nyujt:
        s.addStretch(1)
    return s


def kapcsolo(szoveg: str, ertek: bool, tipp: str = "") -> QCheckBox:
    k = QCheckBox(szoveg)
    k.setChecked(ertek)
    k.setCursor(Qt.CursorShape.PointingHandCursor)
    if tipp:
        k.setToolTip(tipp)
    return k


def ido_mezo(szoveg: str) -> QTimeEdit:
    m = QTimeEdit()
    m.setDisplayFormat("HH:mm")
    ora, perc = (int(x) for x in szoveg.split(":")[:2])
    m.setTime(QTime(ora, perc))
    m.setMinimumWidth(92)
    return m


GORGETES_TILTVA = (QAbstractSpinBox, QComboBox, QSlider)


class GorgetesSzuro(QObject):
    def eventFilter(self, obj: QObject, esemeny: QEvent) -> bool:
        if esemeny.type() != QEvent.Type.Wheel or not isinstance(obj, GORGETES_TILTVA):
            return False
        terulet = obj.parent()
        while terulet is not None and not isinstance(terulet, QAbstractScrollArea):
            terulet = terulet.parent()
        if terulet is not None:
            QApplication.sendEvent(terulet.verticalScrollBar(), esemeny)
        return True


def gorgeto(belso: QWidget) -> QScrollArea:
    g = QScrollArea()
    g.setWidgetResizable(True)
    g.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    g.setFrameShape(QFrame.Shape.NoFrame)
    g.setWidget(belso)
    return g


def keskeny(lista: QComboBox, karakter: int = 14) -> QComboBox:
    lista.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    lista.setMinimumContentsLength(karakter)
    return lista


class Oldal(QWidget):
    def __init__(self, cim: str, leiras: str = "") -> None:
        super().__init__()
        kulso = QVBoxLayout(self)
        kulso.setContentsMargins(0, 0, 0, 0)
        belso = QWidget()
        self.elrendezes = QVBoxLayout(belso)
        self.elrendezes.setContentsMargins(28, 22, 28, 28)
        self.elrendezes.setSpacing(14)
        self.cim = cim
        self.cim_cimke = cimke(cim, "cim")
        self.elrendezes.addWidget(self.cim_cimke)
        if leiras:
            self.elrendezes.addWidget(cimke(leiras, "halvany", sortores=True))
        kulso.addWidget(gorgeto(belso))

    def add(self, elem, nyujt: int = 0) -> None:
        if isinstance(elem, QWidget):
            self.elrendezes.addWidget(elem, nyujt)
        else:
            self.elrendezes.addLayout(elem, nyujt)

    def showEvent(self, esemeny) -> None:
        super().showEvent(esemeny)
        for kombo in self.findChildren(QComboBox):
            keskeny(kombo)
        for lista in self.findChildren(QListView):
            lista.doItemsLayout()

    def frissit(self) -> None:
        pass


class Ertesites(QFrame):
    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setObjectName("ertesites")
        e = QHBoxLayout(self)
        e.setContentsMargins(18, 12, 16, 12)
        self.szoveg = cimke(sortores=True)
        self.szoveg.setTextFormat(Qt.TextFormat.PlainText)
        e.addWidget(self.szoveg)
        self._idozito = QTimer(self)
        self._idozito.setSingleShot(True)
        self._idozito.timeout.connect(self.hide)
        self.hide()

    def mutat(self, szoveg: str, szint: str = "info") -> None:
        szin = {"hiba": SZIN["hiba"], "siker": SZIN["szol"]}.get(szint, SZIN["info"])
        self.setStyleSheet(f"QFrame#ertesites {{ background: {SZIN['felulet2']}; border-radius: 4px;"
                           f" border: 1px solid {SZIN['keret_eros']}; border-left: 4px solid {szin}; }}")
        self.szoveg.setText(szoveg)
        szulo = self.parentWidget()
        if szulo is None:
            return
        szel = min(460, szulo.width() - 40)
        self.setFixedWidth(szel)
        self.adjustSize()
        self.move(szulo.width() - szel - 20, szulo.height() - self.height() - 20)
        self.raise_()
        self.show()
        self._idozito.start(6000 if szint == "hiba" else 3500)


class Valtozas(QWidget):
    valtozott = Signal()
