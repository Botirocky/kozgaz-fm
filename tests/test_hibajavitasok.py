import os
import subprocess
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication

from kozgaz_fm import hang
from kozgaz_fm.beallitasok import Beallitasok, Bemondas, Ora, Rendkivuli, alapertelmezett, idok_javit
from kozgaz_fm.hang import Szam, ZeneLejatszo
from kozgaz_fm.orarend import napi_esemenyek
from kozgaz_fm.spotify import Spotify
from kozgaz_fm.zenekeres import KeresHiba, youtube_cel
from kozgaz_fm.zenekeres_szerver import ZenekeresSzerver

HANGOK = Path(hang.__file__).parent / "hangok"

ELEJE = """
import os
import shutil
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

from kozgaz_fm import hang, zar
from kozgaz_fm import vezerlo as modul
from kozgaz_fm.beallitasok import Bemondas, Rendkivuli, ZeneForras, alapertelmezett
from kozgaz_fm.orarend import Esemeny, Tipus

app = QApplication([])
adat = Path(os.environ["KOZGAZ_FM_ADAT"])


def var(feltetel, mp=8.0):
    vege = time.monotonic() + mp
    while time.monotonic() < vege and not feltetel():
        hurok = QEventLoop()
        QTimer.singleShot(20, hurok.quit)
        hurok.exec()
    return feltetel()


def beallitas():
    b = alapertelmezett()
    b.frissites_kereses = False
    b.ertesites_esemenyek = []
    return b


def zenes():
    mappa = adat / "zene"
    mappa.mkdir()
    for i in range(3):
        shutil.copy(HANGOK / "becsengo.mp3", mappa / f"dal{i}.mp3")
    b = beallitas()
    b.forrasok = [ZeneForras("mappa", "Teszt", str(mappa))]
    return b


def kesz():
    sys.stdout.flush()
    os._exit(0)

"""


def futtat(tmp_path: Path, kod: str) -> None:
    eleje = ELEJE.replace("HANGOK", f"Path({str(HANGOK)!r})")
    r = subprocess.run([sys.executable, "-c", eleje + kod + "\nprint('RENDBEN')\nkesz()\n"], capture_output=True,
                       text=True, encoding="utf-8", timeout=60,
                       env={**os.environ, "KOZGAZ_FM_ADAT": str(tmp_path), "QT_QPA_PLATFORM": "offscreen",
                            "PYTHONIOENCODING": "utf-8"})
    assert "RENDBEN" in r.stdout, r.stdout + r.stderr


@pytest.fixture
def zene(monkeypatch, tmp_path) -> ZeneLejatszo:
    QCoreApplication.instance() or QCoreApplication([])
    monkeypatch.setenv("KOZGAZ_FM_ADAT", str(tmp_path / "adat"))
    z = ZeneLejatszo()
    monkeypatch.setattr(z, "_elore_letolt", lambda: None)
    z._szol = True
    return z


def test_pin_ablak_nem_allitja_meg_az_orat(tmp_path):
    futtat(tmp_path, """
from kozgaz_fm.ui.fo_ablak import FoAblak

b = beallitas()
b.admin_pin = zar.pin_hash("1234")
v = modul.Vezerlo(b)
ablak = FoAblak(v)
v._frissit_nap = lambda most: None
v._szinkron = lambda: None
csengetesek = []
v.csengetes = lambda hang, leiras, *a, **k: csengetesek.append(leiras)
most = datetime.now()
r = Rendkivuli("Tűzriadó", date.today().isoformat(), "10:00", tipus="riado")
v._utolso = most
v._esemenyek = [Esemeny(most + timedelta(seconds=0.3), Tipus.RIADO, rendkivuli=r),
                Esemeny(most + timedelta(seconds=1.5), Tipus.RIADO_VEGE, rendkivuli=r),
                Esemeny(most + timedelta(seconds=2), Tipus.BECSENGO, 1)]
v._ora.start()
latott = []


def vizsgal():
    assert latott == ["FeloldoAblak"], latott
    assert not v.riasztas and csengetesek == ["1. óra – becsengő"], (v.riasztas, csengetesek)
    print("RENDBEN")
    kesz()


QTimer.singleShot(1000, lambda: latott.append(type(app.activeModalWidget()).__name__))
QTimer.singleShot(3500, lambda: (vizsgal() if latott else None))
QTimer.singleShot(6000, lambda: os._exit(1))
app.exec()
""")


@pytest.mark.parametrize("szoveg", ["https://[@youtube.com/watch?v=x", "https://[youtube.com]/x", "http://[::1/x"])
def test_ertelmezhetetlen_link_elutasitva(szoveg):
    with pytest.raises(KeresHiba) as e:
        youtube_cel(szoveg)
    assert e.value.kod == "bad_link"


def test_varatlan_hiba_egy_keresnel_nem_allitja_meg_a_szinkront(monkeypatch):
    QCoreApplication.instance() or QCoreApplication([])

    def uj(szoveg, *_a, **_k):
        if szoveg == "rossz":
            raise ValueError("váratlan")

    v = SimpleNamespace(b=alapertelmezett(), log=lambda _s: None, zenekeres_uj=uj,
                        keresek=SimpleNamespace(lista=[], keres=lambda _a: None),
                        tartalek=SimpleNamespace(passziv=False),
                        zene=SimpleNamespace(kert_sor=lambda: [], kert_rendez=lambda _p: None))
    v.b.zenekeres_szerver, v.b.zenekeres_szerver_kulcs = "https://zene.example", "k" * 32
    sz = ZenekeresSzerver(v)
    sz._ido.stop()
    fogadott = []
    eredeti = sz._fogad
    monkeypatch.setattr(sz, "_fogad", lambda e: (eredeti(e), fogadott.append(e["azon"])))
    sz._kesz({"uj": [{"azon": "a", "szoveg": "rossz", "eszkoz": "e"}, {"azon": "b", "szoveg": "jó", "eszkoz": "e"}]},
             [])
    assert fogadott == ["a", "b"] and sz._ido.isActive()
    assert sz._kozvetlen["a"]["allapot"] == "elutasitva"
    sz._ido.stop()


def test_lejatszasi_hiba_nem_torli_a_sajat_fajlt(zene, tmp_path):
    sajat = tmp_path / "sajat.mp3"
    letoltott = tmp_path / "adat" / "gyorsitotar" / "youtube" / "yt2.m4a"
    letoltott.parent.mkdir(parents=True)
    for ut in (sajat, letoltott):
        ut.write_bytes(b"x")
    zene._fo_jelzes = lambda: True
    zene.szamok = [Szam("a", sajat, yt="yt1"), Szam("b", letoltott, yt="yt2"), Szam("c", tmp_path / "c.mp3")]
    zene._lejatszasi_hiba(None, "hiba")
    zene.index = 1
    zene._lejatszasi_hiba(None, "hiba")
    assert sajat.exists() and not letoltott.exists()
    assert zene.szamok[0].helyi is None and zene.szamok[1].helyi is None


@pytest.mark.parametrize("mivel", [
    "v._kezel(Esemeny(datetime.now(), Tipus.ZENE_LEALL, 1))",
    "v._kezel(Esemeny(datetime.now(), Tipus.BECSENGO, 2))",
    "v.riasztas_indit()",
    "v.zene_leallit()",
])
def test_betoltes_kozbeni_leallitas_utan_nem_indul_zene(tmp_path, mivel):
    futtat(tmp_path, f"""
v = modul.Vezerlo(beallitas())
b = zenes()
v.b.forrasok = b.forrasok
eredeti = hang.mappa_szamai
hang.mappa_szamai = lambda m: (time.sleep(0.4), eredeti(m))[1]
v._auto_zene = True
v.zene.forras_beallitas(b.forrasok[0])
v.zene.indit()
assert v.zene._betoltes_alatt and not v.zene.szol
{mivel}
assert var(lambda: bool(v.zene.szamok))
var(lambda: v.zene.szol, 0.3)
assert not v.zene.szol
v.zene_indit()
assert v.zene.szol
""")


def test_serult_csengohang_helyett_a_beepitett_szol(tmp_path):
    futtat(tmp_path, """
rossz = adat / "rossz.wav"
rossz.write_bytes(b"nem hang" * 50)
b = beallitas()
v = modul.Vezerlo(b)
uzenetek = []
v.uzenet.connect(lambda szoveg, szint: uzenetek.append((szoveg, szint)))
eredeti_ut = hang.hang_ut
hang.hang_ut = lambda s: rossz if s == "sajat:rossz" else eredeti_ut(s)
lejatszott = []
eredeti = v.csengo.lejatszas
v.csengo.lejatszas = lambda hang, *a, **k: (lejatszott.append((str(hang), *a)), eredeti(hang, *a, **k))[1]
b.hang_becsengo = b.hang_riasztas = "sajat:rossz"
v.csengetes("sajat:rossz")
assert var(lambda: len(lejatszott) == 2), lejatszott
assert lejatszott[1][0] == "beepitett:becsengo" and v.csengo.szol
assert len(uzenetek) == 1 and uzenetek[0][1] == "hiba"
v.csengo.megallit()
lejatszott.clear()
v._tartalek = lambda h: "beepitett:riaszto"
v.riasztas_indit()
assert var(lambda: len(lejatszott) == 2), lejatszott
assert lejatszott[1] == ("beepitett:riaszto", 100, True) and v.riasztas
v.riasztas_leallit()
lejatszott.clear()
hang.hang_ut = lambda s: rossz
v.csengetes("sajat:rossz")
var(lambda: len(lejatszott) > 2, 1.5)
assert len(lejatszott) == 2, lejatszott
""")


def test_ugyanaz_a_serult_csengohang_masodszor_sem_ragad_be(tmp_path):
    futtat(tmp_path, """
rossz = adat / "rossz.wav"
rossz.write_bytes(b"nem hang" * 50)
csengo = hang.CsengoLejatszo()
hibak = []
csengo.hibas.connect(lambda: hibak.append(1))
for i in (1, 2, 3):
    csengo.lejatszas(rossz, 1)
    assert var(lambda: len(hibak) == i and not csengo.szol, 4), (i, hibak, csengo.szol)
""")


def test_kezzel_leallitott_zene_mentestol_nem_indul_ujra(tmp_path):
    futtat(tmp_path, """
v = modul.Vezerlo(zenes())
szunet = [2]
modul.zene_szunet = lambda b, most: szunet[0]
v._szinkron()
assert v._auto_zene and var(lambda: v.zene.szol)
v.zene_leallit()
v.mentes()
assert not v.zene.szol and not v._auto_zene
szunet[0] = 3
v._szinkron()
assert v.zene.szol, "a következő szünetben újra kell indulnia"
v.zene_leallit()
v.zene_indit()
v.zene.megallit(elhalkitas=False)
v.mentes()
assert v.zene.szol, "kézi indítás után a leállítás már nem számít"
v.zene_leallit()
v.ma_kapcsolo("ma_nincs_zene", False)
assert v.zene.szol
""")


def test_letoltott_szam_elindul_ha_kozben_elotte_kikerul_egy(zene, monkeypatch):
    zene.szamok = [Szam("a", yt="a"), Szam("b", yt="b"), Szam("c", yt="c")]
    monkeypatch.setattr(zene, "_letolt", lambda _s: None)
    inditott = []
    monkeypatch.setattr(zene, "_forrast_indit", lambda url, _ms=None: inditott.append(Path(url.toLocalFile()).name))
    zene._jatszd(1)
    zene._sorbol_kivesz(zene.szamok[0])
    zene._letoltve(zene.szamok[0], Path("/x/b.m4a"))
    assert inditott == ["b.m4a"]
    zene._jatszd(1)
    zene.index = 0
    zene._letoltve(zene.szamok[1], Path("/x/c.m4a"))
    assert inditott == ["b.m4a"]


def test_bemondas_leallitasa_nem_torli_a_varakozo_csengot(tmp_path):
    futtat(tmp_path, """
b = beallitas()
assert b.hang_jelzo == b.hang_gong
v = modul.Vezerlo(b)
v._sor.append(modul._Feladat("hang", b.hang_jelzo))
v.csengo._aktiv = True
v.bemondas(Bemondas("Teszt", "10:00", tartalom="szöveg"))
assert len(v._sor) == 3
v.csengo._aktiv = False
v.bemondas_leallit()
assert [(f.ertek, f.cel) for f in v._sor] == [(b.hang_jelzo, "csengo")]
""")


def rossz_idok() -> Beallitasok:
    b = alapertelmezett()
    b.rendek[0].orak.append(Ora("25:00", "26:00"))
    b.bemondasok = [Bemondas("Rossz", "xx"), Bemondas("Jó", "10:00")]
    b.rendkivuli = [Rendkivuli("Rossz", "2026-10-19", "", tipus="csend", ig="9")]
    b.reggeli_zene, b.reggeli_zene_tol = True, "hét óra"
    return b


def test_hibas_idopontot_kijavitja_es_jelzi():
    b = rossz_idok()
    orak = len(b.rendek[0].orak)
    assert len(idok_javit(b)) == 4
    assert len(b.rendek[0].orak) == orak - 1 and b.reggeli_zene_tol == "07:30"
    assert [x.aktiv for x in b.bemondasok] == [False, True] and not b.rendkivuli[0].aktiv
    assert napi_esemenyek(b, date(2026, 10, 19))
    assert idok_javit(b) == [] and idok_javit(alapertelmezett()) == []


def test_hibas_idoponttal_mentett_beallitas_is_csenget(tmp_path):
    ut = tmp_path / "beallitasok.json"
    rossz_idok().mentes(ut)
    b = Beallitasok.betoltes(ut)
    assert napi_esemenyek(b, date(2026, 10, 19)) and b.bemondasok[1].aktiv


def test_hibas_idopontos_import_elutasitva(tmp_path):
    futtat(tmp_path, """
import json
from dataclasses import asdict

from kozgaz_fm.ui import beallitas_oldal

v = modul.Vezerlo(beallitas())
oldal = beallitas_oldal.BeallitasOldal(v)
rossz = beallitas()
rossz.csengo_hangero = 12
rossz.reggeli_zene_tol = "xx"
ut = adat / "import.json"
ut.write_text(json.dumps(asdict(rossz)), encoding="utf-8")
beallitas_oldal.QFileDialog.getOpenFileName = lambda *a: (str(ut), "")
jelzett = []
beallitas_oldal.QMessageBox.warning = lambda _s, _c, szoveg: jelzett.append(szoveg)
beallitas_oldal.QMessageBox.question = lambda *a: beallitas_oldal.QMessageBox.StandardButton.Yes
oldal._import()
assert len(jelzett) == 1 and "xx" in jelzett[0] and v.b.csengo_hangero != 12
rossz.reggeli_zene_tol = "07:10"
ut.write_text(json.dumps(asdict(rossz)), encoding="utf-8")
oldal._import()
assert len(jelzett) == 1 and v.b.csengo_hangero == 12
""")


def test_nap_kiszamitasa_hiba_utan_ujraprobalja(tmp_path):
    futtat(tmp_path, """
v = modul.Vezerlo(beallitas())
eredeti, modul.napi_esemenyek = modul.napi_esemenyek, lambda b, nap: 1 / 0
most = datetime(2026, 10, 19, 7, 0)
v._nap = None
try:
    v._frissit_nap(most)
except ZeroDivisionError:
    pass
modul.napi_esemenyek = eredeti
v._frissit_nap(most)
assert v._esemenyek
""")


def test_ora_visszaallitasakor_nem_csenget_ketszer(tmp_path):
    futtat(tmp_path, """
class Ora(datetime):
    @classmethod
    def now(cls, tz=None):
        return most


v = modul.Vezerlo(beallitas())
modul.datetime = Ora
t = datetime(2026, 10, 19, 8, 25)
kezelt = []
v._kezel = lambda e: kezelt.append(e.ora)
v._reggeli_onteszt = lambda most: None
v._szinkron = lambda: None
v._nap = t.date()
v._esemenyek = [Esemeny(t, Tipus.BECSENGO, 2), Esemeny(t + timedelta(seconds=5), Tipus.BECSENGO, 3)]
for mp in (-1, 0.1, -2, -1.7, 0.1, 4.9, 5.1):
    most = t + timedelta(seconds=mp)
    v._tick()
assert kezelt == [2, 3], kezelt
for mp in (-3600, -3599.9):
    most = t + timedelta(seconds=mp)
    v._tick()
assert v._utolso == most, "nagy óraállítás után a valódi időt kell követni"
""")


@pytest.mark.parametrize("tartalom", [b"[]", b"\xff\xfe", b"{", b"null"])
def test_serult_spotify_token_nem_allitja_meg_a_programot(tmp_path, tartalom):
    ut = tmp_path / "token.json"
    ut.write_bytes(tartalom)
    assert not Spotify("kliens", ut).bejelentkezve
