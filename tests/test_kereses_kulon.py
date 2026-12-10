import os
import subprocess
import sys

PROBA = r"""
import os
from PySide6.QtWidgets import QApplication, QListWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

app = QApplication([])
from kozgaz_fm.ui.kereses import KeresoMezo, szur

gyoker = QWidget()
e = QVBoxLayout(gyoker)
lista = QListWidget()
lista.addItems(["Queen – Bohemian Rhapsody", "Wellhello – Apuveded", "Halott Pénz – Darabokra"])
tabla = QTableWidget(2, 2)
for s, (a, b) in enumerate([("07:45", "Becsengetés"), ("08:30", "Kicsengetés")]):
    tabla.setItem(s, 0, QTableWidgetItem(a))
    tabla.setItem(s, 1, QTableWidgetItem(b))
e.addWidget(lista)
e.addWidget(tabla)
assert szur(gyoker, "penz darab") == 1, "ékezet nélküli, több szavas keresés"
assert [lista.item(i).isHidden() for i in range(3)] == [True, True, False]
assert [tabla.isRowHidden(s) for s in range(2)] == [True, True]
szur(gyoker, "BECSENG")
assert [tabla.isRowHidden(s) for s in range(2)] == [False, True]
mezo = KeresoMezo(lambda: gyoker)
mezo.setText("queen")
assert [lista.item(i).isHidden() for i in range(3)] == [False, True, True]
lista.addItem("Új szám")
mezo.alkalmaz()
assert lista.item(3).isHidden(), "frissítés után is szűr"
mezo.clear()
assert not any(lista.item(i).isHidden() for i in range(4)) and not tabla.isRowHidden(1)

from kozgaz_fm.beallitasok import alapertelmezett
from kozgaz_fm.vezerlo import Vezerlo
from kozgaz_fm.ui.fo_ablak import OLDALAK, FoAblak

b = alapertelmezett()
b.hangero = 0
v = Vezerlo(b)
v.b.talcara_zar = False
f = FoAblak(v)
f.show()
app.processEvents()
zene = next(i for i, o in enumerate(OLDALAK) if o[0] == "Zene")
oldal = f.oldalak[zene]
f._feloldva = True
f._kulonvesz(zene)
app.processEvents()
ablak = f.kulon[zene]
assert ablak.isVisible() and oldal.window() is ablak and f.lapok.widget(zene) is not oldal
f._kulonvesz(zene)
assert len(f.kulon) == 1
ablak.close()
app.processEvents()
assert not f.kulon and f.lapok.widget(zene) is oldal and oldal.window() is f
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent

g = f.nav.button(zene)
def eger(tipus, x, gomb):
    hely = QPointF(x, 5)
    QApplication.sendEvent(g, QMouseEvent(tipus, hely, QPointF(g.mapToGlobal(hely.toPoint())), gomb, gomb,
                                          Qt.KeyboardModifier.NoModifier))
eger(QEvent.Type.MouseButtonPress, 5, Qt.MouseButton.LeftButton)
eger(QEvent.Type.MouseMove, g.parentWidget().width() + 100, Qt.MouseButton.LeftButton)
app.processEvents()
assert zene in f.kulon, "a menüpont kihúzása külön ablakot nyit"
f.zarolas()
app.processEvents()
assert not f.kulon, "zároláskor a védett külön ablak bezárul"
print("OK", flush=True)
os._exit(0)
"""


def test_kereses_es_kulon_ablak(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", KOZGAZ_FM_ADAT=str(tmp_path),
               PYTHONPATH=os.pathsep.join(sys.path))
    r = subprocess.run([sys.executable, "-c", PROBA], capture_output=True, text=True, env=env, timeout=120)
    assert "OK" in r.stdout, r.stdout + r.stderr
