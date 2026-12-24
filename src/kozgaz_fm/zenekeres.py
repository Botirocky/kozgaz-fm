__lazy_modules__ = ["hashlib", "ipaddress", "json", "os", "secrets", "pathlib", "collections.abc", "dataclasses",
                    "datetime", "urllib.parse", "kozgaz_fm.szuro"]

import hashlib
import ipaddress
import json
import os
import secrets
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import quote, urlsplit

from kozgaz_fm.szuro import KORHATAR, Szuro

MAX_SZOVEG = 150
MAX_NEV = 30
MAX_VARAKOZO = 40
IP_ORANKENT = 20
AUTO_MAX_SOR = 10
TELEFON_TILTAS_NAP = 7
MEGORZES = timedelta(hours=12)
YOUTUBE_GAZDAK = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"}

ALLAPOT_NEVEK = {
    "kereses": "Keresés és ellenőrzés…",
    "varakozik": "Jóváhagyásra vár",
    "elfogadva": "Elfogadva, hamarosan szól",
    "szol": "Most szól",
    "elutasitva": "Elutasítva",
    "levett": "Levették a sorból",
}


UZEMSZUNET = {
    "karbantartas": "Karbantartás miatt a zenekérés jelenleg nem elérhető.",
    "terheles": "Túlterheltség miatt a zenekérés jelenleg nem elérhető.",
}


def zenekeres_nyitva(b) -> bool:
    return b.zenekeres and b.zenekeres_uzemszunet not in UZEMSZUNET


class KeresHiba(Exception):
    def __init__(self, kod: str, uzenet: str) -> None:
        super().__init__(uzenet)
        self.kod = kod


@dataclass
class Keres:
    azon: str
    szoveg: str
    nev: str
    eszkoz: str
    ip: str
    ido: datetime
    allapot: str = "kereses"
    cim: str = ""
    yt: str = ""
    hossz: int = 0
    ok: str = ""
    megjegyzes: str = ""

    def nyilvanos(self) -> dict:
        return {"azon": self.azon, "szoveg": self.szoveg, "cim": self.cim, "allapot": self.allapot,
                "allapot_nev": ALLAPOT_NEVEK.get(self.allapot, self.allapot), "ok": self.ok,
                "ido": f"{self.ido:%H:%M}"}

    def admin(self) -> dict:
        return {**self.nyilvanos(), "nev": self.nev, "hossz": self.hossz, "ip": self.ip, "megjegyzes": self.megjegyzes,
                "yt_van": bool(self.yt),
                "link": f"https://www.youtube.com/watch?v={self.yt}" if self.yt else ""}


def telefon_kulcs(eszkoz: str) -> str:
    return hashlib.sha256(eszkoz.encode()).hexdigest()[:32]


def ido_szoveg(mp: int) -> str:
    return f"{mp // 60}:{mp % 60:02d}"


def ip_kulcs(ip: str) -> str:
    try:
        cim = ipaddress.ip_address(ip.strip())
    except ValueError:
        return ""
    if isinstance(cim, ipaddress.IPv6Address) and cim.ipv4_mapped:
        cim = cim.ipv4_mapped
    if isinstance(cim, ipaddress.IPv6Address):
        return "ip:" + telefon_kulcs(str(ipaddress.ip_network(f"{cim}/64", strict=False)))
    return "ip:" + telefon_kulcs(str(cim))


def youtube_cel(szoveg: str) -> str:
    szoveg = szoveg.strip()
    if "://" not in szoveg and not szoveg.lower().startswith(tuple(YOUTUBE_GAZDAK)):
        return f"ytsearch1:{szoveg}"
    cim = szoveg if "://" in szoveg else f"https://{szoveg}"
    hibas = KeresHiba("bad_link", "Csak YouTube-link vagy a szám címe adható meg.")
    try:
        reszek = urlsplit(cim)
    except ValueError:
        raise hibas from None
    if reszek.scheme not in ("http", "https") or (reszek.hostname or "").lower() not in YOUTUBE_GAZDAK:
        raise hibas
    if reszek.path.lower().startswith("/shorts"):
        raise KeresHiba("bad_link", "Rövid videó (Shorts) nem kérhető, csak zene.")
    return cim


def szam_cim(alap: str, szoveg: str) -> str:
    szoveg = " ".join(szoveg.split())
    if not alap:
        raise KeresHiba("disabled", "Ehhez a zenekérés és a webes vezérlés is legyen bekapcsolva.")
    if not szoveg or len(szoveg) > MAX_SZOVEG:
        raise KeresHiba("validation_error", f"Adj meg egy számcímet vagy YouTube-linket ({MAX_SZOVEG} karakterig).")
    youtube_cel(szoveg)
    return f"{alap}?szam={quote(szoveg, safe='')}"


def tiltott_e(szoveg: str, tiltott: list[str]) -> bool:
    kis = szoveg.casefold()
    return any(t.strip() and t.strip().casefold() in kis for t in tiltott)


class Keresek:
    def __init__(self, ido: Callable[[], datetime] = datetime.now) -> None:
        self._ido = ido
        self.lista: list[Keres] = []

    def _takarit(self) -> None:
        hatar = self._ido() - MEGORZES
        self.lista = [k for k in self.lista if k.ido >= hatar or k.allapot in ("kereses", "varakozik")]

    def keres(self, azon: str) -> Keres:
        for k in self.lista:
            if k.azon == azon:
                return k
        raise KeresHiba("not_found", "Nincs ilyen kérés.")

    def mai_szam(self, eszkoz: str) -> int:
        ma = self._ido().date()
        return sum(1 for k in self.lista if k.eszkoz == eszkoz and k.ido.date() == ma
                   and not (k.allapot == "elutasitva" and k.ok))

    def maradek(self, eszkoz: str, napi: int) -> int:
        return max(0, napi - self.mai_szam(eszkoz))

    def sajat(self, eszkoz: str) -> list[Keres]:
        ma = self._ido().date()
        return [k for k in reversed(self.lista) if k.eszkoz == eszkoz and k.ido.date() == ma]

    def mai(self) -> list[Keres]:
        ma = self._ido().date()
        return [k for k in reversed(self.lista) if k.ido.date() == ma]

    def fuggo(self) -> list[Keres]:
        return [k for k in self.lista if k.allapot in ("kereses", "varakozik")]

    def uj(self, szoveg: str, nev: str, eszkoz: str, ip: str, napi: int, tiltott: list[str],
           szuro: Szuro | None = None, azon: str = "") -> Keres:
        self._takarit()
        szoveg = " ".join(str(szoveg or "").split())
        nev = " ".join(str(nev or "").split())
        if not szoveg:
            raise KeresHiba("validation_error", "Írd be a szám címét vagy a YouTube-linkjét.")
        if len(szoveg) > MAX_SZOVEG or len(nev) > MAX_NEV:
            raise KeresHiba("validation_error", f"Legfeljebb {MAX_SZOVEG} karakter lehet a kérés, "
                                                f"{MAX_NEV} a név.")
        youtube_cel(szoveg)
        if tiltott_e(szoveg, tiltott) or tiltott_e(nev, tiltott) or (szuro is not None and szuro.talalat(szoveg, nev)):
            raise KeresHiba("forbidden_word", "Ezt a kérést nem lehet elküldeni.")
        if self.maradek(eszkoz, napi) <= 0:
            raise KeresHiba("daily_limit", f"Ma már nem kérhetsz több számot (napi {napi}).")
        egy_oraja = self._ido() - timedelta(hours=1)
        if sum(1 for k in self.lista if k.ip == ip and k.ido >= egy_oraja) >= IP_ORANKENT:
            raise KeresHiba("rate_limited", "Erről a hálózatról most túl sok kérés jött, próbáld később.")
        if len(self.fuggo()) >= MAX_VARAKOZO:
            raise KeresHiba("queue_full", "Most túl sok kérés vár jóváhagyásra, próbáld később.")
        if azon and any(k.azon == azon for k in self.lista):
            raise KeresHiba("conflict", "Ez a kérés már megérkezett.")
        k = Keres(azon or secrets.token_urlsafe(8), szoveg, nev, eszkoz, ip, self._ido())
        self.lista.append(k)
        return k

    def talalat(self, azon: str, yt: str, cim: str, hossz: int, max_perc: int, tiltott: list[str],
                korhatar: int = 0, szuro: Szuro | None = None, korhatar_tiltas: bool = True,
                tragar_szoveg: bool = False, tiltott_szam: bool = False, min_mp: int = 0, nem_zene: str = "") -> Keres:
        k = self.keres(azon)
        if k.allapot != "kereses":
            return k
        k.yt, k.cim, k.hossz = yt, cim, hossz
        if tiltott_szam:
            self._elutasit(k, "Ezt a számot a rendszergazda letiltotta.")
        elif nem_zene:
            self._elutasit(k, nem_zene)
        elif korhatar_tiltas and korhatar >= KORHATAR:
            self._elutasit(k, "Korhatáros videó nem kérhető.")
        elif tiltott_e(cim, tiltott) or (szuro is not None and szuro.talalat(cim)):
            self._elutasit(k, "A szám nem engedélyezett.")
        elif tragar_szoveg:
            self._elutasit(k, "A szám szövege túl trágár a szünetzenéhez.")
        elif hossz <= 0:
            self._elutasit(k, "Élő adás vagy ismeretlen hosszú videó nem kérhető.")
        elif hossz < min_mp:
            self._elutasit(k, f"Túl rövid (legalább {ido_szoveg(min_mp)} hosszú lehet).")
        elif hossz > max_perc * 60:
            self._elutasit(k, f"Túl hosszú (legfeljebb {max_perc} perc lehet), és nincs rövidebb rádiós "
                              "változata (radio edit).")
        elif any(m is not k and m.yt == yt and m.allapot in ("varakozik", "elfogadva") for m in self.lista):
            self._elutasit(k, "Ezt a számot már kérték, hamarosan szólhat.")
        elif any(m is not k and m.yt == yt and m.allapot == "szol" for m in self.lista):
            self._elutasit(k, "Ez a szám nemrég már szólt.")
        elif any(m is not k and m.yt == yt and m.allapot == "levett" for m in self.lista):
            self._elutasit(k, "Ezt a számot nemrég levették a sorból.")
        else:
            k.allapot = "varakozik"
        return k

    def automatikus_helye(self) -> bool:
        return sum(1 for k in self.lista if k.allapot == "elfogadva") < AUTO_MAX_SOR

    def nem_talalt(self, azon: str, ok: str) -> Keres:
        k = self.keres(azon)
        if k.allapot == "kereses":
            self._elutasit(k, ok)
        return k

    def dont(self, azon: str, elfogad: bool) -> Keres:
        k = self.keres(azon)
        if k.allapot != "varakozik":
            raise KeresHiba("conflict", "Erről a kérésről már döntöttek.")
        if elfogad:
            k.allapot = "elfogadva"
        else:
            self._elutasit(k, "")
        return k

    def levesz(self, azon: str) -> Keres:
        k = self.keres(azon)
        if k.allapot in ("elfogadva", "szol"):
            k.allapot = "levett"
        elif k.allapot in ("kereses", "varakozik"):
            self._elutasit(k, "")
        return k

    def szol(self, yt: str) -> Keres | None:
        for k in self.lista:
            if k.yt == yt and k.allapot == "elfogadva":
                k.allapot = "szol"
                return k
        return None

    def _elutasit(self, k: Keres, ok: str) -> None:
        k.allapot = "elutasitva"
        k.ok = ok


class Szavazatok:
    def __init__(self) -> None:
        self.leadott: dict[str, set[str]] = {}

    def szavaztam(self, eszkoz: str) -> list[str]:
        return [azon for azon, e in self.leadott.items() if eszkoz in e]

    def szavaz(self, azon: str, eszkoz: str, keresek: Keresek) -> bool:
        try:
            k = keresek.keres(azon)
        except KeresHiba:
            return False
        if k.allapot != "elfogadva" or k.eszkoz == eszkoz or eszkoz in self.leadott.get(azon, set()):
            return False
        self.leadott.setdefault(azon, set()).add(eszkoz)
        return True

    def szamok(self) -> dict[str, int]:
        return {azon: len(e) for azon, e in self.leadott.items() if e}

    def takarit(self, keresek: Keresek) -> None:
        elfogadott = {k.azon for k in keresek.lista if k.allapot == "elfogadva"}
        self.leadott = {a: e for a, e in self.leadott.items() if a in elfogadott and e}


ALLAPOT_VERZIO = 1
UJRAINDULT = "A gép újraindult keresés közben, kérd újra."


def keres_szotar(k: Keres) -> dict:
    return {**asdict(k), "ido": k.ido.isoformat()}


def keres_szotarbol(adat: dict) -> Keres | None:
    nevek = {f.name for f in fields(Keres)}
    try:
        tiszta = {n: adat[n] for n in nevek if n in adat}
        tiszta["ido"] = datetime.fromisoformat(str(adat["ido"]))
        k = Keres(**tiszta)
    except (KeyError, TypeError, ValueError):
        return None
    if k.allapot == "kereses":
        k.allapot, k.ok = "elutasitva", UJRAINDULT
    return k


def allapot_ment(ut: Path, adat: dict) -> None:
    ut.parent.mkdir(parents=True, exist_ok=True)
    ideiglenes = ut.with_suffix(".tmp")
    ideiglenes.write_text(json.dumps({"verzio": ALLAPOT_VERZIO, **adat}, ensure_ascii=False), encoding="utf-8")
    os.replace(ideiglenes, ut)


def allapot_betolt(ut: Path) -> dict:
    try:
        adat = json.loads(ut.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return adat if isinstance(adat, dict) else {}
