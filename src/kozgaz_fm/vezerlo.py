__lazy_modules__ = [
    "contextlib",
    "json",
    "logging",
    "secrets",
    "shutil",
    "collections",
    "dataclasses",
    "datetime",
    "pathlib",
    "PySide6.QtCore",
    "kozgaz_fm",
    "kozgaz_fm.atuszas",
    "kozgaz_fm.beallitasok",
    "kozgaz_fm.bemondo",
    "kozgaz_fm.ertesites",
    "kozgaz_fm.frissito",
    "kozgaz_fm.hang",
    "kozgaz_fm.hangossag",
    "kozgaz_fm.kimenetek",
    "kozgaz_fm.orarend",
    "kozgaz_fm.spotify",
    "kozgaz_fm.statisztika",
    "kozgaz_fm.dalszoveg",
    "kozgaz_fm.dalszoveg_or",
    "kozgaz_fm.szuro",
    "kozgaz_fm.tartalek",
    "kozgaz_fm.utvonalak",
    "kozgaz_fm.webpanel",
    "kozgaz_fm.youtube",
    "kozgaz_fm.zenekeres",
    "kozgaz_fm.zenekeres_szerver",
    "kozgaz_fm.zene_szinkron",
]

import contextlib
import json
import logging
import secrets
import shutil
from collections import deque
from dataclasses import dataclass, fields, replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtMultimedia import QMediaDevices

from kozgaz_fm import __version__, dalszoveg, hatter, kert_mentes, sajat_hangok, youtube
from kozgaz_fm.atuszas import CsendTar
from kozgaz_fm.beallitasok import (
    Beallitasok,
    Bemondas,
    Musorblokk,
    Rendkivuli,
    TiltottSzam,
    TiltottTelefon,
    ZeneForras,
)
from kozgaz_fm.bemondo import Bemondo
from kozgaz_fm.dalszoveg import DalszovegHiba, DalszovegTar, Eredmeny
from kozgaz_fm.dalszoveg_or import DalszovegOr
from kozgaz_fm.ertesites import Ertesito, kimaradt_csengetesek, reggeli_jelentes
from kozgaz_fm.frissito import Frissito
from kozgaz_fm.hang import CsengoLejatszo, Szam, ZeneLejatszo, eszkoz_azonosito
from kozgaz_fm.hangossag import Kiegyenlito
from kozgaz_fm.kimenetek import ZonaKimenet, kimeneti_eszkoz
from kozgaz_fm.orarend import (
    CSENGOK,
    Esemeny,
    Tipus,
    csendes_idoszakok,
    musorblokk,
    napi_esemenyek,
    napi_rend,
    szunet_nev,
    zene_szunet,
)
from kozgaz_fm.spotify import Spotify
from kozgaz_fm.statisztika import Statisztika
from kozgaz_fm.szuro import Ertekeles, Szuro, ertekel
from kozgaz_fm.tartalek import Tartalek
from kozgaz_fm.utvonalak import adat_mappa, eletjel_fajl, gyorsitotar_mappa, naplo_fajl
from kozgaz_fm.webpanel import WebPanel
from kozgaz_fm.zene_szinkron import FORRAS_NEV, ZeneSzinkron
from kozgaz_fm.zenekeres import (
    TELEFON_TILTAS_NAP,
    UZEMSZUNET,
    Keres,
    Keresek,
    KeresHiba,
    allapot_betolt,
    allapot_ment,
    ip_kulcs,
    keres_szotar,
    keres_szotarbol,
    telefon_kulcs,
    youtube_cel,
)
from kozgaz_fm.zenekeres_szerver import ZenekeresSzerver

naplo = logging.getLogger(__name__)

HANG_MEZOK: dict[str, str] = {f.name: str(f.default) for f in fields(Beallitasok) if f.name.startswith("hang_")}


ORA_VISSZALEPES = timedelta(seconds=60)
KESOI_CSENGETES = timedelta(seconds=60)
MAX_NAPLO = 5 * 1024 * 1024


@dataclass
class _Feladat:
    tipus: str
    ertek: str = ""
    ismetles: bool = False
    tartalek: str = ""
    hangero: int | None = None
    cel: str = "csengo"


class Vezerlo(QObject):
    frissult = Signal()
    naplo_bejegyzes = Signal(str)
    uzenet = Signal(str, str)
    riasztas_valtozott = Signal(bool)
    hangok_valtoztak = Signal()
    keresek_valtoztak = Signal()

    def __init__(self, beallitasok: Beallitasok, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.b = beallitasok
        self.csengo = CsengoLejatszo(self)
        self.proba = CsengoLejatszo(self)
        self.zene = ZeneLejatszo(self)
        self.kiegyenlito = Kiegyenlito(self)
        self.zene.kiegyenlito = self.kiegyenlito
        self.zene.csend_tar = CsendTar()
        self.kiegyenlito.mert.connect(self.zene.mert_jott)
        self.bemondo = Bemondo(self)
        self.stat = self._statisztika_nyit()
        self.ertesito = Ertesito(lambda: self.b, self.log)
        self._reggeli_nap: date | None = None
        self._eszkoz_tar: set[str] | None = None
        self._media = QMediaDevices(self)
        self._media.audioOutputsChanged.connect(self._eszkozok_valtoztak)
        self._kovetkezo_kert = False
        self.spotify: Spotify | None = None
        self.naplo: deque[str] = deque(maxlen=1000)
        self.riasztas = False
        self.keresek = Keresek()
        self.szuro = Szuro()
        self.dalszoveg_tar = DalszovegTar(gyorsitotar_mappa() / "dalszoveg.json")
        self.dalszoveg_or = DalszovegOr(self.zene, self.dalszoveg_tar, self)
        self.zene.szoveg_or = self.dalszoveg_or
        self._tiltas_frissit()
        self.musor_blokk: Musorblokk | None = None
        self._musor_kezi = False
        self._kihagyott: Esemeny | None = None
        self._esemenyek: list[Esemeny] = []
        self._nap: date | None = None
        self._utolso: datetime | None = None
        self._kert_nap: date | None = None
        self._auto_zene = False
        self._leallitott_szunet: tuple[date, int] | None = None
        self._auto_riado = False
        self._szolo: _Feladat | None = None
        self._sor: deque[_Feladat] = deque()
        self.csengo.kesz.connect(self._kovetkezo_feladat)
        self.csengo.hibas.connect(self._csengo_hiba)
        self.bemondo.kesz.connect(self._kovetkezo_feladat)
        self.bemondo.hangfajl_kesz.connect(self._bemondas_hangfajl)
        self.zene.hiba.connect(self._zenehiba)
        self.zene.szam_valtozott.connect(lambda cim, forras: self.log(f"Zene: {cim} ({forras})"))
        self.zene.szam_valtozott.connect(self._szam_stat)
        self.zene.allapot_valtozott.connect(lambda _: self.frissult.emit())
        self.zene.allapot_valtozott.connect(self._zene_allapot_stat)
        self.zene.kert_szol.connect(self._kert_szol)
        self.zene.lista_vege.connect(self._lista_vege)
        self.zene.kiszurve.connect(self.log)
        self._ora = QTimer(self)
        self._ora.setInterval(250)
        self._ora.timeout.connect(self._tick)
        self._mento = QTimer(self)
        self._mento.setSingleShot(True)
        self._mento.setInterval(600)
        self._mento.timeout.connect(self.mentes)
        self.frissito = Frissito(self, self)
        self.tartalek = Tartalek(beallitasok, self)
        self.tartalek.valtozott.connect(self.frissult.emit)
        self.tartalek.atvetel.connect(self._atvetel)
        self.tartalek.visszaadas.connect(self._visszaadas)
        self.tartalek.atvetel.connect(lambda: self.ertesito.kuld(
            "tartalek", "A tartalékgép átvette a csengetést", "A fő gép nem válaszol, ez a gép csenget helyette.",
            "hiba", ismetles_mp=60))
        self.tartalek.visszaadas.connect(lambda: self.ertesito.kuld(
            "tartalek", "A fő gép újra működik", "A tartalékgép visszaadta a csengetést a fő gépnek.", "info",
            ismetles_mp=60))
        self.tartalek.szinkronizalt.connect(self._szinkronizalt)
        self._web_indult = False
        self.web = WebPanel(self)
        self.keres_szerver = ZenekeresSzerver(self, self)
        self._keres_mento = QTimer(self)
        self._keres_mento.setSingleShot(True)
        self._keres_mento.setInterval(2000)
        self._keres_mento.timeout.connect(self.keresek_ment)
        self._keres_mentve = ""
        self.keresek_betolt()
        for jel in (self.keresek_valtoztak, self.zene.lista_valtozott, self.keres_szerver.valtozott):
            jel.connect(self._keresek_ment_kesobb)
        self.zene_szinkron = ZeneSzinkron(self, self)
        self.beallitasok_alkalmazasa()

    def indit(self) -> None:
        self.log(f"Közgáz FM {__version__} elindult")
        self.ertesito.kuld("indulas", "A Közgáz FM elindult", f"Verzió: {__version__}. Ha nem te indítottad "
                           "újra, lehet, hogy összeomlott vagy áramszünet volt.", "info", ismetles_mp=60)
        QTimer.singleShot(20000, self._kimenet_ellenoriz)
        self._leallas_alatt_kimaradt()
        self._eletjel = QTimer(self)
        self._eletjel.setInterval(60000)
        self._eletjel.timeout.connect(self._eletjel_ir)
        self._eletjel.start()
        self._eletjel_ir()
        self._ora.start()
        self.frissito.indit()
        self._web_indult = True
        self.web.alkalmaz()
        self.tartalek.alkalmaz()
        QTimer.singleShot(1500, self._szinkron)

    def leallit(self) -> None:
        if self._mento.isActive():
            self.mentes()
        self.keresek_ment()
        self._ora.stop()
        self.tartalek.leallit()
        self.web.leallit()
        self.kiegyenlito.leallit()
        self.zene.allj()
        if self.stat:
            self.stat.bezar()
        self.csengo.megallit()
        self.proba.megallit()
        self.bemondo.megallit()

    @staticmethod
    def _statisztika_nyit() -> Statisztika | None:
        try:
            stat = Statisztika()
            stat.takarit()
            return stat
        except Exception as e:
            naplo.warning("A statisztika nem nyitható meg: %s", e)
            return None

    def _zene_allapot_stat(self, szol: bool) -> None:
        if self.stat is None:
            return
        if not szol:
            self.stat.szam_vege()
        else:
            QTimer.singleShot(1500, self._folytatas_stat)

    def _folytatas_stat(self) -> None:
        if self.stat and self.zene.szol and not self.stat.nyitott and self.zene.most_cim:
            forras = self.zene.forras.nev if self.zene.forras else ""
            self.stat.szam_kezd(self.zene.most_cim, forras)

    def _szam_stat(self, cim: str, forras: str) -> None:
        kert, self._kovetkezo_kert = self._kovetkezo_kert, False
        if self.stat:
            self.stat.szam_kezd(cim, forras, kert)

    def log(self, szoveg: str) -> None:
        sor = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {szoveg}"
        self.naplo.append(sor)
        naplo.info(szoveg)
        try:
            ut = naplo_fajl()
            if ut.exists() and ut.stat().st_size > MAX_NAPLO:
                ut.replace(ut.with_name(f"{ut.name}.1"))
            with ut.open("a", encoding="utf-8") as f:
                f.write(sor + "\n")
        except OSError:
            pass
        self.naplo_bejegyzes.emit(sor)

    def _jelez(self, szoveg: str, szint: str = "info", ertesit: bool = True) -> None:
        self.log(szoveg if szint == "info" else f"HIBA: {szoveg}")
        self.uzenet.emit(szoveg, szint)
        if szint == "hiba" and ertesit:
            self.ertesito.kuld("hiba", "Hiba a csengetőn", szoveg, "figy")

    def _tiltas(self, szoveg: str) -> None:
        self.log(szoveg)
        self.uzenet.emit(szoveg, "hiba")

    def _zenehiba(self, szoveg: str) -> None:
        self._jelez(szoveg, "hiba", ertesit=False)
        self.ertesito.kuld("hiba", "Zenehiba", szoveg, "figy", kulcs_szoveg="zenehiba")

    def _eletjel_ir(self) -> None:
        with contextlib.suppress(OSError):
            eletjel_fajl().write_text(datetime.now().isoformat(timespec="seconds"), encoding="utf-8")

    def _leallas_alatt_kimaradt(self) -> None:
        try:
            utolso = datetime.fromisoformat(eletjel_fajl().read_text(encoding="utf-8").strip())
        except (OSError, ValueError):
            return
        most = datetime.now()
        if most - utolso > timedelta(minutes=2):
            self._kimaradtak(utolso, most)

    def zona_kimenetek(self) -> list[ZonaKimenet]:
        if not self.b.zonak:
            return [ZonaKimenet("Alapértelmezett", self.b.kimenet)]
        return [ZonaKimenet(z.nev or f"{i}. zóna", z.kimenet, z.csengo, z.zene, z.bemondas,
                            max(0, min(100, z.hangero)) / 100) for i, z in enumerate(self.b.zonak, 1)]

    def _bemondas_hangfajl(self, ut: str) -> None:
        if not self.csengo.lejatszas(Path(ut), self.b.csengo_hangero, cel="bemondas"):
            self._kovetkezo_feladat()

    def kimenet_nev(self) -> str | None:
        kimenetek = QMediaDevices.audioOutputs()
        if not kimenetek:
            return None
        if self.b.zonak:
            return None if self.hianyzo_zonak() else ", ".join(
                f"{z.nev}: {kimeneti_eszkoz(z.kimenet).description()}" for z in self.b.zonak)
        if self.b.kimenet:
            return next((e.description() for e in kimenetek if eszkoz_azonosito(e) == self.b.kimenet), None)
        return QMediaDevices.defaultAudioOutput().description() or kimenetek[0].description()

    def _kimenet_ellenoriz(self) -> None:
        if self.kimenet_nev() is not None:
            return
        if not QMediaDevices.audioOutputs():
            szoveg = "A gépen nincs elérhető hangkimenet, a csengő nem fog szólni. Ellenőrizd a hangkártyát, " \
                     "a HDMI- vagy USB-kábelt."
        elif self.b.zonak:
            szoveg = f"Nem érhető el ezeknek a zónáknak a hangkimenete: {', '.join(self.hianyzo_zonak())}. " \
                     "Ott az alapértelmezett kimenet szól; ellenőrizd a kábeleket és az erősítőket."
        else:
            szoveg = "A beállított hangkimenet nem érhető el (pl. kihúzták a kábelt), a csengő az alapértelmezett " \
                     "kimeneten szól. Ellenőrizd az erősítő bekötését."
        self.log(f"HIBA: {szoveg}")
        self.ertesito.kuld("hangkimenet", "Hangkimenet-gond", szoveg, "hiba")

    def _reggeli_onteszt(self, most: datetime) -> None:
        if self._reggeli_nap == most.date() or self.tartalek.passziv or not self.ertesito.bekapcsolt("reggel"):
            return
        try:
            ido_ = datetime.combine(most.date(), time.fromisoformat(self.b.ertesites_reggel_ido))
        except ValueError:
            return
        if most < ido_ or most - ido_ > timedelta(hours=3):
            return
        self._reggeli_nap = most.date()
        rend = napi_rend(self.b, most.date())
        if rend is None:
            return
        csengok = [e for e in self._esemenyek if e.tipus in CSENGOK]
        forras = self.aktiv_forras()
        tegnap = self.stat.osszegzes(most.date() - timedelta(days=1), most.date() - timedelta(days=1)) \
            if self.stat else None
        hatar = f"{most - timedelta(hours=24):%Y-%m-%d %H:%M:%S}"
        hibak = sum(1 for sor in self.naplo if sor[:19] >= hatar and "HIBA:" in sor)
        try:
            szabad = shutil.disk_usage(adat_mappa()).free / 1e9
        except OSError:
            szabad = None
        cim, uzenet, szint = reggeli_jelentes(
            nap=most.date(), rend=rend.nev, elso=min((e.ido for e in csengok), default=None),
            csengetesek=len(csengok), kimenet=self.kimenet_nev(), forras=forras.nev if forras else None,
            szamok=len(self.zene.szamok), tegnap=tegnap, hibak=hibak,
            uj_verzio=self.frissito.kiadas.verzio if self.frissito.kiadas else None, szabad_gb=szabad)
        self.log(f"Reggeli önteszt: {cim}")
        self.ertesito.kuld("reggel", cim, uzenet, szint, ismetles_mp=0)

    def beallitasok_alkalmazasa(self) -> None:
        b = self.b
        zonak = self.zona_kimenetek()
        self.csengo.zonak(zonak)
        self.proba.zonak(zonak)
        self.zene.zonak(zonak)
        self.bemondo.zona_mod = bool(b.zonak)
        self.zene.keveres = b.keveres
        self.zene.kovetkezo_lista = self.kovetkezo_forras() is not None
        self.zene.gyorsitotar = b.youtube_gyorsitotar
        self.zene.elhalkitas_mp = b.elhalkitas
        self.zene.atusztatas_mp = b.atusztatas
        self.zene.atusztatas_be = b.atusztatas_be
        self.zene.hangero(b.zene_hangero)
        self.zene.spotify_eszkoz = b.spotify_eszkoz
        self.kiegyenlito.bekapcsolva = b.hangero_kiegyenlites
        self.zene.erosites_ujra()
        for szam in self.zene.szamok:
            self.kiegyenlito.kell(szam.helyi)
        self.bemondo.beallit(b.tts_hang, b.csengo_hangero)
        if b.spotify_client_id and (self.spotify is None or self.spotify.client_id != b.spotify_client_id.strip()):
            self.spotify = Spotify(b.spotify_client_id, adat_mappa() / "spotify_token.json")
        elif not b.spotify_client_id:
            self.spotify = None
        self.zene.spotify = self.spotify
        if self.szuro.kulcs != (tuple(s.strip() for s in b.szuro_szavak if s.strip()), b.szuro_alap):
            self.szuro = Szuro(b.szuro_szavak, b.szuro_alap)
        self.zene.szuro_beallitas(self.szuro, b.szuro_korhataros)
        self.dalszoveg_or.beallit(b.szuro_dalszoveg, b.szuro_erzekenyseg)
        self._tiltas_frissit()
        self.zene.forras_beallitas(self.jelenlegi_forras())
        if self._web_indult:
            self.web.alkalmaz()
            self.tartalek.alkalmaz()
        self._nap = None
        self.frissult.emit()

    def _tartalek(self, hang: str) -> str:
        for mezo, alap in HANG_MEZOK.items():
            if getattr(self.b, mezo) == hang:
                return alap
        return HANG_MEZOK["hang_becsengo"]

    def sajat_hang_hozzaadas(self, forras: Path, nev: str | None = None) -> sajat_hangok.SajatHang:
        hang = sajat_hangok.hozzaad(forras, nev)
        self.log(f"Saját hang hozzáadva: {hang.nev}")
        self.hangok_valtoztak.emit()
        return hang

    def _csengo_elenged(self, ertek: str) -> None:
        self.proba.elenged()
        if not self.csengo.szol:
            self.csengo.elenged()
            return
        if sajat_hangok.ut(ertek) in self.csengo.lejatszo.forrasok():
            raise sajat_hangok.SajatHangHiba("Ez a hang most szól. Várd meg, amíg elhallgat, és próbáld újra.")

    def hang_proba(self, ertek: str) -> bool:
        if self.proba.szol:
            self.proba.megallit()
            return True
        if self.riasztas or self.csengo.szol:
            self._tiltas("Csengetés vagy riasztás közben nincs meghallgatás.")
            return True
        return self.proba.lejatszas(ertek, self.b.csengo_hangero, cel="elso")

    def zona_proba(self, index: int) -> bool:
        if self.riasztas or self.csengo.szol:
            self._tiltas("Csengetés vagy riasztás közben nincs próbahang.")
            return False
        self.proba.zonak(self.zona_kimenetek())
        return self.proba.lejatszas(self.b.hang_gong, self.b.csengo_hangero, cel=f"zona:{index}")

    def hianyzo_zonak(self) -> list[str]:
        if self._eszkoz_tar is None:
            self._eszkoz_tar = {eszkoz_azonosito(e) for e in QMediaDevices.audioOutputs()}
        return [z.nev or "névtelen" for z in self.b.zonak if z.kimenet and z.kimenet not in self._eszkoz_tar]

    def _eszkozok_valtoztak(self) -> None:
        self._eszkoz_tar = None
        self._kimenet_ellenoriz()

    def sajat_hang_atnevezes(self, ertek: str, nev: str) -> sajat_hangok.SajatHang:
        self._csengo_elenged(ertek)
        hang = sajat_hangok.atnevez(ertek, nev)
        for mezo in HANG_MEZOK:
            if getattr(self.b, mezo) == ertek:
                setattr(self.b, mezo, hang.ertek)
        self.mentes()
        self.hangok_valtoztak.emit()
        return hang

    def sajat_hang_hasznalat(self, ertek: str) -> list[str]:
        return [mezo for mezo in HANG_MEZOK if getattr(self.b, mezo) == ertek]

    def sajat_hang_torles(self, ertek: str) -> None:
        self._csengo_elenged(ertek)
        sajat_hangok.torol(ertek)
        for mezo in self.sajat_hang_hasznalat(ertek):
            setattr(self.b, mezo, HANG_MEZOK[mezo])
        self.log(f"Saját hang törölve: {sajat_hangok.nev(ertek)}")
        self.mentes()
        self.hangok_valtoztak.emit()

    def _keresek_ment_kesobb(self) -> None:
        if not self._keres_mento.isActive():
            self._keres_mento.start()

    def keresek_ment(self) -> None:
        self._keres_mento.stop()
        ksz = self.keres_szerver
        adat = {"keresek": [keres_szotar(k) for k in self.keresek.lista],
                "kert": [{"cim": s.cim, "yt": s.yt, "helyi": str(s.helyi) if s.helyi else "", "szavazat": s.szavazat}
                         for s in self.zene.kert_mentesre()],
                "szavazatok": {a: sorted(e) for a, e in ksz.szavazatok.leadott.items()},
                "tavoli": sorted(ksz._tavoli), "nyugta": ksz._nyugta}
        szoveg = json.dumps(adat, sort_keys=True, ensure_ascii=False)
        if szoveg == self._keres_mentve:
            return
        try:
            allapot_ment(adat_mappa() / "zenekeresek.json", adat)
            self._keres_mentve = szoveg
        except OSError as e:
            naplo.warning("A zenekérések mentése nem sikerült: %s", e)

    def keresek_betolt(self) -> None:
        adat = allapot_betolt(adat_mappa() / "zenekeresek.json")
        if not adat:
            return
        self.keresek.lista = [k for k in map(keres_szotarbol, adat.get("keresek") or []) if k is not None]
        kert = []
        for e in adat.get("kert") or []:
            helyi = Path(e["helyi"]) if e.get("helyi") and Path(e["helyi"]).is_file() else None
            if helyi is None and not e.get("yt"):
                continue
            kert.append(Szam(str(e.get("cim") or ""), helyi, yt=str(e.get("yt") or ""),
                             szavazat=int(e.get("szavazat") or 0)))
        self.zene.kert_visszatolt(kert)
        ksz = self.keres_szerver
        ksz.szavazatok.leadott = {str(a): set(map(str, e)) for a, e in (adat.get("szavazatok") or {}).items()}
        ksz._tavoli = set(map(str, adat.get("tavoli") or []))
        ksz._nyugta = int(adat.get("nyugta") or 0)
        if kert or self.keresek.lista:
            self.log(f"Zenekérések visszatöltve: {len(kert)} kért szám a sorban, {len(self.keresek.lista)} kérés")

    def mentes_kesobb(self) -> None:
        self._mento.start()

    def mentes(self) -> None:
        self._mento.stop()
        self.b.mentes()
        self.beallitasok_alkalmazasa()
        self._szinkron()

    def aktiv_forras(self):
        forrasok = [f for f in self.b.forrasok if f.aktiv]
        if not self.b.forrasok:
            return None
        if 0 <= self.b.aktiv_forras < len(self.b.forrasok) and self.b.forrasok[self.b.aktiv_forras].aktiv:
            return self.b.forrasok[self.b.aktiv_forras]
        return forrasok[0] if forrasok else None

    def kovetkezo_forras(self) -> ZeneForras | None:
        i = self.b.kovetkezo_forras
        if 0 <= i < len(self.b.forrasok) and self.b.forrasok[i].aktiv and self.b.forrasok[i] is not self.szolo_forras():
            return self.b.forrasok[i]
        return None

    def kovetkezo_valasztas(self, index: int) -> None:
        self.b.kovetkezo_forras = index if 0 <= index < len(self.b.forrasok) else -1
        self.b.mentes()
        self.zene.kovetkezo_lista = self.kovetkezo_forras() is not None
        f = self.kovetkezo_forras()
        self.log(f"Következő lejátszási lista: {f.nev}" if f else "Következő lejátszási lista törölve")
        self.frissult.emit()

    def _lista_vege(self) -> None:
        f = self.kovetkezo_forras()
        self.b.kovetkezo_forras = -1
        self.zene.kovetkezo_lista = False
        if f is None:
            self.zene.kovetkezo()
            return
        self.log(f"A lejátszási lista végére ért, jön a következő: {f.nev}")
        self.forras_valtas(self.b.forrasok.index(f))

    def _blokk_forras(self, nap: int, szunet: int) -> tuple[ZeneForras | None, Musorblokk | None]:
        blokk = musorblokk(self.b, nap, szunet)
        if blokk is not None:
            forras = next((f for f in self.b.forrasok if f.aktiv and f.nev == blokk.forras), None)
            if forras is not None:
                return forras, blokk
        return self.aktiv_forras(), None

    def jelenlegi_forras(self, most: datetime | None = None) -> ZeneForras | None:
        most = most or datetime.now()
        szunet = zene_szunet(self.b, most) if self.b.musorblokkok and not self._musor_kezi else None
        if szunet is None:
            self.musor_blokk = None
            return self.aktiv_forras()
        forras, self.musor_blokk = self._blokk_forras(most.weekday(), szunet)
        return forras

    def szolo_forras(self) -> ZeneForras | None:
        forras = self.zene.forras
        return forras if forras is not None and forras in self.b.forrasok else self.aktiv_forras()

    def mai_esemenyek(self) -> list[Esemeny]:
        self._frissit_nap(datetime.now())
        return list(self._esemenyek)

    def _frissit_nap(self, most: datetime) -> None:
        if self._nap != most.date():
            self._esemenyek = napi_esemenyek(self.b, most.date())
            self._nap = most.date()

    def _tick(self) -> None:
        most = datetime.now()
        elozo = self._utolso
        if elozo is not None and timedelta() < elozo - most <= ORA_VISSZALEPES:
            return
        self._frissit_nap(most)
        self._utolso = most
        self._ejjeli_kert_torles(most.date())
        if elozo is None or most < elozo or most - elozo > timedelta(seconds=20):
            if elozo is not None:
                self.log("Óraugrás vagy alvás után újraszinkronizálás")
                hatar = max(elozo, most - KESOI_CSENGETES)
                self._kimaradtak(elozo, hatar)
                for e in self._esemenyek:
                    if hatar < e.ido <= most and e.tipus in (*CSENGOK, Tipus.RENDKIVULI):
                        self.log(f"Késve pótolt csengetés: {e.ido:%H:%M} {e.leiras}")
                        self._kezel(e)
            self._szinkron()
            return
        self._reggeli_onteszt(most)
        if elozo.date() != most.date():
            esemenyek = napi_esemenyek(self.b, elozo.date()) + self._esemenyek
        else:
            esemenyek = self._esemenyek
        for e in esemenyek:
            if elozo < e.ido <= most:
                self._kezel(e)

    def _ejjeli_kert_torles(self, ma: date) -> None:
        elozo, self._kert_nap = self._kert_nap, ma
        if elozo == ma or not self.b.zenekeres_ejjeli_torles:
            return
        torolt = 0
        for k in self.keresek.lista:
            if k.ido.date() < ma and k.allapot in ("kereses", "varakozik", "elfogadva"):
                if k.allapot == "elfogadva":
                    self.zene.yt_kivesz(k.yt)
                self.keresek.levesz(k.azon)
                torolt += 1
        if torolt:
            self.log(f"Új nap: {torolt} kért szám törölve a sorból (éjszakai törlés)")
            self.keresek_valtoztak.emit()

    def _kimaradtak(self, elozo: datetime, most: datetime) -> None:
        if self.tartalek.passziv:
            return
        esemenyek = [e for nap in sorted({elozo.date(), most.date()}) for e in
                     (self._esemenyek if nap == self._nap else napi_esemenyek(self.b, nap))]
        kimaradt = kimaradt_csengetesek(esemenyek, elozo, most, (*CSENGOK, Tipus.RENDKIVULI))
        if not kimaradt:
            return
        lista = ", ".join(f"{e.ido:%H:%M} {e.leiras}" for e in kimaradt[:8])
        tovabbi = f" és még {len(kimaradt) - 8}" if len(kimaradt) > 8 else ""
        szoveg = f"{len(kimaradt)} csengetés kimaradt ({elozo:%m.%d. %H:%M} és {most:%m.%d. %H:%M} között a " \
                 f"program nem futott, a gép aludt vagy ugrott az órája): {lista}{tovabbi}"
        self.log(f"HIBA: {szoveg}")
        self.ertesito.kuld("kimaradt", "Kimaradt csengetés", szoveg, "hiba")

    def _szinkron(self) -> None:
        most = datetime.now()
        if self.riasztas:
            return
        if self.tartalek.passziv:
            if self._auto_zene:
                self.zene.megallit()
            self._auto_zene = False
            self.frissult.emit()
            return
        szunet = zene_szunet(self.b, most)
        ablak = szunet is not None
        if ablak and not self.zene.szol and self._leallitott_szunet != (most.date(), szunet):
            self._auto_zene = True
            self.zene.forras_beallitas(self.jelenlegi_forras(most))
            self.zene.indit()
        elif not ablak and self._auto_zene:
            self._auto_zene = False
            self.zene.megallit()
        self.frissult.emit()

    def _kezel(self, e: Esemeny) -> None:
        if self.tartalek.passziv:
            if e.tipus in CSENGOK or e.tipus is Tipus.RENDKIVULI:
                self._kihagyott = e
            return
        if self.riasztas and e.tipus not in (Tipus.ZENE_LEALL, Tipus.RIADO_VEGE, Tipus.CSEND, Tipus.CSEND_VEGE):
            self.log(f"Kihagyva riasztás miatt: {e.leiras}")
            return
        if e.tipus is Tipus.RIADO:
            self.log(f"Rendkívüli esemény: {e.leiras}")
            self.riasztas_indit()
            self._auto_riado = True
        elif e.tipus is Tipus.RIADO_VEGE:
            if self.riasztas and self._auto_riado:
                self.riasztas_leallit()
        elif e.tipus in (Tipus.CSEND, Tipus.CSEND_VEGE):
            self.log(f"Csendes időszak {'kezdődik' if e.tipus is Tipus.CSEND else 'véget ért'}: "
                     f"{e.rendkivuli.nev if e.rendkivuli else ''}")
            if e.tipus is Tipus.CSEND:
                self.zene_leallit()
        elif e.tipus is Tipus.RENDKIVULI and e.rendkivuli:
            self._auto_zene = False
            self.zene.megallit(elhalkitas=False, gyors=True)
            self.csengetes(e.rendkivuli.hang, e.leiras, tervezett=e.ido, tipus=e.tipus.name.lower())
        elif e.tipus is Tipus.ZENE_INDUL:
            self._musor_kezi = False
            forras, self.musor_blokk = self._blokk_forras(e.ido.weekday(), e.ora)
            if forras is None:
                return
            blokk = f" – {self.musor_blokk.nev} ({szunet_nev(e.ora)}, {forras.nev})" if self.musor_blokk else ""
            self.log(f"Szünetzene indul{blokk}")
            self._auto_zene = True
            self.zene.forras_beallitas(forras)
            self.zene.indit()
        elif e.tipus is Tipus.ZENE_LEALL:
            if self._auto_zene:
                if self.zene.szol:
                    self.log("Szünetzene leáll")
                self.zene.megallit()
            self._auto_zene = False
        elif e.tipus is Tipus.BEMONDAS and e.bemondas:
            self.bemondas(e.bemondas)
        elif e.tipus in (Tipus.JELZO, Tipus.BECSENGO):
            self._auto_zene = False
            self.zene.megallit(elhalkitas=False, gyors=True)
            hang = self.b.hang_jelzo if e.tipus is Tipus.JELZO else self.b.hang_becsengo
            self.csengetes(hang, e.leiras, e.hangero, tervezett=e.ido, tipus=e.tipus.name.lower())
        elif e.tipus is Tipus.KICSENGO:
            self.csengetes(self.b.hang_kicsengo, e.leiras, e.hangero, tervezett=e.ido, tipus="kicsengo")
        self.frissult.emit()

    def _foglalt(self) -> bool:
        if self.csengo.szol:
            self.csengo.megallit()
            return True
        if self.bemondo.beszel:
            self.bemondo.megallit()
            return True
        return False

    def csengetes(self, hang: str, leiras: str = "Kézi csengetés", hangero: int | None = None,
                  tervezett: datetime | None = None, tipus: str = "kezi") -> None:
        if self.riasztas:
            self._tiltas("Riasztás közben nincs csengetés.")
            return
        self.log(f"Csengetés: {leiras}" + (f" (halkan, {hangero}%)" if hangero is not None else ""))
        if self.stat:
            self.stat.csengetes(tipus, leiras, tervezett)
        self._sor.appendleft(_Feladat("hang", hang, tartalek=self._tartalek(hang), hangero=hangero))
        if not self._foglalt():
            self._kovetkezo_feladat()

    def bemondas(self, bem: Bemondas) -> None:
        if self.riasztas:
            self._tiltas("Riasztás közben nincs bemondás.")
            return
        self.log(f"Bemondás: {bem.nev}")
        if bem.gong:
            self._sor.append(_Feladat("hang", self.b.hang_gong, tartalek=HANG_MEZOK["hang_gong"], cel="bemondas"))
        self._sor.append(_Feladat("szoveg" if bem.tipus == "szoveg" else "fajl", bem.tartalom, cel="bemondas"))
        if not self.csengo.szol and not self.bemondo.beszel:
            self._kovetkezo_feladat()

    def gyors_bemondas(self, szoveg: str, gong: bool = True) -> None:
        self.bemondas(Bemondas("Gyors bemondás", "00:00", tipus="szoveg", tartalom=szoveg, gong=gong))

    def bemondas_leallit(self) -> None:
        self._sor = deque(f for f in self._sor if f.cel != "bemondas")
        if self.bemondo.beszel:
            self.bemondo.megallit()
        elif self.csengo.szol and not self.riasztas:
            self.csengo.megallit()

    def _csengo_hiba(self) -> None:
        feladat, self._szolo = self._szolo, None
        if feladat is None:
            return
        if feladat.tartalek and feladat.tartalek != feladat.ertek:
            self._jelez("A beállított csengőhang nem játszható le, a beépített hang szól helyette.", "hiba")
            self._sor.appendleft(replace(feladat, ertek=feladat.tartalek, tartalek=""))
        elif feladat.tipus == "szoveg":
            self._jelez("A felolvasott bemondás hangja nem játszható le.", "hiba")
        else:
            self._jelez(f"A hangfájl nem játszható le: {feladat.ertek}", "hiba")

    def _kovetkezo_feladat(self) -> None:
        self.proba.megallit()
        while self._sor:
            feladat = self._szolo = self._sor.popleft()
            self.zene.halkit(True)
            if feladat.tipus == "szoveg":
                if self.bemondo.mond(feladat.ertek):
                    return
                self._jelez("A gépen nincs elérhető felolvasó hang (TTS).", "hiba")
                continue
            forras = Path(feladat.ertek) if feladat.tipus == "fajl" else feladat.ertek
            hangero = 100 if feladat.ismetles else feladat.hangero or self.b.csengo_hangero
            if self.csengo.lejatszas(forras, hangero, feladat.ismetles, cel=feladat.cel):
                return
            if feladat.tartalek and feladat.tartalek != feladat.ertek:
                self._jelez("A beállított csengőhang nem található, a beépített hang szól helyette.", "hiba")
                self._szolo = replace(feladat, ertek=feladat.tartalek, tartalek="")
                if self.csengo.lejatszas(feladat.tartalek, hangero, feladat.ismetles, cel=feladat.cel):
                    return
            self._jelez(f"A hangfájl nem található: {feladat.ertek}", "hiba")
        if not self.riasztas:
            self.zene.halkit(False)

    def riasztas_indit(self) -> None:
        if self.riasztas:
            return
        self.riasztas = True
        self._auto_riado = False
        self._auto_zene = False
        self.zene.megallit(elhalkitas=False, gyors=True)
        self.log("RIASZTÁS ELINDÍTVA")
        self.ertesito.kuld("riasztas", "Riasztás indult", f"{datetime.now():%H:%M}-kor elindult a riasztás a "
                           "Közgáz FM-en.", "hiba", ismetles_mp=60)
        self._sor.clear()
        self._sor.append(_Feladat("hang", self.b.hang_riasztas, ismetles=True, cel="mind",
                                  tartalek=HANG_MEZOK["hang_riasztas"]))
        if not self._foglalt():
            self._kovetkezo_feladat()
        self.riasztas_valtozott.emit(True)
        self.frissult.emit()

    def riasztas_leallit(self) -> None:
        if not self.riasztas:
            return
        self.riasztas = False
        self._auto_riado = False
        self._sor.clear()
        self.log("Riasztás leállítva")
        if not self._foglalt():
            self.zene.halkit(False)
        self.riasztas_valtozott.emit(False)
        self.frissult.emit()

    def zene_indit(self) -> None:
        self._auto_zene = False
        self._leallitott_szunet = None
        self.zene.indit()

    def zene_leallit(self) -> None:
        self._auto_zene = False
        most = datetime.now()
        szunet = zene_szunet(self.b, most)
        self._leallitott_szunet = (most.date(), szunet) if szunet is not None else None
        self.zene.megallit()

    def keveres_allitas(self, be: bool) -> None:
        self.b.keveres = be
        self.zene.keveres = be
        self.mentes_kesobb()
        self.frissult.emit()

    def keveres_most(self) -> bool:
        if not self.zene.ujrakever():
            return False
        self.log("Lejátszási sor újrakeverve")
        return True

    def zene_valt(self) -> None:
        if self.zene.szol:
            self.zene_leallit()
        else:
            self.zene_indit()

    def forras_valtas(self, index: int) -> None:
        self.b.aktiv_forras = index
        self.b.mentes()
        self._musor_kezi = self.musor_blokk is not None
        self.musor_blokk = None
        self.zene.forras_beallitas(self.aktiv_forras())
        self.frissult.emit()

    def ma_kapcsolo(self, mezo: str, be: bool) -> None:
        setattr(self.b, mezo, date.today().isoformat() if be else "")
        self.b.mentes()
        self._nap = None
        if mezo == "ma_nincs_zene" and be and self._auto_zene:
            self.zene_leallit()
        if mezo == "ma_nincs_zene":
            self._leallitott_szunet = None
        self._szinkron()
        self.log(("Ma nincs csengetés" if mezo == "ma_nincs_csengetes" else "Ma nincs szünetzene")
                 + (" – bekapcsolva" if be else " – kikapcsolva"))

    def _atvetel(self) -> None:
        self._jelez("A fő gép nem válaszol – a tartalék gép átvette a csengetést.", "hiba", ertesit=False)
        e, self._kihagyott = self._kihagyott, None
        if e is not None and timedelta() <= datetime.now() - e.ido <= timedelta(seconds=60):
            self.log(f"Kimaradt csengetés pótlása: {e.leiras}")
            self._kezel(e)
        self._szinkron()

    def _visszaadas(self) -> None:
        self.log("A fő gép újra elérhető – a tartalék gép visszaállt készenlétbe")
        self._kihagyott = None
        self._szinkron()

    def _szinkronizalt(self, valtozott: list) -> None:
        if valtozott:
            self.log(f"Beállítások átvéve a fő gépről ({len(valtozott)} csoport)")
            self.mentes()

    def zenekeres_uj(self, szoveg: str, nev: str, eszkoz: str, ip: str, azon: str = "") -> Keres:
        if not self.b.zenekeres:
            raise KeresHiba("disabled", "A zenekérés most nincs bekapcsolva.")
        if self.b.zenekeres_uzemszunet in UZEMSZUNET:
            raise KeresHiba("unavailable", UZEMSZUNET[self.b.zenekeres_uzemszunet])
        if self.telefon_tiltott(eszkoz, ip):
            raise KeresHiba("device_blocked", "Erről a telefonról most nem kérhetsz számot.")
        k = self.keresek.uj(szoveg, nev, eszkoz, ip, self.b.zenekeres_napi, self.b.zenekeres_tiltott, self.szuro,
                            azon)
        self.log(f"Zenekérés érkezett ({ip}): {k.szoveg}")
        if self.stat:
            self.stat.keres("erkezett")
        azon, cel = k.azon, youtube_cel(k.szoveg)
        tobblet = k.szoveg if cel.startswith("ytsearch") else ""
        szoveg_kell = self.b.szuro_dalszoveg
        max_mp = self.b.zenekeres_max_perc * 60
        radio: list[str] = []

        jel: list[youtube.Jelek] = []
        felirat: list[Ertekeles] = []

        def munka() -> tuple[tuple[str, str, int, int] | None, Eredmeny | None]:
            talalat = youtube.egy_szam(cel)
            if talalat is not None and talalat[0] and talalat[2] > max_mp:
                try:
                    rovid = youtube.radio_edit(talalat[1], max_mp)
                except Exception as e:
                    naplo.warning("Radio edit keresése nem sikerült: %s", e)
                    rovid = None
                if rovid is not None:
                    radio.append(talalat[1])
                    talalat = rovid
            if talalat is not None and talalat[0]:
                self._jelek_lekeres(talalat[0], jel, felirat)
            if talalat is None or not szoveg_kell or not talalat[0]:
                return talalat, None
            return talalat, self._dalszoveg_lekeres(talalat[1], talalat[2], tobblet)

        def kesz(eredmeny: tuple[tuple[str, str, int, int] | None, Eredmeny | None]) -> None:
            talalat, szoveg = eredmeny
            if radio and talalat is not None:
                self.log(f"Zenekérés: hosszú szám ({radio[0]}), helyette a rádiós változat: {talalat[1]}")
            if talalat is None:
                self.keresek.nem_talalt(azon, "Nem található ilyen szám a YouTube-on.")
            else:
                yt, cim, hossz, korhatar = talalat
                tragar = self.dalszoveg_or.tragar(szoveg)
                felirat_tragar = bool(felirat) and felirat[0].tragar(self.b.szuro_erzekenyseg)
                nem_zene = jel[0].nem_zene if jel else ""
                k = self.keresek.talalat(azon, yt, cim, hossz, self.b.zenekeres_max_perc, self.b.zenekeres_tiltott,
                                         korhatar, self.szuro, self.b.szuro_korhataros, tragar or felirat_tragar,
                                         self.zene.tiltott_e(yt, cim), self.b.zenekeres_min_mp, nem_zene)
                if tragar and szoveg:
                    self.log(f"Zenekérés elutasítva, trágár szöveg: {cim} ({szoveg.ertekeles.szoveg()})")
                elif felirat_tragar:
                    self.log(f"Zenekérés elutasítva, trágár a YouTube-felirat: {cim} ({felirat[0].szoveg()})")
                if nem_zene:
                    self.log(f"Zenekérés elutasítva, nem zene ({jel[0].kategoria or 'álló videó'}): {cim}")
                if radio:
                    k.megjegyzes = "Rádiós változat (radio edit), mert az eredeti túl hosszú."
                if k.allapot == "varakozik":
                    self._kert_szam_kesz(k, szoveg, szoveg_kell, bool(jel) and jel[0].ketes)
            self.keresek_valtoztak.emit()

        def hiba(_e: Exception) -> None:
            self.keresek.nem_talalt(azon, "A keresés nem sikerült, próbáld újra később.")
            self.keresek_valtoztak.emit()

        hatter.futtat(munka, kesz, hiba)
        self.keresek_valtoztak.emit()
        return k

    def _dalszoveg_lekeres(self, cim: str, hossz: int, tobblet: str) -> Eredmeny | None:
        ismert = self.dalszoveg_tar.keres(cim)
        if ismert is not None and ismert.talalt:
            return ismert
        try:
            eredmeny = dalszoveg.vizsgal(cim, hossz, tobblet)
        except DalszovegHiba:
            return None
        self.dalszoveg_tar.beir(cim, eredmeny)
        return eredmeny

    def _jelek_lekeres(self, yt: str, jel: list[youtube.Jelek], felirat: list[Ertekeles]) -> None:
        try:
            j = youtube.jelek(yt)
        except Exception as e:
            naplo.warning("A videó adatai nem érhetők el (%s): %s", yt, e)
            return
        jel.append(j)
        if j.felirat_url and not j.nem_zene:
            try:
                felirat.append(ertekel(youtube.felirat(j.felirat_url)))
            except Exception as e:
                naplo.warning("A YouTube-felirat nem érhető el (%s): %s", yt, e)

    def _kert_szam_kesz(self, k: Keres, szoveg: Eredmeny | None, szoveg_kell: bool, ketes: bool = False) -> None:
        if ketes and (szoveg is None or not szoveg.talalt):
            k.megjegyzes = "Lehet, hogy nem zene (nincs dalszövege), kézzel ellenőrizd."
        elif szoveg_kell and (szoveg is None or not szoveg.talalt):
            k.megjegyzes = ("A dalszöveg-szolgáltatás nem érhető el, kézzel ellenőrizd." if szoveg is None
                            else "Nincs meg a dalszövege, kézzel ellenőrizd.")
        elif szoveg is not None:
            k.megjegyzes = f"Dalszöveg: {szoveg.ertekeles.szoveg()}" if not szoveg.instrumental else "Instrumentális"
        talalt = szoveg is not None and szoveg.talalt
        ellenorzott = (not szoveg_kell or talalt) and (not ketes or talalt)
        if self.b.zenekeres_auto and ellenorzott and self.keresek.automatikus_helye():
            try:
                self.zenekeres_dontes(k.azon, True, "automatikus")
            except KeresHiba as e:
                k.megjegyzes = str(e)
            else:
                self.uzenet.emit(f"Kért szám a sorban: {k.cim}", "info")
                return
        self.uzenet.emit(f"Új zenekérés: {k.cim}", "info")

    def zenekeres_dontes(self, azon: str, elfogad: bool, ki: str = "") -> Keres:
        k = self.keresek.keres(azon)
        helyi = self.kert_helyi(k.cim) if elfogad and k.allapot == "varakozik" else None
        if elfogad and k.allapot == "varakozik" and not self.zene.beszur(Szam(k.cim, helyi, yt=k.yt)):
            raise KeresHiba("no_source", "A kért szám csak mappa, MP3 vagy YouTube forrás mellett játszható "
                                         "(Spotify mellett nem).")
        k = self.keresek.dont(azon, elfogad)
        self.log(f"Zenekérés {'elfogadva' if elfogad else 'elutasítva'}{f' ({ki})' if ki else ''}: {k.cim}")
        if helyi:
            self.log(f"Kért szám helyi fájlból, YouTube nélkül: {helyi}")
        elif elfogad and k.yt and self.b.zenekeres_mp3:
            self.kert_mp3(k.yt, k.cim)
        if self.stat:
            self.stat.keres("elfogadva" if elfogad else "elutasitva")
        self.keresek_valtoztak.emit()
        return k

    def szerver_zenek_frissultek(self, mappa: Path, valtozott: bool) -> None:
        cim = str(mappa)
        if not any(f.tipus == "mappa" and f.cim == cim for f in self.b.forrasok):
            self.b.forrasok.append(ZeneForras("mappa", FORRAS_NEV, cim))
            self.b.mentes()
            self.log(f"Új zeneforrás: „{FORRAS_NEV}” ({cim})")
            self.frissult.emit()
        if valtozott:
            self.zene.mappa_frissult(cim)

    def kert_mp3_mappa(self) -> Path:
        return Path(self.b.zenekeres_mp3_mappa) if self.b.zenekeres_mp3_mappa.strip() else kert_mentes.alap_mappa()

    def kert_helyi(self, cim: str) -> Path | None:
        mappak = [self.kert_mp3_mappa()] + [Path(f.cim) for f in self.b.forrasok if f.tipus == "mappa"]
        try:
            return kert_mentes.helyi_talalat(cim, mappak)
        except OSError:
            return None

    def kert_mp3(self, yt: str, cim: str) -> None:
        mappa = self.kert_mp3_mappa()

        def kesz(ut: Path | None) -> None:
            if ut is not None:
                self.log(f"Kért szám elmentve MP3-ként: {ut}")

        hatter.futtat(lambda: kert_mentes.mentes(yt, cim, mappa), kesz,
                      lambda e: self.log(f"HIBA: a kért szám MP3-mentése nem sikerült ({cim}): {e}"))

    def _tiltas_frissit(self) -> None:
        tiltott = self.b.tiltott_szamok
        self.zene.tiltott_beallitas({t.yt for t in tiltott if t.yt}, [t.cim for t in tiltott])

    def telefon_tiltott(self, eszkoz: str, ip: str = "") -> bool:
        ma = date.today().isoformat()
        kulcsok = {telefon_kulcs(eszkoz), ip_kulcs(ip)} - {""}
        return any(t.kulcs in kulcsok and t.ig >= ma for t in self.b.tiltott_telefonok)

    def _szam_tiltas(self, cim: str, yt: str, ki: str) -> None:
        if not self.zene.tiltott_e(yt, cim):
            self.b.tiltott_szamok.append(TiltottSzam(secrets.token_hex(6), cim, yt, date.today().isoformat()))
            self._tiltas_frissit()
            self.mentes()
        self.log(f"Szám letiltva{f' ({ki})' if ki else ''}: {cim}")
        self.zene.tiltottakat_kivesz()
        if yt:
            for k in self.keresek.lista:
                if k.yt == yt:
                    self.keresek.levesz(k.azon)
        self.keresek_valtoztak.emit()

    def most_szolo_tiltasa(self, ki: str = "") -> None:
        szam = self.zene.most_szolo()
        if szam is None:
            raise KeresHiba("conflict", "Most nem szól zene.")
        self._szam_tiltas(*szam, ki)

    def zenekeres_szam_tiltas(self, azon: str, ki: str = "") -> None:
        k = self.keresek.keres(azon)
        if not k.yt:
            raise KeresHiba("conflict", "Ehhez a kéréshez még nincs talált szám.")
        self._szam_tiltas(k.cim, k.yt, ki)

    def szam_feloldas(self, azon: str, ki: str = "") -> None:
        tiltott = next((t for t in self.b.tiltott_szamok if t.azon == azon), None)
        if tiltott is None:
            raise KeresHiba("not_found", "Nincs ilyen letiltott szám.")
        self.b.tiltott_szamok.remove(tiltott)
        self._tiltas_frissit()
        self.log(f"Szám tiltása feloldva{f' ({ki})' if ki else ''}: {tiltott.cim}")
        self.mentes()
        self.keresek_valtoztak.emit()

    def zenekeres_levesz(self, azon: str, ki: str = "") -> None:
        k = self.keresek.keres(azon)
        if k.allapot not in ("elfogadva", "szol"):
            raise KeresHiba("conflict", "Ez a kérés már nincs a sorban.")
        self.zene.yt_kivesz(k.yt)
        self.keresek.levesz(azon)
        self.log(f"Kért szám levéve a sorból{f' ({ki})' if ki else ''}: {k.cim}")
        self.keresek_valtoztak.emit()

    def zenekeres_telefon_tiltas(self, azon: str, ki: str = "") -> None:
        self._keres_tiltas(azon, ki, ip=False)

    def zenekeres_ip_tiltas(self, azon: str, ki: str = "") -> None:
        self._keres_tiltas(azon, ki, ip=True)

    def _keres_tiltas(self, azon: str, ki: str, ip: bool) -> None:
        k = self.keresek.keres(azon)
        kulcs = ip_kulcs(k.ip) if ip else telefon_kulcs(k.eszkoz)
        if not kulcs:
            raise KeresHiba("conflict", "Ennél a kérésnél nincs ismert IP-cím.")
        ig = (date.today() + timedelta(days=TELEFON_TILTAS_NAP)).isoformat()
        ma = date.today().isoformat()
        self.b.tiltott_telefonok = [t for t in self.b.tiltott_telefonok if t.kulcs != kulcs and t.ig >= ma]
        nev = f"IP {k.ip}{f' ({k.nev})' if k.nev else ''}" if ip else k.nev
        self.b.tiltott_telefonok.append(TiltottTelefon(kulcs, nev, ig))
        for m in self.keresek.lista:
            if m.eszkoz == k.eszkoz or (ip and ip_kulcs(m.ip) == kulcs):
                if m.allapot in ("elfogadva", "szol"):
                    self.zene.yt_kivesz(m.yt)
                self.keresek.levesz(m.azon)
        self.log(f"{'IP-cím' if ip else 'Telefon'} letiltva {ig}-ig{f' ({ki})' if ki else ''}: {k.ip}")
        self.mentes()
        self.keresek_valtoztak.emit()

    def telefon_feloldas(self, kulcs: str, ki: str = "") -> None:
        if not any(t.kulcs == kulcs for t in self.b.tiltott_telefonok):
            raise KeresHiba("not_found", "Nincs ilyen letiltott telefon.")
        self.b.tiltott_telefonok = [t for t in self.b.tiltott_telefonok if t.kulcs != kulcs]
        self.log(f"Telefon tiltása feloldva{f' ({ki})' if ki else ''}")
        self.mentes()
        self.keresek_valtoztak.emit()

    def _kert_szol(self, yt: str) -> None:
        self._kovetkezo_kert = True
        if self.keresek.szol(yt):
            self.keresek_valtoztak.emit()

    def aktiv_csend(self, most: datetime | None = None) -> Rendkivuli | None:
        most = most or datetime.now()
        return next((r for kezdet, vege, r in csendes_idoszakok(self.b, most.date()) if kezdet <= most < vege), None)

    def csend_most(self, perc: int, hangero: int = 0, nev: str = "Csendes időszak") -> Rendkivuli:
        most = datetime.now()
        kezdet = most.replace(second=0, microsecond=0)
        vege = min(kezdet + timedelta(minutes=perc), datetime.combine(most.date(), time(23, 59)))
        if vege <= most:
            raise ValueError("A nap végéig már nem fér bele csendes időszak.")
        r = Rendkivuli(nev, most.date().isoformat(), f"{kezdet:%H:%M}", tipus="csend", ig=f"{vege:%H:%M}",
                       csengo_hangero=hangero)
        self.b.rendkivuli.append(r)
        self.log(f"Csendes időszak kezdődik: {nev} ({r.tol}–{r.ig})")
        self.zene_leallit()
        self.mentes()
        return r

    def csend_vege(self) -> bool:
        most = datetime.now()
        r = self.aktiv_csend(most)
        if r is None:
            return False
        r.ig = f"{most:%H:%M}"
        if r.ig <= r.tol:
            self.b.rendkivuli.remove(r)
        self.log(f"Csendes időszak befejezve: {r.nev}")
        self.mentes()
        return True

    def ma_rend(self, nev: str) -> None:
        ma = date.today().isoformat()
        if nev:
            self.b.kivetelek[ma] = nev
        else:
            self.b.kivetelek.pop(ma, None)
        self.b.mentes()
        self._nap = None
        self.log(f"Mai csengetési rend: {nev or 'alapértelmezett'}")
        self._szinkron()
