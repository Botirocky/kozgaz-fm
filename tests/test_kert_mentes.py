import shutil
import subprocess

import pytest

from kozgaz_fm import kert_mentes


def test_fajlnev_tiszta():
    assert kert_mentes.fajlnev('AC/DC: "Back" in Black?') == "ACDC Back in Black.mp3"
    assert kert_mentes.fajlnev("   ") == "Kért szám.mp3"


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="nincs ffmpeg")
def test_mentes_mp3(tmp_path, monkeypatch):
    forras = tmp_path / "forras.wav"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1", str(forras)],
                   check=True)
    monkeypatch.setattr(kert_mentes.youtube, "letoltes", lambda yt, mappa: forras)
    cel = tmp_path / "ki"
    ut = kert_mentes.mentes("abcdefghijk", "Próba – Dal", cel)
    assert ut == cel / "Próba – Dal.mp3" and ut.stat().st_size > 1000
    assert kert_mentes.mentes("abcdefghijk", "Próba – Dal", cel) is None


def test_helyi_talalat_archivumbol_es_zenemappabol(tmp_path):
    archiv, zenek = tmp_path / "kert", tmp_path / "Zenék"
    (zenek / "magyar").mkdir(parents=True)
    archiv.mkdir()
    (zenek / "magyar" / "Wellhello - Apuveded.mp3").write_bytes(b"x")
    (archiv / kert_mentes.fajlnev("Valaki - Dal (Official Video)")).write_bytes(b"x")
    assert kert_mentes.helyi_talalat("Valaki - Dal (Official Video)", [archiv, zenek]).parent == archiv
    assert kert_mentes.helyi_talalat("WELLHELLO - Apuveded (Official Music Video)", [archiv, zenek]).name == \
        "Wellhello - Apuveded.mp3"
    assert kert_mentes.helyi_talalat("Wellhello - Más szám", [archiv, zenek]) is None
    assert kert_mentes.helyi_talalat("Bármi", [tmp_path / "nincs"]) is None
