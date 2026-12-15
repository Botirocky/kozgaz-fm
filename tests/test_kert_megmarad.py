import os
import subprocess
import sys

ELSO = r"""
from datetime import datetime, timedelta
from PySide6.QtWidgets import QApplication
app = QApplication([])
from kozgaz_fm.beallitasok import alapertelmezett
from kozgaz_fm.hang import Szam
from kozgaz_fm.vezerlo import Vezerlo
from kozgaz_fm.zenekeres import Keres

v = Vezerlo(alapertelmezett())
v.keresek.lista = [
    Keres("a1", "szam", "", "e1", "1.2.3.4", datetime.now() - timedelta(hours=20), allapot="elfogadva", cim="Szám",
          yt="abcdefghijk", hossz=200),
    Keres("a2", "masik", "", "e2", "1.2.3.4", datetime.now()),
    Keres("a3", "harmadik", "", "e3", "1.2.3.4", datetime.now(), allapot="elfogadva", cim="Harmadik",
          yt="bbbbbbbbbbb", hossz=200),
]
v.zene.kert_visszatolt([Szam("Szám", yt="abcdefghijk")])
v.keres_szerver.szavazatok.leadott = {"a1": {"e9"}}
v.keres_szerver._tavoli = {"a1"}
v.leallit()
"""

MASODIK = r"""
from PySide6.QtWidgets import QApplication
app = QApplication([])
from kozgaz_fm.beallitasok import alapertelmezett
from kozgaz_fm.vezerlo import Vezerlo
from kozgaz_fm.zenekeres import UJRAINDULT

v = Vezerlo(alapertelmezett())
allapot = {k.azon: (k.allapot, k.ok) for k in v.keresek.lista}
assert allapot == {"a1": ("elfogadva", ""), "a2": ("elutasitva", UJRAINDULT), "a3": ("elfogadva", "")}, allapot
assert [(s.cim, s.yt, s.kert) for s in v.zene.kert_mentesre()] == [("Szám", "abcdefghijk", True)]
assert v.keres_szerver.szavazatok.leadott == {"a1": {"e9"}}
assert v.keres_szerver._tavoli == {"a1"}
assert v.keresek.maradek("e3", 2) == 1
assert v.keresek.maradek("e2", 2) == 2
v.leallit()
print("OK")
"""


def test_keresek_ujrainditas_utan_megmaradnak(tmp_path):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", KOZGAZ_FM_ADAT=str(tmp_path),
               XDG_CACHE_HOME=str(tmp_path / "cache"), PYTHONPATH=os.pathsep.join(sys.path))
    for kod in (ELSO, MASODIK):
        eredmeny = subprocess.run([sys.executable, "-c", kod], env=env, capture_output=True, text=True, timeout=120)
        assert eredmeny.returncode == 0, eredmeny.stderr[-2000:]
    assert "OK" in eredmeny.stdout, eredmeny.stdout + eredmeny.stderr[-2000:]
