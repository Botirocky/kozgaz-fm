from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication

from kozgaz_fm import hang
from kozgaz_fm.beallitasok import ZeneForras
from kozgaz_fm.hang import Szam, ZeneLejatszo


@pytest.fixture
def zene(monkeypatch) -> ZeneLejatszo:
    QCoreApplication.instance() or QCoreApplication([])
    monkeypatch.setattr(hang.hatter, "futtat", lambda fv, siker=None, hiba=None: siker and siker(fv()))
    z = ZeneLejatszo()
    z.forras = ZeneForras("mappa", "Fő", "x")
    monkeypatch.setattr(z, "_forrast_indit", lambda *a, **k: None)
    monkeypatch.setattr(z, "_elore_letolt", lambda: None)
    z.szamok = [Szam(c, Path(c)) for c in "abc"]
    z._szol = True
    return z


def jelzesek(z: ZeneLejatszo) -> list[int]:
    lista: list[int] = []
    z.lista_vege.connect(lambda: lista.append(1))
    return lista


def test_kovetkezo_lista_nelkul_korbe_jar(zene):
    vege = jelzesek(zene)
    zene._jatszd(2)
    zene._jatszd(zene.index + 1)
    QCoreApplication.processEvents()
    assert zene.most_cim == "a" and not vege


def test_lista_vegen_jelez_es_nem_kezdi_elolrol(zene):
    vege = jelzesek(zene)
    zene.kovetkezo_lista = True
    zene._jatszd(1)
    zene._jatszd(zene.index + 1)
    QCoreApplication.processEvents()
    assert zene.most_cim == "c" and not vege
    zene._jatszd(zene.index + 1)
    QCoreApplication.processEvents()
    assert zene.most_cim == "c" and vege == [1]


def test_szunetben_megallt_lista_vegen_inditaskor_valt(zene):
    vege = jelzesek(zene)
    zene.kovetkezo_lista = True
    zene._jatszd(2)
    zene.megallit(elhalkitas=False)
    assert zene.index == 2 and zene._vegere_ert
    zene._jatszd(zene.index)
    QCoreApplication.processEvents()
    assert vege == [1]


def test_haladas(zene, monkeypatch):
    monkeypatch.setattr(zene.lejatszo, "duration", lambda: 200_000)
    monkeypatch.setattr(zene.lejatszo, "position", lambda: 50_000)
    assert zene.haladas()[:2] == (50_000, 200_000)
    monkeypatch.setattr(zene.lejatszo, "duration", lambda: 0)
    assert zene.haladas() is None
