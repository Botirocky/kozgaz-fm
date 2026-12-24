import contextlib
import json
import os
import subprocess
import sys
import threading
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QCoreApplication

from kozgaz_fm import frissites, frissito, hatter, vezerlo, zar
from kozgaz_fm.beallitasok import Beallitasok, alapertelmezett
from kozgaz_fm.ertesites import Ertesito
from kozgaz_fm.frissites import Kiadas
from kozgaz_fm.orarend import Esemeny, Tipus
from kozgaz_fm.spotify import Spotify
from kozgaz_fm.webpanel import Panel

CSRF = {"x-kozgaz-fm": "1", "host": "panel.local:8080"}


class OraPotlo:
    def __init__(self, t: datetime) -> None:
        self.t = t

    def now(self) -> datetime:
        return self.t


class TickVezerlo:
    _tick = vezerlo.Vezerlo._tick
    _kimaradtak = vezerlo.Vezerlo._kimaradtak

    def __init__(self, elozo: datetime, esemenyek: list[Esemeny]) -> None:
        self._utolso, self._nap, self._esemenyek = elozo, elozo.date(), esemenyek
        self.b = alapertelmezett()
        self.tartalek = SimpleNamespace(passziv=False)
        self.kezelt: list[Tipus] = []
        self.kimaradt: list[str] = []
        self.sorrend: list[str] = []
        self.ertesito = SimpleNamespace(kuld=lambda _e, _c, szoveg, _sz: self.kimaradt.append(szoveg))

    def log(self, _szoveg: str) -> None:
        pass

    def _frissit_nap(self, _most) -> None:
        pass

    def _ejjeli_kert_torles(self, _ma) -> None:
        pass

    def _kezel(self, e: Esemeny) -> None:
        self.kezelt.append(e.tipus)
        self.sorrend.append("csengo")

    def _szinkron(self) -> None:
        self.sorrend.append("szinkron")


@pytest.mark.parametrize("keses, szol", [(25, True), (59, True), (90, False), (3600, False)])
def test_fagyas_utan_a_friss_csengo_megszolal_a_regi_nem(monkeypatch, keses, szol):
    t = datetime(2026, 10, 19, 8, 0)
    v = TickVezerlo(t - timedelta(seconds=5), [Esemeny(t, Tipus.BECSENGO, 1), Esemeny(t, Tipus.BEMONDAS)])
    monkeypatch.setattr(vezerlo, "datetime", OraPotlo(t + timedelta(seconds=keses)))
    v._tick()
    assert v.kezelt == ([Tipus.BECSENGO] if szol else [])
    assert len(v.kimaradt) == (0 if szol else 1)
    assert v.sorrend[-1] == "szinkron"


@pytest.mark.parametrize("mod", ["windows", "deb"])
def test_ha_a_frissito_nem_indul_a_csengetes_megy_tovabb(monkeypatch, tmp_path, mod):
    QCoreApplication.instance() or QCoreApplication([])
    hivasok = []
    v = SimpleNamespace(b=alapertelmezett(), log=lambda _s: None, leallit=lambda: hivasok.append("leallit"))
    f = frissito.Frissito(v)
    f.mod, f.kiadas = mod, Kiadas("99.0.0", "x", "", "")

    def telepit(_csomag, _mod):
        if mod == "windows":
            raise OSError("nem indul")
        return [str(tmp_path / "nincs-ilyen")]

    def azonnal(munka, siker, hiba):
        with contextlib.suppress(OSError):
            siker(munka())

    monkeypatch.setattr(frissites, "csomag_neve", lambda *_a: "csomag")
    monkeypatch.setattr(frissites, "letoltes", lambda *_a: tmp_path / "csomag")
    monkeypatch.setattr(frissites, "telepit", telepit)
    monkeypatch.setattr(frissites, "ujraindit", lambda _p: hivasok.append("ujraindit"))
    monkeypatch.setattr(hatter, "futtat", azonnal)
    monkeypatch.setattr(hatter, "leallit", lambda: hivasok.append("hatter"))
    f.telepites()
    assert hivasok == [] and not f.fut


def test_hosszu_hattermunka_nem_tartja_fel_az_ertesitest(monkeypatch):
    QCoreApplication.instance() or QCoreApplication([])
    enged, kiment = threading.Event(), threading.Event()
    b = alapertelmezett()
    b.ertesites_ntfy, b.ertesites_esemenyek = "https://ntfy.example/teszt", ["hiba"]
    monkeypatch.setattr("kozgaz_fm.ertesites.kikuld", lambda *_a: kiment.set() or [])
    try:
        for _ in range(8):
            hatter.futtat(lambda: enged.wait(10))
        assert Ertesito(lambda: b).kuld("hiba", "Cím", "szöveg")
        assert kiment.wait(3)
    finally:
        enged.set()


@pytest.fixture(scope="module")
def tarolt() -> str:
    return zar.jelszo_hash("jo-jelszo-123", kor=1000)


class Muveletek:
    def vegrehajt(self, feladat):
        return feladat()

    def zenekeres_allapot(self, _adat, _ip, eszkoz):
        return eszkoz


def belep(panel: Panel, jelszo: str, ip: str) -> int:
    return panel.kezel("POST", "/api/v1/munkamenet", CSRF, json.dumps({"jelszo": jelszo}).encode(), ip).statusz


def test_mas_gep_rossz_jelszavai_nem_zarnak_ki(tarolt):
    panel = Panel(Muveletek(), lambda: tarolt)
    for _ in range(zar.MAX_HIBA):
        assert belep(panel, "rossz-jelszo", "10.0.0.66") == 401
    assert belep(panel, "jo-jelszo-123", "10.0.0.66") == 429
    assert belep(panel, "jo-jelszo-123", "10.0.0.5") == 204


def test_suti_torlese_utan_ugyanaz_a_telefon_marad(tarolt):
    panel = Panel(Muveletek(), lambda: tarolt)

    def telefon(ip="10.0.0.7", ujj="iphone", suti=""):
        fejlec = {**CSRF, "x-kozgaz-fm-ujj": ujj, **({"cookie": f"kfm_eszkoz={suti}"} if suti else {})}
        return json.loads(panel.kezel("GET", "/api/v1/zenekeres", fejlec, b"", ip).torzs)["data"]

    elso = telefon()
    assert telefon() == elso and telefon(suti=elso) == elso
    assert telefon(ip="10.0.0.8") != elso and telefon(ujj="android") != elso
    masik = "m" * 24
    assert telefon(suti=masik) == masik and telefon() == elso
    assert telefon(ujj="") != telefon(ujj="")


@pytest.mark.skipif(sys.platform.startswith("win"), reason="Windowson nincs POSIX-jogosultság")
def test_a_titkokat_csak_a_tulajdonos_olvashatja(tmp_path, monkeypatch):
    regi = os.umask(0o022)
    try:
        ut = tmp_path / "beallitasok.json"
        ut.write_text("{}", encoding="utf-8")
        Beallitasok().mentes(ut)
        token = tmp_path / "token.json"
        token.write_text(json.dumps({"refresh_token": "r"}), encoding="utf-8")
        s = Spotify("kliens", token)
        valasz = SimpleNamespace(read=lambda: b'{"access_token": "a"}')
        valasz_kezelo = type("V", (), {"__enter__": lambda _s: valasz, "__exit__": lambda *_a: None})
        monkeypatch.setattr("kozgaz_fm.spotify.urllib.request.urlopen", lambda *_a, **_k: valasz_kezelo())
        s._token_keres({})
    finally:
        os.umask(regi)
    for fajl in (ut, ut.with_suffix(".bak"), token):
        assert fajl.stat().st_mode & 0o077 == 0, fajl


def test_a_naplo_nem_no_a_vegtelensegig(tmp_path, monkeypatch):
    monkeypatch.setenv("KOZGAZ_FM_ADAT", str(tmp_path))
    monkeypatch.setattr(vezerlo, "MAX_NAPLO", 100, raising=False)
    v = SimpleNamespace(naplo=[], naplo_bejegyzes=SimpleNamespace(emit=lambda _s: None))
    for i in range(10):
        vezerlo.Vezerlo.log(v, f"{i}. " + "x" * 40)
    ut = tmp_path / "naplo.txt"
    assert ut.stat().st_size < 200 and "9. x" in ut.read_text(encoding="utf-8")
    assert (tmp_path / "naplo.txt.1").exists()


def test_leallitas_a_surgos_szalakat_is_lezarja():
    kod = ("import threading\nfrom PySide6.QtCore import QCoreApplication\nfrom kozgaz_fm import hatter\n"
           "app = QCoreApplication([])\nhatter.surgos(lambda: 1)\nhatter.leallit()\n"
           "try:\n    hatter.surgos(lambda: 1)\nexcept RuntimeError:\n    print('LEZARVA')\n")
    r = subprocess.run([sys.executable, "-c", kod], capture_output=True, text=True, timeout=30)
    assert "LEZARVA" in r.stdout, r.stderr
