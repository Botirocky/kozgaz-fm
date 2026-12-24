__lazy_modules__ = [
    "contextlib",
    "logging",
    "random",
    "time",
    "dataclasses",
    "pathlib",
    "PySide6.QtCore",
    "PySide6.QtMultimedia",
    "kozgaz_fm",
    "kozgaz_fm.atuszas",
    "kozgaz_fm.beallitasok",
    "kozgaz_fm.hangossag",
    "kozgaz_fm.kimenetek",
    "kozgaz_fm.sajat_hangok",
    "kozgaz_fm.spotify",
    "kozgaz_fm.dalszoveg",
    "kozgaz_fm.szuro",
    "kozgaz_fm.utvonalak",
]

import contextlib
import logging
import random
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QTimer, QUrl, QVariantAnimation, Signal
from PySide6.QtMultimedia import QMediaPlayer

from kozgaz_fm import atuszas, hatter, sajat_hangok, youtube
from kozgaz_fm.atuszas import CSENGO_ELHALKITAS_MP, KEZI_ATUSZTATAS_MP, MIN_LEVAGAS_MS, CsendTar
from kozgaz_fm.beallitasok import BEEPITETT_HANGOK, REGI_HANGOK, ZeneForras
from kozgaz_fm.dalszoveg import DalszovegTar
from kozgaz_fm.hangossag import Kiegyenlito
from kozgaz_fm.kimenetek import TobbLejatszo, ZonaKimenet, eszkoz_azonosito, kimeneti_eszkoz
from kozgaz_fm.sajat_hangok import HANGFAJLOK
from kozgaz_fm.spotify import Spotify, SpotifyHiba, spotify_uri
from kozgaz_fm.szuro import Szuro
from kozgaz_fm.utvonalak import beepitett_hang, gyorsitotar_mappa

if TYPE_CHECKING:
    from kozgaz_fm.dalszoveg_or import DalszovegOr

naplo = logging.getLogger(__name__)

FORRAS_TIPUSOK = {"mappa": "Mappa", "fajlok": "Fájlok", "youtube": "YouTube", "spotify": "Spotify"}
VEDELEM_MS = 350
KESO_MERES_MS = 8000
LISTA_MEGORZES_MP = 4 * 3600
SPOTIFY_MAX_KIHAGYAS = 8


def hang_ut(ertek: str) -> Path | None:
    if ertek.startswith("beepitett:"):
        nev = ertek.split(":", 1)[1]
        nev = nev if nev in BEEPITETT_HANGOK else REGI_HANGOK.get(nev, "")
        return beepitett_hang(nev) if nev in BEEPITETT_HANGOK else None
    if sajat_hangok.sajat(ertek):
        return sajat_hangok.ut(ertek)
    ut = Path(ertek)
    return ut if ut.is_file() else None


def hang_nev(ertek: str) -> str:
    if ertek.startswith("beepitett:"):
        nev = ertek.split(":", 1)[1]
        return BEEPITETT_HANGOK.get(nev) or BEEPITETT_HANGOK.get(REGI_HANGOK.get(nev, ""), "Ismeretlen")
    if sajat_hangok.sajat(ertek):
        return sajat_hangok.nev(ertek)
    return Path(ertek).name


__all__ = ["CsengoLejatszo", "Szam", "ZeneLejatszo", "eszkoz_azonosito", "hang_nev", "hang_ut", "kimeneti_eszkoz"]


def _hangero(szazalek: float) -> float:
    return max(0.0, min(1.0, szazalek / 100.0)) ** 2


def _kimeneti_szint(szazalek: float, erosites: float) -> float:
    return min(1.0, _hangero(szazalek) * erosites)


def _helyi_ut(url: QUrl) -> Path | None:
    return Path(url.toLocalFile()) if url.isLocalFile() else None


class _Vedelem:
    def __init__(self) -> None:
        self._ig = 0.0

    def indit(self) -> None:
        self._ig = time.monotonic() + VEDELEM_MS / 1000

    def hatra_ms(self) -> int:
        return max(0, int((self._ig - time.monotonic()) * 1000) + 1) if self._ig > time.monotonic() else 0


class CsengoLejatszo(QObject):
    kesz = Signal()
    hibas = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.lejatszo = TobbLejatszo(self)
        self.kimenet = self.lejatszo
        self.lejatszo.mediaStatusChanged.connect(self._statusz)
        self.lejatszo.errorOccurred.connect(self._hiba)
        self._aktiv = False
        self._vedelem = _Vedelem()
        self._jel = 0
        self._fuggo_zonak: list[ZonaKimenet] | None = None

    @property
    def szol(self) -> bool:
        return self._aktiv

    def eszkoz(self, azonosito: str) -> None:
        self.zonak([ZonaKimenet("Alapértelmezett", azonosito)])

    def zonak(self, lista: list[ZonaKimenet]) -> None:
        if not self._aktiv or not self.lejatszo.ujraepitendo(lista):
            self._fuggo_zonak = None
            self.lejatszo.zonak(lista)
        else:
            self._fuggo_zonak = list(lista)

    def lejatszas(self, ertek: str | Path, hangero: int, ismetles: bool = False, cel: str = "csengo") -> bool:
        ut = ertek if isinstance(ertek, Path) else hang_ut(ertek)
        if ut is None or not ut.exists():
            naplo.warning("A hangfájl nem található: %s", ertek)
            return False
        self._aktiv = True
        self._jel += 1
        jel = self._jel
        hatra = self._vedelem.hatra_ms()
        if hatra:
            QTimer.singleShot(hatra, lambda: self._indit(jel, ut, hangero, ismetles, cel))
        else:
            self._indit(jel, ut, hangero, ismetles, cel)
        return True

    def _indit(self, jel: int, ut: Path, hangero: int, ismetles: bool, cel: str = "csengo") -> None:
        if jel != self._jel or not self._aktiv:
            return
        self.lejatszo.stop()
        if not self.lejatszo.aktiv(cel):
            naplo.warning("Nincs zóna ehhez: %s", cel)
            self._vege()
            return
        self.kimenet.setVolume(_hangero(hangero))
        self.lejatszo.setLoops(QMediaPlayer.Loops.Infinite if ismetles else 1)
        self.lejatszo.setSource(QUrl())
        self.lejatszo.setSource(QUrl.fromLocalFile(str(ut)))
        self.lejatszo.play()
        self._vedelem.indit()

    def megallit(self) -> None:
        if self._aktiv:
            self._jel += 1
            self.lejatszo.stop()
            self._vedelem.indit()
            self._vege()

    def elenged(self) -> None:
        self.megallit()
        self.lejatszo.elenged()
        self._vedelem.indit()

    def _statusz(self, statusz: QMediaPlayer.MediaStatus) -> None:
        if statusz == QMediaPlayer.MediaStatus.InvalidMedia:
            self._hibas_vege()
        elif statusz == QMediaPlayer.MediaStatus.EndOfMedia:
            self._vege()

    def _hiba(self, _hiba, szoveg: str) -> None:
        naplo.warning("Csengőhang-hiba: %s", szoveg)
        self._hibas_vege()

    def _hibas_vege(self) -> None:
        if self._aktiv:
            self.hibas.emit()
            self._vege()

    def _vege(self) -> None:
        if self._aktiv:
            self._aktiv = False
            self._vedelem.indit()
            QTimer.singleShot(VEDELEM_MS, self._kesz_jelzes)

    def _kesz_jelzes(self) -> None:
        if not self._aktiv:
            if self._fuggo_zonak is not None:
                lista, self._fuggo_zonak = self._fuggo_zonak, None
                self.lejatszo.zonak(lista)
            self.kesz.emit()


@dataclass
class Szam:
    cim: str
    helyi: Path | None = None
    yt: str = ""
    kert: bool = False
    keresbol: bool = False
    szavazat: int = 0


def mappa_szamai(mappa: Path) -> list[Szam]:
    fajlok = sorted(p for p in mappa.rglob("*") if p.suffix.lower() in HANGFAJLOK and p.is_file())
    return [Szam(p.stem, p) for p in fajlok]


def fajl_lista(cim: str) -> list[Szam]:
    szamok = []
    for sor in cim.splitlines():
        ut = Path(sor.strip())
        if not sor.strip() or not ut.is_file():
            continue
        if ut.suffix.lower() in (".m3u", ".m3u8"):
            for elem in ut.read_text(encoding="utf-8", errors="replace").splitlines():
                elem = elem.strip()
                if elem and not elem.startswith("#"):
                    cel = Path(elem) if Path(elem).is_absolute() else ut.parent / elem
                    if cel.is_file():
                        szamok.append(Szam(cel.stem, cel))
        elif ut.suffix.lower() in HANGFAJLOK:
            szamok.append(Szam(ut.stem, ut))
    return szamok


class ZeneLejatszo(QObject):
    szam_valtozott = Signal(str, str)
    kert_szol = Signal(str)
    allapot_valtozott = Signal(bool)
    hiba = Signal(str)
    lista_valtozott = Signal()
    kiszurve = Signal(str)
    lista_vege = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.lejatszo = TobbLejatszo(self)
        self.kimenet = self.lejatszo
        self._kifuto = TobbLejatszo(self)
        self._kifuto_kimenet = self._kifuto
        for lejatszo in (self.lejatszo, self._kifuto):
            lejatszo.mediaStatusChanged.connect(self._statusz)
            lejatszo.errorOccurred.connect(self._lejatszasi_hiba)
            lejatszo.playbackStateChanged.connect(self._lejatszas_allapot)
            lejatszo.positionChanged.connect(self._pozicio)
        self.kiegyenlito: Kiegyenlito | None = None
        self._erosites = 1.0
        self._kifuto_alap = 0.0
        self._kifuto_animacio = QVariantAnimation(self)
        self._kifuto_animacio.valueChanged.connect(
            lambda v: self._kifuto_kimenet.setVolume(self._kifuto_alap * atuszas.gorbe_ki(float(v))))
        self._kifuto_animacio.finished.connect(self._kifuto_leallit)
        self.atusztatas_mp = 5.0
        self.atusztatas_be = True
        self.csend_tar: CsendTar | None = None
        self._csend_probalt: set[str] = set()
        self._gorbe = ""
        self._fo_alap = 0.0
        self.forras: ZeneForras | None = None
        self.spotify: Spotify | None = None
        self.spotify_eszkoz = ""
        self.szamok: list[Szam] = []
        self._fuggo_kert: list[Szam] = []
        self.index = 0
        self.kovetkezo_lista = False
        self._vegere_ert = False
        self.keveres = True
        self.gyorsitotar = True
        self.hangero_ertek = 60
        self.elhalkitas_mp = 3.0
        self._halkitva = False
        self._szol = False
        self._betoltes_alatt = False
        self._indit_betoltes_utan = False
        self._hibasorozat = 0
        self._letoltes_alatt: set[str] = set()
        self._varakozo: tuple[Szam, int] | None = None
        self._generacio = 0
        self._animacio = QVariantAnimation(self)
        self._animacio.valueChanged.connect(self._fo_szint)
        self._animacio_vege: list = []
        self._animacio.finished.connect(self._animacio_kesz)
        self._spotify_figyelo = QTimer(self)
        self._spotify_figyelo.setInterval(5000)
        self._spotify_figyelo.timeout.connect(self._spotify_frissit)
        self.most_cim = ""
        self._vedelem = _Vedelem()
        self._indito_jel = 0
        self._zona_folytat = False
        self.szuro: Szuro | None = None
        self.korhatar_tiltas = False
        self._korhatarosak: set[str] = set()
        self._tragarak: set[str] = set()
        self._tiltott_ytok: frozenset[str] = frozenset()
        self._tiltott_kulcsok: frozenset[str] = frozenset()
        self._spotify_felirat = ""
        self.szoveg_or: DalszovegOr | None = None
        self._tarolt: dict[tuple[str, str], tuple[list[Szam], int, float]] = {}
        self._spotify_kihagyas = 0

    @property
    def szol(self) -> bool:
        return self._szol

    @property
    def spotify_mod(self) -> bool:
        return self.forras is not None and self.forras.tipus == "spotify"

    def eszkoz(self, azonosito: str) -> None:
        self.zonak([ZonaKimenet("Alapértelmezett", azonosito)])

    def zonak(self, lista: list[ZonaKimenet]) -> None:
        if not self.lejatszo.ujraepitendo(lista):
            for lejatszo in (self.lejatszo, self._kifuto):
                lejatszo.zonak(lista)
                lejatszo.aktiv("zene")
            return
        folyt = self._szol and not self.spotify_mod
        if folyt:
            self.megallit(elhalkitas=False, kovetkezore=False)
        for lejatszo in (self.lejatszo, self._kifuto):
            lejatszo.zonak(lista)
            lejatszo.aktiv("zene")
        if folyt:
            self._zona_folytat = True
            QTimer.singleShot(VEDELEM_MS + 50, self._zona_utan_folytat)

    def _zona_utan_folytat(self) -> None:
        if self._zona_folytat:
            self._zona_folytat = False
            self.indit()

    def _fo_jelzes(self) -> bool:
        kuldo = self.sender()
        return not isinstance(kuldo, TobbLejatszo) or kuldo is self.lejatszo

    def _kifuto_leallit(self) -> None:
        self._kifuto_animacio.stop()
        if self._kifuto.playbackState() != QMediaPlayer.PlaybackState.StoppedState:
            self._kifuto.stop()
            self._vedelem.indit()

    def _fo_szint(self, ertek) -> None:
        t = float(ertek)
        if self._gorbe == "be":
            szint = _kimeneti_szint(self._cel_hangero(), self._erosites) * atuszas.gorbe_be(t)
        elif self._gorbe == "ki":
            szint = self._fo_alap * atuszas.gorbe_ki(t)
        else:
            szint = _kimeneti_szint(t, self._erosites)
        self.kimenet.setVolume(szint)

    def _atuszas_ms(self) -> int:
        return atuszas.atuszas_hossz_ms(self.atusztatas_be, self.atusztatas_mp)

    def _csend_ms(self, ut: Path | None) -> tuple[int, int]:
        if ut is None or self.csend_tar is None or not self.atusztatas_be:
            return 0, 0
        mert = self.csend_tar.keres(ut)
        if mert is None:
            return 0, 0
        eleje, vege = (int(x * 1000) for x in mert)
        return eleje if eleje >= MIN_LEVAGAS_MS else 0, vege if vege >= MIN_LEVAGAS_MS else 0

    def _csend_elore(self) -> None:
        tar = self.csend_tar
        if tar is None or not self.atusztatas_be or not self.szamok:
            return
        for eltolas in range(3):
            ut = self.szamok[(self.index + eltolas) % len(self.szamok)].helyi
            if ut is None or str(ut) in self._csend_probalt or tar.keres(ut) is not None:
                continue
            self._csend_probalt.add(str(ut))
            hatter.futtat(lambda ut=ut: atuszas.csend_meres(ut), lambda e, ut=ut: tar.beir(ut, *e))

    def _kifuto_halkit(self, ms: int) -> None:
        if self._kifuto.playbackState() == QMediaPlayer.PlaybackState.StoppedState:
            return
        self._kifuto_alap = self._kifuto_kimenet.volume()
        self._kifuto_animacio.stop()
        self._kifuto_animacio.setStartValue(0.0)
        self._kifuto_animacio.setEndValue(1.0)
        self._kifuto_animacio.setDuration(ms)
        self._kifuto_animacio.start()

    def _atuszas_indit(self, ms: int) -> None:
        self.lejatszo, self._kifuto = self._kifuto, self.lejatszo
        self.kimenet, self._kifuto_kimenet = self._kifuto_kimenet, self.kimenet
        self._kifuto_halkit(ms)

    def _kezi_atuszas_ms(self) -> int:
        ms = min(self._atuszas_ms(), int(KEZI_ATUSZTATAS_MP * 1000))
        if (ms <= 0 or not self._szol or self._halkitva or self.spotify_mod or self._vedelem.hatra_ms()
                or self.lejatszo.playbackState() != QMediaPlayer.PlaybackState.PlayingState):
            return 0
        return ms

    def _pozicio(self, pozicio: int) -> None:
        if not self._fo_jelzes() or not self._szol or self._halkitva or len(self.szamok) < 2:
            return
        atusztatas = self._atuszas_ms()
        hossz = self.lejatszo.duration()
        if atusztatas <= 0 or hossz < atusztatas * 3:
            return
        vege_csend = self._csend_ms(self.szamok[self.index % len(self.szamok)].helyi)[1]
        if pozicio < atuszas.atuszas_kezdet_ms(hossz, vege_csend, atusztatas):
            return
        if self._kifuto.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            return
        if self._lista_vegen():
            return
        kovetkezo = (self.index + 1) % len(self.szamok)
        szam = self.szamok[kovetkezo]
        if not szam.helyi:
            return
        self._atuszas_indit(atusztatas)
        self.index = kovetkezo
        volt_kert = szam.kert
        if szam.kert:
            szam.kert = False
            self.kert_szol.emit(szam.yt)
        self._lejatszott_kereseket_kivesz(szam, volt_kert)
        self.most_cim = szam.cim
        self.szam_valtozott.emit(szam.cim, self.forras.nev if self.forras else "")
        self._forrast_indit(QUrl.fromLocalFile(str(szam.helyi)), atusztatas)
        self._elore_letolt()

    def _szuro_ok(self, szam: Szam) -> str | None:
        if szam.yt and szam.yt in self._korhatarosak:
            return "korhatáros"
        if szam.cim in self._tragarak:
            return "trágár szöveg"
        if self.tiltott_e(szam.yt, szam.cim):
            return "letiltott szám"
        if not self.szuro:
            return None
        mappa = szam.helyi.parent.name if szam.helyi and not szam.yt else ""
        talalt = self.szuro.talalat(szam.cim, mappa)
        return f"tiltott szó: {talalt}" if talalt else None

    def _szurt(self, szamok: list[Szam]) -> tuple[list[Szam], int]:
        maradt = [s for s in szamok if s.kert or self._szuro_ok(s) is None]
        return maradt, len(szamok) - len(maradt)

    def szuro_beallitas(self, szuro: Szuro | None, korhatar_tiltas: bool) -> None:
        regi = self.szuro.kulcs if self.szuro is not None else None
        uj = szuro.kulcs if szuro is not None else None
        if regi == uj and korhatar_tiltas == self.korhatar_tiltas:
            return
        self.szuro = szuro
        self.korhatar_tiltas = korhatar_tiltas
        if not korhatar_tiltas:
            self._korhatarosak.clear()
        self._tarolt.clear()
        if not self.szamok:
            return
        regi = self.szamok
        horgony = regi[self.index] if self.index < len(regi) else None
        maradt = [s for s in regi if (s is horgony and self._szol) or s.kert or self._szuro_ok(s) is None]
        kiszurt = len(regi) - len(maradt)
        if not kiszurt:
            return
        elotte = sum(1 for s in regi[:self.index] if any(s is m for m in maradt))
        self.szamok = maradt
        self.index = elotte % len(maradt) if maradt else 0
        self.lista_valtozott.emit()
        self.kiszurve.emit(f"A szűrő {kiszurt} számot kivett a lejátszási sorból")

    def ujrakever(self) -> bool:
        if self.spotify_mod or len(self.szamok) < 3:
            return False
        eleje = self.szamok[:self.index + 1]
        hatra = self.szamok[self.index + 1:]
        tobbi = [s for s in hatra if not (s.kert or s.keresbol)]
        random.shuffle(tobbi)
        self.szamok = eleje + [s for s in hatra if s.kert or s.keresbol] + tobbi
        self.lista_valtozott.emit()
        self._elore_letolt()
        return True

    def vizsgalando(self) -> list[Szam]:
        if self.spotify_mod or not self.szamok:
            return []
        hossz = len(self.szamok)
        sorrend = (self.szamok[(self.index + i) % hossz] for i in range(hossz))
        return [s for s in sorrend if not (s.kert or s.keresbol)]

    def tragarak_torlese(self) -> None:
        self._tragarak.clear()
        self._tarolt.clear()

    def tragarat_kivesz(self, szam: Szam, reszlet: str) -> None:
        self._tragarak.add(szam.cim)
        self._tarolt.clear()
        if szam.kert or szam.keresbol or not any(s is szam for s in self.szamok):
            return
        self.kiszurve.emit(f"Trágár szövegű szám kihagyva: {szam.cim} ({reszlet})")
        self._sorbol_kivesz(szam)

    def tiltott_e(self, yt: str, cim: str) -> bool:
        if yt and yt in self._tiltott_ytok:
            return True
        return bool(self._tiltott_kulcsok) and DalszovegTar.kulcs(cim) in self._tiltott_kulcsok

    def tiltott_beallitas(self, ytok: set[str], cimek: list[str]) -> None:
        kulcsok = (DalszovegTar.kulcs(c) for c in cimek)
        self._tiltott_ytok = frozenset(ytok)
        self._tiltott_kulcsok = frozenset(k for k in kulcsok if k.strip(" |"))
        self._tarolt.clear()

    def most_szolo(self) -> tuple[str, str] | None:
        if not self._szol:
            return None
        if self.spotify_mod:
            return (self._spotify_felirat, "") if self._spotify_felirat else None
        if not self.szamok:
            return None
        szam = self.szamok[self.index]
        return szam.cim, szam.yt

    def tiltottakat_kivesz(self) -> None:
        self._fuggo_kert = [s for s in self._fuggo_kert if not self.tiltott_e(s.yt, s.cim)]
        if self.spotify_mod:
            if self._szol and self.tiltott_e("", self._spotify_felirat):
                self.kovetkezo()
            return
        jelenlegi = self.szamok[self.index] if self.index < len(self.szamok) else None
        tiltottak = [s for s in self.szamok if self.tiltott_e(s.yt, s.cim)]
        for szam in sorted(tiltottak, key=lambda s: s is jelenlegi):
            self._sorbol_kivesz(szam)

    def yt_kivesz(self, yt: str) -> None:
        if not yt:
            return
        self._fuggo_kert = [s for s in self._fuggo_kert if s.yt != yt]
        jelenlegi = self.szamok[self.index] if self.index < len(self.szamok) else None
        talalatok = [s for s in self.szamok if s.yt == yt]
        for szam in sorted(talalatok, key=lambda s: s is jelenlegi):
            self._sorbol_kivesz(szam)
        self._tarolt.clear()

    def _sorbol_kivesz(self, szam: Szam) -> None:
        hely = next(i for i, s in enumerate(self.szamok) if s is szam)
        most_szol = hely == self.index and self._szol
        self.szamok.pop(hely)
        if hely < self.index:
            self.index -= 1
        self.lista_valtozott.emit()
        if not self.szamok:
            self.megallit(elhalkitas=False)
            self.hiba.emit(f"A(z) „{self.forras.nev if self.forras else ''}” forrásban nincs lejátszható szám.")
        elif most_szol:
            self._jatszd(self.index)
        else:
            self.index %= len(self.szamok)

    def _tarol(self) -> None:
        if self.forras is None or self.spotify_mod or not self.szamok:
            return
        sajat = [s for s in self.szamok if not (s.kert or s.keresbol)]
        if not sajat:
            return
        lejatszott = sum(1 for s in self.szamok[:self.index + 1] if not (s.kert or s.keresbol))
        self._tarolt[(self.forras.tipus, self.forras.cim)] = (sajat, lejatszott % len(sajat), time.monotonic())

    def _visszatolt(self, forras: ZeneForras) -> bool:
        tarolt = self._tarolt.pop((forras.tipus, forras.cim), None)
        if tarolt is None or time.monotonic() - tarolt[2] > LISTA_MEGORZES_MP:
            return False
        szamok, index, _ = tarolt
        szamok = [s for s in szamok[index:] + szamok[:index] if self._szuro_ok(s) is None]
        if not szamok:
            return False
        if self.kiegyenlito:
            for s in szamok:
                self.kiegyenlito.kell(s.helyi)
        self.szamok = self._fuggo_kert + szamok
        self._fuggo_kert = []
        self.index = 0
        self.lista_valtozott.emit()
        self._elore_letolt()
        return True

    def mappa_frissult(self, mappa: str) -> None:
        self._tarolt.pop(("mappa", mappa), None)
        forras = self.forras
        if forras is not None and forras.tipus == "mappa" and forras.cim == mappa \
                and not self._szol and not self._betoltes_alatt:
            self.betoltes()

    def forras_beallitas(self, forras: ZeneForras | None) -> None:
        if forras == self.forras and (self.szamok or self.spotify_mod or self._betoltes_alatt):
            return
        folyt = self._szol
        if folyt:
            self.megallit(elhalkitas=False)
        self._tarol()
        self.forras = forras
        self._fuggo_kert = [s for s in self.szamok if s.kert] + self._fuggo_kert
        self.szamok = []
        self.index = 0
        self._vegere_ert = False
        self._generacio += 1
        self._spotify_kihagyas = 0
        self.lista_valtozott.emit()
        if forras is None or forras.tipus == "spotify":
            return
        if self._visszatolt(forras):
            if folyt:
                self.indit()
            return
        self.betoltes(inditas=folyt)

    def betoltes(self, inditas: bool = False) -> None:
        forras = self.forras
        if forras is None or forras.tipus == "spotify":
            return
        self._betoltes_alatt = True
        self._indit_betoltes_utan = self._indit_betoltes_utan or inditas
        generacio = self._generacio

        def munka() -> tuple[list[Szam], int]:
            if forras.tipus == "mappa":
                szamok = mappa_szamai(Path(forras.cim))
            elif forras.tipus == "fajlok":
                szamok = fajl_lista(forras.cim)
            else:
                szamok = [Szam(s.cim, yt=s.azonosito) for s in youtube.lista(forras.cim)]
            return self._szurt(szamok)

        def kesz(eredmeny: tuple[list[Szam], int]) -> None:
            if generacio != self._generacio:
                return
            szamok, kiszurt = eredmeny
            if kiszurt:
                self.kiszurve.emit(f"A szűrő {kiszurt} számot kihagyott a(z) „{forras.nev}” forrásból")
            self._betoltes_alatt = False
            if self.keveres:
                random.shuffle(szamok)
            self.szamok = [s for s in self.szamok if s.kert] + self._fuggo_kert + szamok
            self._fuggo_kert = []
            self.index = 0
            self.lista_valtozott.emit()
            if not szamok:
                self.hiba.emit(f"A(z) „{forras.nev}” forrásban nincs lejátszható szám.")
                self._indit_betoltes_utan = False
                return
            self._elore_letolt()
            if self.kiegyenlito:
                for s in szamok:
                    self.kiegyenlito.kell(s.helyi)
            if self._indit_betoltes_utan:
                self._indit_betoltes_utan = False
                self.indit()

        def rossz(e: Exception) -> None:
            if generacio != self._generacio:
                return
            self._betoltes_alatt = False
            self._indit_betoltes_utan = False
            self.hiba.emit(f"Nem sikerült betölteni: {forras.nev} ({e})")

        hatter.futtat(munka, kesz, rossz)

    def indit(self) -> None:
        if self.forras is None:
            self.hiba.emit("Nincs kiválasztott zeneforrás.")
            return
        if self.spotify_mod:
            self._spotify_indit()
            return
        if not self.lejatszo.aktiv_zonak:
            self.hiba.emit("Egyik hangzónában sincs bekapcsolva a zene (Beállítások → Hangzónák).")
            return
        if not self.szamok:
            if not self._betoltes_alatt:
                self.betoltes(inditas=True)
            else:
                self._indit_betoltes_utan = True
            return
        self._szol = True
        self.allapot_valtozott.emit(True)
        if self.lejatszo.playbackState() == QMediaPlayer.PlaybackState.PausedState:
            self._beuszas()
            self.lejatszo.play()
            return
        self._jatszd(self.index)

    def _lista_vegen(self) -> bool:
        return self.kovetkezo_lista and not self.spotify_mod and self.index + 1 >= len(self.szamok)

    def haladas(self) -> tuple[int, int, bool] | None:
        if self.spotify_mod or not self.szamok:
            return None
        hossz = self.lejatszo.duration()
        if hossz <= 0:
            return None
        fut = self._szol and self.lejatszo.playbackState() == QMediaPlayer.PlaybackState.PlayingState
        return min(max(self.lejatszo.position(), 0), hossz), hossz, fut

    def _jatszd(self, index: int) -> None:
        if not self.szamok:
            return
        if self.kovetkezo_lista and ((self._vegere_ert and index == self.index) or index >= len(self.szamok)):
            self._vegere_ert = False
            QTimer.singleShot(0, self.lista_vege.emit)
            return
        self._vegere_ert = False
        self._kifuto_leallit()
        self.index = index % len(self.szamok)
        szam = self.szamok[self.index]
        volt_kert = szam.kert
        if szam.kert:
            szam.kert = False
            self.kert_szol.emit(szam.yt)
        self._lejatszott_kereseket_kivesz(szam, volt_kert)
        self.most_cim = szam.cim
        self.szam_valtozott.emit(szam.cim, self.forras.nev if self.forras else "")
        if szam.helyi:
            ms = self._kezi_atuszas_ms()
            if ms:
                self._atuszas_indit(ms)
            self._forrast_indit(QUrl.fromLocalFile(str(szam.helyi)), ms or None)
        else:
            self._ideiglenes_takaritas(szam.yt)
            meglevo = youtube.gyorsitott(szam.yt, self._yt_mappa())
            if meglevo:
                szam.helyi = meglevo
                self._forrast_indit(QUrl.fromLocalFile(str(meglevo)))
            else:
                self.lejatszo.stop()
                self._vedelem.indit()
                self._varakozo = (szam, self._generacio)
                self._letolt(szam)
        self._elore_letolt()

    def _letolt(self, szam: Szam) -> None:
        if szam.yt in self._letoltes_alatt:
            return
        self._letoltes_alatt.add(szam.yt)
        korhatar, mappa, kiegyenlito = self.korhatar_tiltas, self._yt_mappa(), self.kiegyenlito

        def munka() -> Path:
            ut = youtube.letoltes(szam.yt, mappa, korhatar)
            if kiegyenlito:
                kiegyenlito.mer_most(ut)
            return ut

        hatter.futtat(munka,
                      lambda ut: self._letoltve(szam, ut),
                      lambda e: self._letoltes_hiba(szam, e))

    def _forrast_indit(self, url: QUrl, beuszas_ms: int | None = None) -> None:
        self._indito_jel += 1
        jel = self._indito_jel
        hatra = self._vedelem.hatra_ms()
        if hatra:
            QTimer.singleShot(hatra, lambda: self._forrast_indit_most(jel, url, beuszas_ms))
        else:
            self._forrast_indit_most(jel, url, beuszas_ms)

    def _forrast_indit_most(self, jel: int, url: QUrl, beuszas_ms: int | None) -> None:
        if jel != self._indito_jel:
            return
        self._animacio.stop()
        self._animacio_vege.clear()
        self._gorbe = ""
        self._erosites = self.kiegyenlito.szorzo(_helyi_ut(url)) if self.kiegyenlito else 1.0
        self.kimenet.setVolume(0.0)
        self.lejatszo.setSource(url)
        eleje = self._csend_ms(_helyi_ut(url))[0]
        if eleje:
            self.lejatszo.setPosition(eleje)
        self.lejatszo.play()
        self._vedelem.indit()
        lejatszo = self.lejatszo
        QTimer.singleShot(VEDELEM_MS + 10, lambda: self._kesleltetett_beuszas(jel, lejatszo, beuszas_ms))

    def _kesleltetett_beuszas(self, jel: int, lejatszo: TobbLejatszo, beuszas_ms: int | None) -> None:
        if jel == self._indito_jel and lejatszo is self.lejatszo and self._szol:
            self._beuszas(beuszas_ms)

    def _yt_mappa(self) -> Path:
        return gyorsitotar_mappa() / ("youtube" if self.gyorsitotar else "youtube-ideiglenes")

    def _letoltott(self, ut: Path) -> bool:
        return ut.parent in (gyorsitotar_mappa() / "youtube", gyorsitotar_mappa() / "youtube-ideiglenes")

    def _ideiglenes_takaritas(self, megtart: str) -> None:
        if self.gyorsitotar:
            return
        mappa = gyorsitotar_mappa() / "youtube-ideiglenes"
        for fajl in mappa.glob("*"):
            if fajl.is_file() and not fajl.name.startswith(megtart):
                with contextlib.suppress(OSError):
                    fajl.unlink()
        for szam in self.szamok:
            if szam.yt and szam.yt != megtart and szam.helyi and szam.helyi.parent == mappa:
                szam.helyi = None

    def _elore_letolt(self) -> None:
        self._csend_elore()
        if self.kiegyenlito and self.szamok:
            for eltolas in range(3, -1, -1):
                self.kiegyenlito.kell(self.szamok[(self.index + eltolas) % len(self.szamok)].helyi, elore=True)
        if not self.gyorsitotar or not self.szamok:
            return
        for eltolas in range(3):
            szam = self.szamok[(self.index + eltolas) % len(self.szamok)]
            if not szam.yt or szam.helyi or szam.yt in self._letoltes_alatt:
                continue
            if len(self._letoltes_alatt) >= 2:
                return
            self._letolt(szam)

    def _var_ra(self, szam: Szam) -> bool:
        if self._varakozo is None or self._varakozo[0].yt != szam.yt:
            return False
        vart, generacio = self._varakozo
        self._varakozo = None
        return (generacio == self._generacio and self._szol and self.index < len(self.szamok)
                and self.szamok[self.index] is vart)

    def _letoltve(self, szam: Szam, ut: Path) -> None:
        self._letoltes_alatt.discard(szam.yt)
        szam.helyi = ut
        if self._var_ra(szam):
            self._forrast_indit(QUrl.fromLocalFile(str(ut)))
        self._elore_letolt()

    def _letoltes_hiba(self, szam: Szam, e: Exception) -> None:
        self._letoltes_alatt.discard(szam.yt)
        if isinstance(e, youtube.Korhataros):
            self._korhatarosat_kivesz(szam)
            return
        if self._var_ra(szam):
            self._lejatszasi_hiba(None, str(e))

    def _korhatarosat_kivesz(self, szam: Szam) -> None:
        self._korhatarosak.add(szam.yt)
        self.kiszurve.emit(f"Korhatáros videó kihagyva: {szam.cim}")
        varta = self._var_ra(szam)
        if szam not in self.szamok:
            return
        hely = self.szamok.index(szam)
        self.szamok.pop(hely)
        if hely < self.index:
            self.index -= 1
        self.lista_valtozott.emit()
        if not self.szamok:
            self.megallit(elhalkitas=False)
            self.hiba.emit(f"A(z) „{self.forras.nev if self.forras else ''}” forrásban nincs lejátszható szám.")
        elif varta:
            self._jatszd(self.index)

    def _beuszas(self, hossz_ms: int | None = None) -> None:
        self._animacio.stop()
        self._animacio_vege.clear()
        cel = self._cel_hangero()
        atuszas_be = hossz_ms is not None
        self._gorbe = "be" if atuszas_be else ""
        self._animacio.setStartValue(0.0)
        self._animacio.setEndValue(1.0 if atuszas_be else float(cel))
        self._animacio.setDuration(max(200, hossz_ms - VEDELEM_MS - 10) if hossz_ms
                                   else int(min(self.elhalkitas_mp, 2.0) * 1000))
        self._animacio.start()

    def _cel_hangero(self) -> float:
        return self.hangero_ertek * (0.25 if self._halkitva else 1.0)

    def erosites_ujra(self) -> None:
        most = _helyi_ut(self.lejatszo.source())
        uj = self.kiegyenlito.szorzo(most) if self.kiegyenlito else 1.0
        if abs(uj - self._erosites) < 0.01:
            return
        self._erosites = uj
        if self._szol and self._animacio.state() != QVariantAnimation.State.Running and not self._vedelem.hatra_ms():
            self.kimenet.setVolume(_kimeneti_szint(self._cel_hangero(), uj))

    def mert_jott(self, ut_szoveg: str) -> None:
        if self.kiegyenlito is None or not self._szol or self.spotify_mod:
            return
        most = _helyi_ut(self.lejatszo.source())
        if most is None or str(most) != ut_szoveg or self.lejatszo.position() > KESO_MERES_MS:
            return
        regi, uj = self._erosites, self.kiegyenlito.szorzo(most)
        if abs(uj - regi) < 0.01:
            return
        self._erosites = uj
        if self._animacio.state() == QVariantAnimation.State.Running or self._vedelem.hatra_ms():
            return
        cel = self._cel_hangero()
        honnan = min(100.0, cel * (regi / uj) ** 0.5)
        self._gorbe = ""
        self._animacio.setStartValue(float(honnan))
        self._animacio.setEndValue(float(cel))
        self._animacio.setDuration(1200)
        self._animacio.start()

    def _animacio_kesz(self) -> None:
        teendok, self._animacio_vege = self._animacio_vege, []
        for teendo in teendok:
            teendo()

    def megallit(self, elhalkitas: bool = True, kovetkezore: bool = True, gyors: bool = False) -> None:
        self._zona_folytat = False
        self._indit_betoltes_utan = False
        if not self._szol:
            return
        self._szol = False
        self.allapot_valtozott.emit(False)
        halkul = elhalkitas or gyors
        ms = int((CSENGO_ELHALKITAS_MP if gyors else self.elhalkitas_mp) * 1000)
        if halkul and not self.spotify_mod:
            self._kifuto_halkit(ms)
        else:
            self._kifuto_leallit()
        if self.spotify_mod:
            self._spotify_figyelo.stop()
            self._spotify_megallit(elhalkitas)
            return

        def vege() -> None:
            if self._szol:
                return
            if kovetkezore and self.szamok:
                self.lejatszo.stop()
                self._vedelem.indit()
                if self._lista_vegen():
                    self._vegere_ert = True
                else:
                    self.index = (self.index + 1) % len(self.szamok)
            else:
                self.lejatszo.pause()

        self._indito_jel += 1
        if (halkul and self.lejatszo.playbackState() == QMediaPlayer.PlaybackState.PlayingState
                and not self._vedelem.hatra_ms()):
            self._animacio.stop()
            self._gorbe = "ki"
            self._fo_alap = self.kimenet.volume()
            self._animacio.setStartValue(0.0)
            self._animacio.setEndValue(1.0)
            self._animacio.setDuration(ms)
            self._animacio_vege = [vege]
            self._animacio.start()
        else:
            self._animacio.stop()
            vege()

    def valt(self) -> None:
        if self._szol:
            self.megallit(kovetkezore=False)
        else:
            self.indit()

    def kovetkezo(self) -> None:
        if self.spotify_mod:
            self._spotify_hivas(lambda s: s.kovetkezo())
            QTimer.singleShot(1200, self._spotify_frissit)
            return
        if self.szamok:
            self._szol = True
            self.allapot_valtozott.emit(True)
            self._jatszd(self.index + 1)

    def elozo(self) -> None:
        if self.spotify_mod:
            self._spotify_hivas(lambda s: s.elozo())
            QTimer.singleShot(1200, self._spotify_frissit)
            return
        if self.szamok:
            self._szol = True
            self.allapot_valtozott.emit(True)
            self._jatszd(self.index - 1)

    def beszur(self, szam: Szam) -> bool:
        if self.spotify_mod or self.forras is None:
            return False
        szam.kert = True
        szam.keresbol = True
        if not self.szamok:
            self._fuggo_kert.append(szam)
            return True
        megallitva = not self._szol and self.lejatszo.playbackState() == QMediaPlayer.PlaybackState.StoppedState
        hely = self.index if megallitva else self.index + 1
        while hely < len(self.szamok) and self.szamok[hely].kert:
            hely += 1
        self.szamok.insert(hely, szam)
        self.lista_valtozott.emit()
        self._elore_letolt()
        return True

    def _lejatszott_kereseket_kivesz(self, most: Szam, volt_kert: bool = False) -> None:
        if not any(s.keresbol and not s.kert and s is not most for s in self.szamok):
            if volt_kert:
                self.lista_valtozott.emit()
            return
        self.szamok = [s for s in self.szamok if s is most or not (s.keresbol and not s.kert)]
        self.index = next(i for i, s in enumerate(self.szamok) if s is most)
        self.lista_valtozott.emit()

    def kert_mentesre(self) -> list[Szam]:
        if self.spotify_mod or not self.szamok:
            return [s for s in self._fuggo_kert if s.kert]
        return [s for _, s in self.kert_sor()] + [s for s in self._fuggo_kert if s.kert]

    def kert_visszatolt(self, szamok: list[Szam]) -> None:
        for s in szamok:
            s.kert = s.keresbol = True
        self._fuggo_kert.extend(szamok)

    def kert_sor(self) -> list[tuple[int, Szam]]:
        if self.spotify_mod or not self.szamok:
            return []
        hossz = len(self.szamok)
        sorrend = ((self.index + i) % hossz for i in range(hossz))
        return [(i, self.szamok[i]) for i in sorrend if self.szamok[i].kert]

    def kert_rendez(self, pontok: dict[str, int]) -> None:
        if self.spotify_mod:
            return
        elindult = self._szol or self.lejatszo.playbackState() != QMediaPlayer.PlaybackState.StoppedState
        helyek = [i for i, s in self.kert_sor() if not (elindult and i == self.index)]
        valtozott = False
        for i in helyek:
            s = self.szamok[i]
            uj = int(pontok.get(s.yt, 0)) if s.yt else 0
            valtozott = valtozott or uj != s.szavazat
            s.szavazat = uj
        regi = [self.szamok[i] for i in helyek]
        uj_sor = sorted(regi, key=lambda s: -s.szavazat)
        if any(a is not b for a, b in zip(regi, uj_sor, strict=True)):
            for i, s in zip(helyek, uj_sor, strict=True):
                self.szamok[i] = s
            self._elore_letolt()
            valtozott = True
        if valtozott:
            self.lista_valtozott.emit()

    def alap_lista(self) -> list[tuple[int, Szam]]:
        if self.spotify_mod:
            return []
        return [(i, s) for i, s in enumerate(self.szamok) if not (s.kert or s.keresbol)]

    def alap_pozicio(self) -> int | None:
        if self.spotify_mod or not self.szamok:
            return None
        hossz = len(self.szamok)
        for lepes in range(hossz):
            szam = self.szamok[(self.index - lepes) % hossz]
            if not (szam.kert or szam.keresbol):
                return (self.index - lepes) % hossz
        return None

    def most_kert(self) -> bool:
        return (self._szol and not self.spotify_mod and 0 <= self.index < len(self.szamok)
                and self.szamok[self.index].keresbol)

    def kovetkezok(self, darab: int = 5) -> list[tuple[int, str]]:
        if self.spotify_mod or not self.szamok:
            return []
        hossz = len(self.szamok)
        return [((self.index + i) % hossz, self.szamok[(self.index + i) % hossz].cim)
                for i in range(1, min(darab, hossz - 1) + 1)]

    def ugras(self, index: int) -> None:
        if self.szamok:
            self._szol = True
            self.allapot_valtozott.emit(True)
            self._jatszd(index)

    def hangero(self, szazalek: int) -> None:
        self.hangero_ertek = szazalek
        if self.spotify_mod:
            if self._szol:
                self._spotify_hivas(lambda s: s.hangero(round(self._cel_hangero())))
            return
        if self._animacio.state() != QVariantAnimation.State.Running and not self._vedelem.hatra_ms():
            self.kimenet.setVolume(_kimeneti_szint(self._cel_hangero(), self._erosites))

    def halkit(self, halkitva: bool) -> None:
        if self._halkitva == halkitva:
            return
        self._halkitva = halkitva
        if halkitva:
            self._kifuto_halkit(600)
        if not self._szol:
            return
        if self.spotify_mod:
            self._spotify_hivas(lambda s: s.hangero(round(self._cel_hangero())))
            return
        if self._vedelem.hatra_ms():
            return
        self._animacio.stop()
        self._animacio_vege.clear()
        self._gorbe = ""
        self._animacio.setStartValue(float(self.hangero_ertek * (1.0 if halkitva else 0.25)))
        self._animacio.setEndValue(float(self._cel_hangero()))
        self._animacio.setDuration(600)
        self._animacio.start()

    def _statusz(self, statusz: QMediaPlayer.MediaStatus) -> None:
        if not self._fo_jelzes():
            return
        if statusz in (QMediaPlayer.MediaStatus.EndOfMedia, QMediaPlayer.MediaStatus.InvalidMedia):
            self._vedelem.indit()
        if statusz == QMediaPlayer.MediaStatus.EndOfMedia and self._szol:
            self._hibasorozat = 0
            self._jatszd(self.index + 1)
        elif statusz == QMediaPlayer.MediaStatus.BufferedMedia:
            self._hibasorozat = 0

    def _lejatszas_allapot(self, allapot: QMediaPlayer.PlaybackState) -> None:
        if not self._fo_jelzes():
            return
        if allapot == QMediaPlayer.PlaybackState.PlayingState:
            self._hibasorozat = 0

    def _lejatszasi_hiba(self, _hiba, szoveg: str) -> None:
        if not self._fo_jelzes():
            return
        naplo.warning("Lejátszási hiba (%s): %s", self.most_cim, szoveg)
        self._vedelem.indit()
        if not self._szol or not self.szamok:
            return
        self._hibasorozat += 1
        if self._hibasorozat >= min(len(self.szamok), 5):
            self._hibasorozat = 0
            self.megallit(elhalkitas=False)
            self.hiba.emit(f"A zene nem játszható le: {szoveg}")
            return
        hibas = self.szamok[self.index]
        if hibas.yt and hibas.helyi:
            if self._letoltott(hibas.helyi):
                with contextlib.suppress(OSError):
                    hibas.helyi.unlink()
            hibas.helyi = None
        QTimer.singleShot(800, lambda: self._szol and self._jatszd(self.index + 1))

    def _spotify_hivas(self, muvelet, siker=None) -> None:
        if self.spotify is None or not self.spotify.bejelentkezve:
            self.hiba.emit("A Spotify nincs összekapcsolva (Zene → Spotify).")
            return
        spotify = self.spotify
        hatter.futtat(lambda: muvelet(spotify), siker,
                      lambda e: self.hiba.emit(str(e) if isinstance(e, SpotifyHiba) else f"Spotify-hiba: {e}"))

    def _spotify_indit(self) -> None:
        uri = spotify_uri(self.forras.cim) if self.forras else None
        if not uri:
            self.hiba.emit("Érvénytelen Spotify-link.")
            return
        self._szol = True
        self.allapot_valtozott.emit(True)
        eszkoz, keveres, hangero = self.spotify_eszkoz, self.keveres, round(self._cel_hangero())
        self._spotify_hivas(lambda s: s.lejatszas(uri, eszkoz, keveres, hangero),
                            lambda _: QTimer.singleShot(1000, self._spotify_frissit))
        self._spotify_figyelo.start()

    def _spotify_megallit(self, elhalkitas: bool) -> None:
        honnan, mp, vissza = round(self._cel_hangero()), self.elhalkitas_mp, self.hangero_ertek

        def muvelet(s: Spotify) -> None:
            if elhalkitas:
                with contextlib.suppress(SpotifyHiba):
                    s.elhalkit(honnan, mp)
            s.szunet()
            with contextlib.suppress(SpotifyHiba):
                s.hangero(vissza)

        self._spotify_hivas(muvelet)

    def _spotify_frissit(self) -> None:
        if not self.spotify_mod or self.spotify is None or not self.spotify.bejelentkezve:
            return

        def kesz(adat: dict | None) -> None:
            if adat and adat["cim"] != self.most_cim:
                if self._spotify_szurt(adat):
                    return
                self.most_cim = adat["cim"]
                self._spotify_felirat = f"{adat['eloado']} - {adat['cim']}" if adat["eloado"] else adat["cim"]
                felirat = f"{adat['eloado']} – {adat['cim']}" if adat["eloado"] else adat["cim"]
                self.szam_valtozott.emit(felirat, self.forras.nev if self.forras else "Spotify")
                if self.szoveg_or is not None:
                    self._spotify_szoveg(adat)

        spotify = self.spotify
        hatter.futtat(spotify.most_szol, kesz)

    def _spotify_szurt(self, adat: dict) -> bool:
        ok = self.szuro.talalat(adat["cim"], adat["eloado"]) if self.szuro else None
        if ok is None and self.szuro and self.szuro.alap and adat.get("explicit"):
            ok = "explicit jelölés"
        if ok is None and self.tiltott_e("", f"{adat['eloado']} - {adat['cim']}" if adat["eloado"] else adat["cim"]):
            ok = "letiltott szám"
        if ok is None:
            self._spotify_kihagyas = 0
            return False
        return self._spotify_atugrik(adat, ok)

    def _spotify_szoveg(self, adat: dict) -> None:
        szoveg_or = self.szoveg_or
        if szoveg_or is None:
            return
        felirat = f"{adat['eloado']} - {adat['cim']}" if adat["eloado"] else adat["cim"]

        def kesz(eredmeny) -> None:
            if self.spotify_mod and self.most_cim == adat["cim"] and szoveg_or.tragar(eredmeny):
                self._spotify_atugrik(adat, "trágár szöveg")

        szoveg_or.spotify_vizsgal(felirat, kesz)

    def _spotify_atugrik(self, adat: dict, ok: str) -> bool:
        self._spotify_kihagyas += 1
        self.kiszurve.emit(f"Spotify-szám átugorva ({ok}): {adat['cim']}")
        if self._spotify_kihagyas > SPOTIFY_MAX_KIHAGYAS:
            self._spotify_kihagyas = 0
            self.megallit(elhalkitas=False)
            self.hiba.emit("A Spotify-listában egymás után túl sok szám akadt fenn a szűrőn, a zene leállt.")
            return True
        self.most_cim = adat["cim"]
        self._spotify_hivas(lambda s: s.kovetkezo())
        QTimer.singleShot(1500, self._spotify_frissit)
        return True

    def allj(self) -> None:
        self._zona_folytat = False
        self._generacio += 1
        self._animacio.stop()
        self._kifuto_leallit()
        self._indito_jel += 1
        self.lejatszo.stop()
        self._vedelem.indit()
        self._spotify_figyelo.stop()
