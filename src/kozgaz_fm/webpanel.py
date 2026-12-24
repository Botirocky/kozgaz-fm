__lazy_modules__ = [
    "hashlib",
    "hmac",
    "json",
    "logging",
    "secrets",
    "socket",
    "threading",
    "time",
    "collections.abc",
    "concurrent.futures",
    "dataclasses",
    "datetime",
    "http.server",
    "urllib.parse",
    "PySide6.QtCore",
    "kozgaz_fm",
    "kozgaz_fm.orarend",
    "kozgaz_fm.tartalek",
    "kozgaz_fm.utvonalak",
    "kozgaz_fm.zar",
    "kozgaz_fm.zenekeres",
]

import hashlib
import hmac
import json
import logging
import secrets
import socket
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from PySide6.QtCore import QObject, Signal

from kozgaz_fm import __version__, rendszer, sajat_hangok
from kozgaz_fm.orarend import CSENGOK, KULONLEGES, Szakasz, Tipus, allapot
from kozgaz_fm.tartalek import eletjel, szinkron_adat
from kozgaz_fm.utvonalak import csomag_mappa
from kozgaz_fm.zar import PinHiba, Zar
from kozgaz_fm.zenekeres import KeresHiba, zenekeres_nyitva

naplo = logging.getLogger(__name__)

SUTI = "kfm_munkamenet"
ESZKOZ_SUTI = "kfm_eszkoz"
ESZKOZ_ELETTARTAM = 400 * 24 * 3600
ELETTARTAM = 12 * 3600
MAX_MUNKAMENET = 64
MAX_TOREK = 8192
MAX_ZAR = 1000
MAX_TELEFON = 5000
VALASZ_IDO = 5.0
MAX_BEMONDAS = 500
MAX_SABLON = 30
CSEND_PERC = (5, 240)
ALAP_PORT = 8080
MAI_KERESEK = 30

STATIKUS = {
    "/": ("web/panel.html", "text/html; charset=utf-8"),
    "/panel.css": ("web/panel.css", "text/css; charset=utf-8"),
    "/panel.js": ("web/panel.js", "text/javascript; charset=utf-8"),
    "/logo.png": ("kepek/logo.png", "image/png"),
    "/manifest.webmanifest": ("web/manifest.webmanifest", "application/manifest+json; charset=utf-8"),
    "/keres": ("web/keres.html", "text/html; charset=utf-8"),
    "/keres.js": ("web/keres.js", "text/javascript; charset=utf-8"),
}

PUBLIKUS = {
    ("GET", "/api/v1/zenekeres"): "zenekeres_allapot",
    ("POST", "/api/v1/zenekeres"): "zenekeres_kuldes",
}

KULCSOS = {
    ("GET", "/api/v1/tartalek/eletjel"): "tartalek_eletjel",
    ("GET", "/api/v1/tartalek/beallitasok"): "tartalek_beallitasok",
}

KERES_STATUSZ = {"disabled": 503, "daily_limit": 429, "rate_limited": 429, "queue_full": 429, "not_found": 404,
                 "conflict": 409, "no_source": 409, "device_blocked": 403}

BIZTONSAG = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self'; object-src 'none'; base-uri 'none'; "
                               "form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}

UTVONALAK = {
    ("GET", "/api/v1/allapot"): "allapot",
    ("GET", "/api/v1/statisztika"): "statisztika",
    ("POST", "/api/v1/csengetes"): "csengetes",
    ("POST", "/api/v1/zene/inditas"): "zene_inditas",
    ("POST", "/api/v1/zene/leallitas"): "zene_leallitas",
    ("POST", "/api/v1/zene/kovetkezo"): "zene_kovetkezo",
    ("PATCH", "/api/v1/zene"): "zene_allitas",
    ("POST", "/api/v1/zene/ugras"): "zene_ugras",
    ("POST", "/api/v1/zene/keveres"): "zene_keveres",
    ("POST", "/api/v1/bemondas"): "bemondas",
    ("DELETE", "/api/v1/bemondas"): "bemondas_leallitas",
    ("PUT", "/api/v1/bemondas/sablonok"): "sablonok_mentese",
    ("POST", "/api/v1/csend"): "csend_inditas",
    ("DELETE", "/api/v1/csend"): "csend_leallitas",
    ("POST", "/api/v1/riasztas"): "riasztas_inditas",
    ("DELETE", "/api/v1/riasztas"): "riasztas_leallitas",
    ("PATCH", "/api/v1/ma"): "ma_allitas",
    ("POST", "/api/v1/zenekeres/dontes"): "zenekeres_dontes",
    ("POST", "/api/v1/zenekeres/levetel"): "zenekeres_levetel",
    ("POST", "/api/v1/zenekeres/szam-tiltas"): "zenekeres_szam_tiltas",
    ("POST", "/api/v1/zenekeres/telefon-tiltas"): "zenekeres_telefon_tiltas",
    ("DELETE", "/api/v1/zenekeres/telefon-tiltas"): "zenekeres_telefon_feloldas",
    ("POST", "/api/v1/zenekeres/ip-tiltas"): "zenekeres_ip_tiltas",
    ("POST", "/api/v1/zene/tiltas"): "zene_tiltas",
    ("DELETE", "/api/v1/zene/tiltas"): "zene_tiltas_feloldas",
}


class WebHiba(Exception):
    def __init__(self, statusz: int, kod: str, uzenet: str, fejlecek: dict[str, str] | None = None) -> None:
        super().__init__(uzenet)
        self.statusz = statusz
        self.kod = kod
        self.uzenet = uzenet
        self.fejlecek = fejlecek or {}


@dataclass
class Valasz:
    statusz: int
    torzs: bytes = b""
    tipus: str = "application/json; charset=utf-8"
    fejlecek: dict[str, str] = field(default_factory=dict)


def _json_valasz(statusz: int, adat, fejlecek: dict[str, str] | None = None) -> Valasz:
    return Valasz(statusz, json.dumps(adat, ensure_ascii=False).encode(), fejlecek=fejlecek or {})


def _hiba_valasz(e: WebHiba) -> Valasz:
    return _json_valasz(e.statusz, {"error": {"code": e.kod, "message": e.uzenet}}, e.fejlecek)


def _suti(fejlecek: Mapping[str, str], keresett: str = SUTI) -> str:
    for darab in fejlecek.get("cookie", "").split(";"):
        nev, _, ertek = darab.strip().partition("=")
        if nev == keresett:
            return ertek
    return ""


def _eszkoz_ervenyes(azon: str) -> bool:
    return 16 <= len(azon) <= 64 and all(c.isalnum() or c in "-_" for c in azon)


def _suti_fejlec(token: str, elettartam: int) -> str:
    return f"{SUTI}={token}; HttpOnly; SameSite=Strict; Path=/; Max-Age={elettartam}"


class Munkamenetek:
    def __init__(self, ido: Callable[[], float] = time.monotonic, elettartam: int = ELETTARTAM) -> None:
        self._ido = ido
        self._elettartam = elettartam
        self._lista: dict[str, float] = {}
        self._zar = threading.Lock()

    def uj(self) -> str:
        token = secrets.token_urlsafe(32)
        with self._zar:
            most = self._ido()
            self._lista = {t: lej for t, lej in self._lista.items() if lej > most}
            while len(self._lista) >= MAX_MUNKAMENET:
                self._lista.pop(min(self._lista, key=self._lista.__getitem__))
            self._lista[token] = most + self._elettartam
        return token

    def ervenyes(self, token: str) -> bool:
        if not token:
            return False
        with self._zar:
            lejar = self._lista.get(token)
            most = self._ido()
            if lejar is None or lejar <= most:
                self._lista.pop(token, None)
                return False
            self._lista[token] = most + self._elettartam
            return True

    def torol(self, token: str) -> None:
        with self._zar:
            self._lista.pop(token, None)

    def urit(self) -> None:
        with self._zar:
            self._lista.clear()

    def __len__(self) -> int:
        return len(self._lista)


class Panel:
    def __init__(self, muveletek, jelszo: Callable[[], str], ido: Callable[[], float] = time.monotonic,
                 kulcs: Callable[[], str] = lambda: "") -> None:
        self.muveletek = muveletek
        self._jelszo = jelszo
        self._kulcs = kulcs
        self.munkamenetek = Munkamenetek(ido)
        self._ido = ido
        self._zarak: dict[str, Zar] = {}
        self._telefonok: dict[str, str] = {}
        self._telefon_zar = threading.Lock()
        self._belepes_zar = threading.Lock()
        self._fajlok: dict[str, bytes] = {}

    def kezel(self, metodus: str, cel: str, fejlecek: Mapping[str, str], torzs: bytes, ip: str) -> Valasz:
        try:
            return self._kezel(metodus, urlsplit(cel).path, fejlecek, torzs, ip)
        except WebHiba as e:
            return _hiba_valasz(e)
        except Exception:
            naplo.exception("Webpanel-hiba: %s %s", metodus, cel)
            return _hiba_valasz(WebHiba(500, "internal_error", "Belső hiba történt, a részletek a hibanaplóban."))

    def _kezel(self, metodus: str, ut: str, fejlecek: Mapping[str, str], torzs: bytes, ip: str) -> Valasz:
        if ut in STATIKUS:
            if metodus not in ("GET", "HEAD"):
                raise WebHiba(405, "method_not_allowed", "Ez a cím csak olvasható.", {"Allow": "GET, HEAD"})
            return self._statikus(ut)
        if not ut.startswith("/api/v1/"):
            raise WebHiba(404, "not_found", "Nincs ilyen oldal.")
        if metodus != "GET":
            self._keresztoldal(fejlecek)
        adat = _torzs(torzs)
        token = _suti(fejlecek)
        if ut == "/api/v1/munkamenet":
            return self._munkamenet(metodus, adat, token, ip)
        kulcsos = KULCSOS.get((metodus, ut))
        if kulcsos is not None:
            self._kulcs_ellenoriz(fejlecek)
            muvelet = getattr(self.muveletek, kulcsos)
            return _json_valasz(200, {"data": self.muveletek.vegrehajt(lambda: muvelet(adat, ip))})
        publikus = PUBLIKUS.get((metodus, ut))
        if publikus is not None:
            return self._publikus(publikus, metodus, adat, fejlecek, ip)
        nev = UTVONALAK.get((metodus, ut))
        if nev is None:
            if any(u == ut for _m, u in [*UTVONALAK, *PUBLIKUS, *KULCSOS]):
                raise WebHiba(405, "method_not_allowed", "Ez a művelet itt nem használható.")
            raise WebHiba(404, "not_found", "Nincs ilyen művelet.")
        if not self.munkamenetek.ervenyes(token):
            raise WebHiba(401, "unauthorized", "Jelentkezz be újra.")
        muvelet = getattr(self.muveletek, nev)
        try:
            return _json_valasz(200, {"data": self.muveletek.vegrehajt(lambda: muvelet(adat, ip))})
        except KeresHiba as e:
            raise WebHiba(KERES_STATUSZ.get(e.kod, 422), e.kod, str(e)) from None

    def _kulcs_ellenoriz(self, fejlecek: Mapping[str, str]) -> None:
        tarolt = self._kulcs()
        if not tarolt:
            raise WebHiba(404, "not_found", "Nincs ilyen művelet.")
        kapott = fejlecek.get("x-kozgaz-fm-kulcs", "")
        if not hmac.compare_digest(kapott.encode("utf-8", "replace"), tarolt.encode()):
            raise WebHiba(401, "wrong_key", "Hibás tartalékgép-kulcs.")

    def _publikus(self, nev: str, metodus: str, adat: dict, fejlecek: Mapping[str, str], ip: str) -> Valasz:
        eszkoz = _suti(fejlecek, ESZKOZ_SUTI)
        uj = not _eszkoz_ervenyes(eszkoz)
        eszkoz = self._telefon("" if uj else eszkoz, fejlecek.get("x-kozgaz-fm-ujj", ""), ip)
        muvelet = getattr(self.muveletek, nev)
        try:
            eredmeny = self.muveletek.vegrehajt(lambda: muvelet(adat, ip, eszkoz))
        except KeresHiba as e:
            raise WebHiba(KERES_STATUSZ.get(e.kod, 422), e.kod, str(e)) from None
        fejlec = {"Set-Cookie": f"{ESZKOZ_SUTI}={eszkoz}; HttpOnly; SameSite=Lax; Path=/; "
                                f"Max-Age={ESZKOZ_ELETTARTAM}"} if uj else {}
        return _json_valasz(201 if metodus == "POST" else 200, {"data": eredmeny}, fejlec)

    def _telefon(self, eszkoz: str, ujj: str, ip: str) -> str:
        if not ujj:
            return eszkoz or secrets.token_urlsafe(18)
        kulcs = hashlib.sha256(f"{ip}|{ujj}".encode()).hexdigest()
        with self._telefon_zar:
            eszkoz = eszkoz or self._telefonok.get(kulcs) or secrets.token_urlsafe(18)
            self._telefonok.setdefault(kulcs, eszkoz)
            if len(self._telefonok) > MAX_TELEFON:
                self._telefonok.pop(next(iter(self._telefonok)))
        return eszkoz

    def _keresztoldal(self, fejlecek: Mapping[str, str]) -> None:
        if fejlecek.get("x-kozgaz-fm") != "1":
            raise WebHiba(403, "forbidden", "A kérés nem a webpanelről jött.")
        eredet = fejlecek.get("origin")
        if eredet and urlsplit(eredet).netloc != fejlecek.get("host", ""):
            raise WebHiba(403, "forbidden", "Más oldalról érkező kérés.")

    def _munkamenet(self, metodus: str, adat: dict, token: str, ip: str) -> Valasz:
        if metodus == "GET":
            return _json_valasz(200, {"data": {"belepve": self.munkamenetek.ervenyes(token)}})
        if metodus == "DELETE":
            self.munkamenetek.torol(token)
            return Valasz(204, fejlecek={"Set-Cookie": _suti_fejlec("", 0)})
        if metodus != "POST":
            raise WebHiba(405, "method_not_allowed", "Ez a művelet itt nem használható.")
        jelszo = adat.get("jelszo")
        if not isinstance(jelszo, str) or not jelszo:
            raise WebHiba(422, "validation_error", "Add meg a jelszót.")
        tarolt = self._jelszo()
        if not tarolt:
            raise WebHiba(503, "disabled", "A webpanel nincs bekapcsolva.")
        with self._belepes_zar:
            zar = self._zarak.pop(ip, None) or Zar(self._ido)
            self._zarak[ip] = zar
            if len(self._zarak) > MAX_ZAR:
                self._zarak.pop(next(iter(self._zarak)))
            try:
                jo = zar.probal(jelszo, tarolt)
            except PinHiba as e:
                raise WebHiba(429, "too_many_attempts", str(e),
                              {"Retry-After": str(zar.hatralevo_tiltas())}) from None
        if not jo:
            self._naploz(f"Webpanel: hibás jelszó ({ip})")
            raise WebHiba(401, "wrong_password", "Hibás jelszó.")
        self._naploz(f"Webpanel: belépés ({ip})")
        return Valasz(204, fejlecek={"Set-Cookie": _suti_fejlec(self.munkamenetek.uj(), ELETTARTAM)})

    def _naploz(self, szoveg: str) -> None:
        naploz = getattr(self.muveletek, "naploz", None)
        if naploz is not None:
            self.muveletek.vegrehajt(lambda: naploz(szoveg))

    def _statikus(self, ut: str) -> Valasz:
        nev, tipus = STATIKUS[ut]
        if nev not in self._fajlok:
            self._fajlok[nev] = (csomag_mappa() / nev).read_bytes()
        return Valasz(200, self._fajlok[nev], tipus)


def _torzs(torzs: bytes) -> dict:
    if not torzs:
        return {}
    try:
        adat = json.loads(torzs)
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise WebHiba(400, "invalid_json", "Hibás kérés (nem JSON).") from None
    if not isinstance(adat, dict):
        raise WebHiba(400, "invalid_json", "Hibás kérés (objektum kell).")
    return adat


def _kezelo(panel: Panel) -> type[BaseHTTPRequestHandler]:
    class Kezelo(BaseHTTPRequestHandler):
        server_version = "KozgazFM"
        sys_version = ""
        timeout = 10

        def log_message(self, format: str, *args) -> None:
            naplo.debug("webpanel %s: " + format, self.address_string(), *args)

        def _futtat(self, metodus: str) -> None:
            try:
                hossz = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                hossz = -1
            if hossz < 0 or hossz > MAX_TOREK:
                valasz = _hiba_valasz(WebHiba(413 if hossz > 0 else 400, "bad_request", "Túl nagy vagy hibás kérés."))
                self.close_connection = True
            else:
                torzs = self.rfile.read(hossz) if hossz else b""
                fejlecek = {k.lower(): v for k, v in self.headers.items()}
                valasz = panel.kezel(metodus, self.path, fejlecek, torzs, self.client_address[0])
            self.send_response(valasz.statusz)
            for nev, ertek in {**BIZTONSAG, **valasz.fejlecek}.items():
                self.send_header(nev, ertek)
            if valasz.statusz != 204:
                self.send_header("Content-Type", valasz.tipus)
                self.send_header("Content-Length", str(len(valasz.torzs)))
            self.end_headers()
            if metodus != "HEAD" and valasz.statusz != 204:
                self.wfile.write(valasz.torzs)

        def do_GET(self) -> None:
            self._futtat("GET")

        def do_HEAD(self) -> None:
            self._futtat("HEAD")

        def do_POST(self) -> None:
            self._futtat("POST")

        def do_PATCH(self) -> None:
            self._futtat("PATCH")

        def do_DELETE(self) -> None:
            self._futtat("DELETE")

        def do_PUT(self) -> None:
            self._futtat("PUT")

    return Kezelo


class WebSzerver:
    def __init__(self, panel: Panel) -> None:
        self.panel = panel
        self._szerver: ThreadingHTTPServer | None = None
        self._szal: threading.Thread | None = None

    @property
    def fut(self) -> bool:
        return self._szerver is not None

    @property
    def port(self) -> int:
        return self._szerver.server_address[1] if self._szerver else 0

    def indit(self, port: int, cim: str = "0.0.0.0") -> None:
        self.leallit()
        szerver = ThreadingHTTPServer((cim, port), _kezelo(self.panel))
        szerver.daemon_threads = True
        self._szerver = szerver
        self._szal = threading.Thread(target=szerver.serve_forever, kwargs={"poll_interval": 0.5},
                                      name="webpanel", daemon=True)
        self._szal.start()

    def leallit(self) -> None:
        szerver, self._szerver = self._szerver, None
        if szerver is None:
            return
        szerver.shutdown()
        szerver.server_close()
        if self._szal is not None:
            self._szal.join(timeout=2)
            self._szal = None


class _Fosszal(QObject):
    kerelem = Signal(object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.kerelem.connect(self._futtat)

    def _futtat(self, csomag) -> None:
        feladat, jovo = csomag
        if not jovo.set_running_or_notify_cancel():
            return
        try:
            jovo.set_result(feladat())
        except BaseException as e:
            jovo.set_exception(e)

    def vegrehajt(self, feladat: Callable):
        if threading.current_thread() is threading.main_thread():
            return feladat()
        jovo: Future = Future()
        self.kerelem.emit((feladat, jovo))
        try:
            return jovo.result(timeout=VALASZ_IDO)
        except FutureTimeout:
            jovo.cancel()
            raise WebHiba(503, "busy", "A program most nem válaszol, próbáld újra.") from None


def _logikai(adat: dict, kulcs: str) -> bool | None:
    if kulcs not in adat:
        return None
    if not isinstance(adat[kulcs], bool):
        raise WebHiba(422, "validation_error", f"A(z) „{kulcs}” mező igen/nem értéket vár.")
    return adat[kulcs]


def _egesz(adat: dict, kulcs: str, also: int, felso: int) -> int | None:
    if kulcs not in adat:
        return None
    ertek = adat[kulcs]
    if isinstance(ertek, bool) or not isinstance(ertek, int) or not also <= ertek <= felso:
        raise WebHiba(422, "validation_error", f"A(z) „{kulcs}” mező {also} és {felso} közötti egész szám.")
    return ertek


class WebMuveletek(_Fosszal):
    def __init__(self, v) -> None:
        super().__init__(v)
        self.v = v

    def naploz(self, szoveg: str) -> None:
        self.v.log(szoveg)

    def _hangok(self) -> list[tuple[str, str, str]]:
        b = self.v.b
        hangok = [("becsengo", "Becsengő", b.hang_becsengo), ("kicsengo", "Kicsengő", b.hang_kicsengo),
                  ("jelzo", "Jelzőcsengő", b.hang_jelzo), ("gong", "Gong", b.hang_gong)]
        return hangok + [(h.ertek, h.nev, h.ertek) for h in sajat_hangok.lista()]

    def statisztika(self, _adat: dict | None = None, _ip: str = "") -> dict:
        if self.v.stat is None:
            raise WebHiba(503, "unavailable", "A statisztika most nem érhető el.")
        ma = date.today()
        return self.v.stat.osszegzes(ma - timedelta(days=6), ma, top=5)

    def allapot(self, _adat: dict | None = None, _ip: str = "") -> dict:
        v, b = self.v, self.v.b
        most = datetime.now()
        a = allapot(b, most)
        hatra = a.hatralevo(most)
        mire = ""
        if a.szakasz is Szakasz.ORA:
            mire = "kicsengetésig"
        elif a.szakasz in (Szakasz.SZUNET, Szakasz.REGGEL):
            mire = "becsengetésig"
        kovetkezo = None
        if a.kovetkezo:
            nap = "ma" if a.kovetkezo.ido.date() == most.date() else f"{a.kovetkezo.ido:%m.%d.}"
            kovetkezo = {"ido": f"{a.kovetkezo.ido:%H:%M}", "nap": nap, "leiras": a.kovetkezo.leiras}
        menetrend = [{"ido": f"{e.ido:%H:%M}", "leiras": e.leiras if e.tipus is not Tipus.ZENE_INDUL else "Szünetzene",
                      "tipus": "csengo" if e.tipus in CSENGOK else e.tipus.name.lower(), "mult": e.ido <= most}
                     for e in v.mai_esemenyek()
                     if e.tipus in CSENGOK or e.tipus in KULONLEGES or e.tipus in (Tipus.BEMONDAS, Tipus.ZENE_INDUL)]
        aktiv = v.szolo_forras()
        ma = date.today().isoformat()
        csend = v.aktiv_csend(most)
        return {
            "ido": most.isoformat(timespec="seconds"),
            "verzio": __version__,
            "cim": b.kijelzo_cim,
            "szakasz": a.cim,
            "csend": {"nev": csend.nev, "ig": csend.ig, "halk": csend.csengo_hangero > 0} if csend else None,
            "hatra_mp": int(hatra.total_seconds()) if hatra is not None and mire else None,
            "hatra_mire": mire,
            "hossz_mp": int((a.vege - a.kezdet).total_seconds()) if mire and a.kezdet and a.vege else None,
            "kovetkezo": kovetkezo,
            "riasztas": v.riasztas,
            "csengo_szol": v.csengo.szol,
            "bemondas_szol": v.bemondo.beszel,
            "zene": {
                "szol": v.zene.szol,
                "cim": v.zene.most_cim if v.zene.szol else "",
                "forras": b.forrasok.index(aktiv) if aktiv is not None else None,
                "kovetkezo": b.forrasok.index(k) if (k := v.kovetkezo_forras()) is not None else None,
                "haladas": {"pozicio": h[0] / 1000, "hossz": h[1] / 1000, "fut": h[2]}
                if (h := v.zene.haladas()) is not None else None,
                "forrasok": [{"index": i, "nev": f.nev, "tipus": f.tipus} for i, f in enumerate(b.forrasok)
                             if f.aktiv],
                "hangero": b.zene_hangero,
                "keveres": b.keveres,
                "blokk": v.musor_blokk.nev if v.musor_blokk else "",
                "sor": self._zenesor() if v.zene.szol else [],
                "most_kert": v.zene.most_kert(),
                "kert_db": len(v.zene.kert_sor()),
                "alap": self._alap_hely(),
            },
            "ma": {
                "csengetes": b.ma_nincs_csengetes != ma,
                "zene": b.ma_nincs_zene != ma,
                "rend": b.kivetelek.get(ma, ""),
                "rendek": [r.nev for r in b.rendek],
            },
            "hangok": [{"azonosito": azon, "nev": nev} for azon, nev, _e in self._hangok()],
            "menetrend": menetrend,
            "sablonok": list(b.bemondas_sablonok),
            "zenekeres": {"aktiv": b.zenekeres, "auto": b.zenekeres_auto,
                          "keresek": [k.admin() for k in v.keresek.fuggo()],
                          "mai": [{**k.admin(), "telefon_tiltva": v.telefon_tiltott(k.eszkoz, k.ip)}
                                  for k in v.keresek.mai()[:MAI_KERESEK]],
                          "tiltott_szamok": [{"azon": t.azon, "cim": t.cim, "ido": t.ido} for t in b.tiltott_szamok],
                          "tiltott_telefonok": [{"kulcs": t.kulcs, "nev": t.nev, "ig": t.ig}
                                                for t in b.tiltott_telefonok if t.ig >= ma]},
        }

    def _zenesor(self) -> list[dict]:
        z = self.v.zene
        darab = max(5, len(z.kert_sor()) + 2)
        return [{"index": i, "cim": cim, "kert": z.szamok[i].kert,
                 "szavazat": z.szamok[i].szavazat} for i, cim in z.kovetkezok(darab)]

    def _alap_hely(self) -> dict | None:
        z = self.v.zene
        alap = z.alap_lista()
        pozicio = z.alap_pozicio()
        sor = next((n for n, (i, _s) in enumerate(alap, start=1) if i == pozicio), None)
        return {"hely": sor, "osszes": len(alap)} if alap else None

    def _riasztas_kozben(self) -> None:
        if self.v.riasztas:
            raise WebHiba(409, "alarm_active", "Riasztás közben ez nem lehetséges.")

    def csengetes(self, adat: dict, ip: str) -> dict:
        self._riasztas_kozben()
        azon = adat.get("hang", "becsengo")
        talalat = next(((nev, ertek) for a, nev, ertek in self._hangok() if a == azon), None)
        if talalat is None:
            raise WebHiba(422, "validation_error", "Ismeretlen csengőhang.")
        nev, ertek = talalat
        self.v.csengetes(ertek, f"{nev}, webpanelről ({ip})")
        return self.allapot()

    def zene_inditas(self, _adat: dict, ip: str) -> dict:
        self._riasztas_kozben()
        if self.v.aktiv_forras() is None:
            raise WebHiba(409, "no_source", "Nincs kiválasztott zeneforrás.")
        self.v.log(f"Webpanel ({ip}): zene indítása")
        self.v.zene_indit()
        return self.allapot()

    def zene_leallitas(self, _adat: dict, ip: str) -> dict:
        self.v.log(f"Webpanel ({ip}): zene leállítása")
        self.v.zene_leallit()
        return self.allapot()

    def zene_kovetkezo(self, _adat: dict, ip: str) -> dict:
        if self.v.zene.szol:
            self.v.log(f"Webpanel ({ip}): következő szám")
            self.v.zene.kovetkezo()
        return self.allapot()

    def zene_ugras(self, adat: dict, ip: str) -> dict:
        self._riasztas_kozben()
        szamok = self.v.zene.szamok
        index = _egesz(adat, "index", 0, max(0, len(szamok) - 1))
        cim = adat.get("cim")
        if index is None or not isinstance(cim, str):
            raise WebHiba(422, "validation_error", "Hiányzik a szám sorszáma vagy címe.")
        if not self.v.zene.szol or not szamok or szamok[index].cim != cim:
            raise WebHiba(409, "queue_changed", "Közben változott a lejátszási sor, frissítsd az oldalt.")
        self.v.log(f"Webpanel ({ip}): ugrás – {cim}")
        self.v.zene.ugras(index)
        return self.allapot()

    def zene_keveres(self, _adat: dict, ip: str) -> dict:
        if not self.v.keveres_most():
            raise WebHiba(409, "cannot_shuffle", "Most nincs mit összekeverni (Spotify vagy túl rövid a sor).")
        self.v.log(f"Webpanel ({ip}): keverés most")
        return self.allapot()

    def zene_allitas(self, adat: dict, ip: str) -> dict:
        b = self.v.b
        forras = _egesz(adat, "forras", 0, max(0, len(b.forrasok) - 1))
        hangero = _egesz(adat, "hangero", 0, 100)
        kovetkezo = _egesz(adat, "kovetkezo", -1, max(0, len(b.forrasok) - 1))
        keveres = _logikai(adat, "keveres")
        if keveres is not None and keveres != b.keveres:
            self.v.log(f"Webpanel ({ip}): keverés {'be' if keveres else 'ki'}")
            self.v.keveres_allitas(keveres)
        if forras is not None:
            if not b.forrasok or not b.forrasok[forras].aktiv:
                raise WebHiba(422, "validation_error", "Ez a zeneforrás nem választható.")
            self.v.log(f"Webpanel ({ip}): zeneforrás – {b.forrasok[forras].nev}")
            self.v.forras_valtas(forras)
        if kovetkezo is not None:
            if kovetkezo >= 0 and not b.forrasok[kovetkezo].aktiv:
                raise WebHiba(422, "validation_error", "Ez a zeneforrás nem választható.")
            self.v.kovetkezo_valasztas(kovetkezo)
        if hangero is not None and hangero != b.zene_hangero:
            b.zene_hangero = hangero
            self.v.zene.hangero(hangero)
            self.v.mentes_kesobb()
            self.v.frissult.emit()
        return self.allapot()

    def bemondas(self, adat: dict, ip: str) -> dict:
        self._riasztas_kozben()
        szoveg = adat.get("szoveg")
        gong = _logikai(adat, "gong")
        if not isinstance(szoveg, str) or not szoveg.strip():
            raise WebHiba(422, "validation_error", "Írd be, mit olvasson fel a rendszer.")
        if len(szoveg) > MAX_BEMONDAS:
            raise WebHiba(422, "validation_error", f"A bemondás legfeljebb {MAX_BEMONDAS} karakter lehet.")
        self.v.log(f"Webpanel ({ip}): bemondás")
        self.v.gyors_bemondas(szoveg.strip(), True if gong is None else gong)
        return self.allapot()

    def bemondas_leallitas(self, _adat: dict, ip: str) -> dict:
        self.v.log(f"Webpanel ({ip}): bemondás leállítása")
        self.v.bemondas_leallit()
        return self.allapot()

    def sablonok_mentese(self, adat: dict, ip: str) -> dict:
        sablonok = adat.get("sablonok")
        if not isinstance(sablonok, list) or len(sablonok) > MAX_SABLON:
            raise WebHiba(422, "validation_error", f"Legfeljebb {MAX_SABLON} sablon lehet.")
        tiszta: list[str] = []
        for s in sablonok:
            if not isinstance(s, str) or not s.strip() or len(s) > MAX_BEMONDAS:
                raise WebHiba(422, "validation_error",
                              f"Minden sablon 1–{MAX_BEMONDAS} karakteres szöveg legyen.")
            if s.strip() not in tiszta:
                tiszta.append(s.strip())
        self.v.b.bemondas_sablonok = tiszta
        self.v.log(f"Webpanel ({ip}): bemondás-sablonok módosítva")
        self.v.mentes()
        return self.allapot()

    def csend_inditas(self, adat: dict, ip: str) -> dict:
        self._riasztas_kozben()
        perc = _egesz(adat, "perc", *CSEND_PERC)
        hangero = _egesz(adat, "hangero", 0, 100)
        if perc is None:
            raise WebHiba(422, "validation_error", "Add meg, hány percig tartson a csendes időszak.")
        if self.v.aktiv_csend() is not None:
            raise WebHiba(409, "quiet_active", "Már tart egy csendes időszak.")
        try:
            self.v.log(f"Webpanel ({ip}): csendes időszak indítása {perc} percre")
            self.v.csend_most(perc, hangero or 0, "Csendes időszak (webpanelről)")
        except ValueError as e:
            raise WebHiba(409, "too_late", str(e)) from None
        return self.allapot()

    def csend_leallitas(self, _adat: dict, ip: str) -> dict:
        if not self.v.csend_vege():
            raise WebHiba(409, "no_quiet", "Most nincs csendes időszak.")
        self.v.log(f"Webpanel ({ip}): csendes időszak befejezése")
        return self.allapot()

    def tartalek_eletjel(self, _adat: dict, _ip: str) -> dict:
        return eletjel(self.v.b, self.v.tartalek.allapot.atvett, self.v.riasztas)

    def tartalek_beallitasok(self, _adat: dict, _ip: str) -> dict:
        if self.v.b.tartalek_mod != "fo":
            raise WebHiba(409, "not_main", "Ez nem a fő gép.")
        return szinkron_adat(self.v.b)

    def zenekeres_allapot(self, _adat: dict, _ip: str, eszkoz: str) -> dict:
        b = self.v.b
        return {"aktiv": zenekeres_nyitva(b), "uzemszunet": b.zenekeres_uzemszunet, "auto": b.zenekeres_auto,
                "cim": b.kijelzo_cim, "napi": b.zenekeres_napi,
                "maradek": self.v.keresek.maradek(eszkoz, b.zenekeres_napi), "max_perc": b.zenekeres_max_perc,
                "min_mp": b.zenekeres_min_mp, "tiltva": self.v.telefon_tiltott(eszkoz),
                "sajat": [k.nyilvanos() for k in self.v.keresek.sajat(eszkoz)]}

    def zenekeres_kuldes(self, adat: dict, ip: str, eszkoz: str) -> dict:
        szoveg, nev = adat.get("szoveg", ""), adat.get("nev", "")
        if not isinstance(szoveg, str) or not isinstance(nev, str):
            raise WebHiba(422, "validation_error", "Hibás kérés.")
        self.v.zenekeres_uj(szoveg, nev, eszkoz, ip)
        return self.zenekeres_allapot(adat, ip, eszkoz)

    def zenekeres_dontes(self, adat: dict, ip: str) -> dict:
        azon = adat.get("azon")
        elfogad = _logikai(adat, "elfogad")
        if not isinstance(azon, str) or elfogad is None:
            raise WebHiba(422, "validation_error", "Hiányzik a kérés azonosítója vagy a döntés.")
        self.v.zenekeres_dontes(azon, elfogad, f"webpanel, {ip}")
        return self.allapot()

    @staticmethod
    def _szoveg_mezo(adat: dict, mezo: str) -> str:
        ertek = adat.get(mezo)
        if not isinstance(ertek, str) or not ertek:
            raise WebHiba(422, "validation_error", "Hiányzik a művelet azonosítója.")
        return ertek

    def zenekeres_levetel(self, adat: dict, ip: str) -> dict:
        self.v.zenekeres_levesz(self._szoveg_mezo(adat, "azon"), f"webpanel, {ip}")
        return self.allapot()

    def zenekeres_szam_tiltas(self, adat: dict, ip: str) -> dict:
        self.v.zenekeres_szam_tiltas(self._szoveg_mezo(adat, "azon"), f"webpanel, {ip}")
        return self.allapot()

    def zenekeres_telefon_tiltas(self, adat: dict, ip: str) -> dict:
        self.v.zenekeres_telefon_tiltas(self._szoveg_mezo(adat, "azon"), f"webpanel, {ip}")
        return self.allapot()

    def zenekeres_ip_tiltas(self, adat: dict, ip: str) -> dict:
        self.v.zenekeres_ip_tiltas(self._szoveg_mezo(adat, "azon"), f"webpanel, {ip}")
        return self.allapot()

    def zenekeres_telefon_feloldas(self, adat: dict, ip: str) -> dict:
        self.v.telefon_feloldas(self._szoveg_mezo(adat, "kulcs"), f"webpanel, {ip}")
        return self.allapot()

    def zene_tiltas(self, _adat: dict, ip: str) -> dict:
        self.v.most_szolo_tiltasa(f"webpanel, {ip}")
        return self.allapot()

    def zene_tiltas_feloldas(self, adat: dict, ip: str) -> dict:
        self.v.szam_feloldas(self._szoveg_mezo(adat, "azon"), f"webpanel, {ip}")
        return self.allapot()

    def riasztas_inditas(self, _adat: dict, ip: str) -> dict:
        self.v.log(f"Webpanel ({ip}): riasztás indítása")
        self.v.riasztas_indit()
        return self.allapot()

    def riasztas_leallitas(self, _adat: dict, ip: str) -> dict:
        self.v.log(f"Webpanel ({ip}): riasztás leállítása")
        self.v.riasztas_leallit()
        return self.allapot()

    def ma_allitas(self, adat: dict, ip: str) -> dict:
        b = self.v.b
        csengetes = _logikai(adat, "csengetes")
        zene = _logikai(adat, "zene")
        rend = adat.get("rend")
        if rend is not None and (not isinstance(rend, str) or (rend and b.rend(rend) is None)):
            raise WebHiba(422, "validation_error", "Ismeretlen csengetési rend.")
        if csengetes is not None:
            self.v.log(f"Webpanel ({ip}): mai csengetés {'be' if csengetes else 'ki'}")
            self.v.ma_kapcsolo("ma_nincs_csengetes", not csengetes)
        if zene is not None:
            self.v.log(f"Webpanel ({ip}): mai szünetzene {'be' if zene else 'ki'}")
            self.v.ma_kapcsolo("ma_nincs_zene", not zene)
        if rend is not None:
            self.v.log(f"Webpanel ({ip}): mai rend módosítása")
            self.v.ma_rend(rend)
        self.v.frissult.emit()
        return self.allapot()


class WebPanel:
    def __init__(self, v) -> None:
        self.v = v
        self.muveletek = WebMuveletek(v)
        self.panel = Panel(self.muveletek, lambda: v.b.web_jelszo,
                           kulcs=lambda: v.b.tartalek_kulcs if v.b.tartalek_mod else "")
        self.szerver = WebSzerver(self.panel)
        self._jelszo: str | None = None
        self.hiba = ""

    @property
    def fut(self) -> bool:
        return self.szerver.fut

    def cimek(self) -> list[str]:
        if not self.fut:
            return []
        port = "" if self.szerver.port == 80 else f":{self.szerver.port}"
        cimek = [f"http://{rendszer.ip_cim()}{port}"]
        if rendszer.kozgazfm_os() is not None:
            cimek.append(f"http://{socket.gethostname()}.local{port}")
        return cimek

    def keres_cim(self) -> str:
        if self.v.b.zenekeres_oldal.strip():
            return self.v.b.zenekeres_oldal.strip()
        if self.v.keres_szerver.beallitva:
            return self.v.keres_szerver.oldal()
        cimek = self.cimek()
        return f"{cimek[0]}/keres" if cimek else ""

    def alkalmaz(self) -> None:
        b = self.v.b
        if b.web_jelszo != self._jelszo:
            if self._jelszo is not None:
                self.panel.munkamenetek.urit()
            self._jelszo = b.web_jelszo
        if not ((b.web_panel and b.web_jelszo) or (b.tartalek_mod and b.tartalek_kulcs)):
            if self.fut:
                self.leallit()
                self.v.log("Webpanel leállítva")
            self.hiba = ""
            return
        if self.fut and self.szerver.port == b.web_port:
            return
        try:
            self.szerver.indit(b.web_port)
        except OSError as e:
            self.hiba = f"A webpanel portja ({b.web_port}) nem használható: {e.strerror or e}."
            self.v.log(f"HIBA: a webpanel nem indult el – {self.hiba}")
            return
        self.hiba = ""
        self.v.log(f"Webpanel elindult: {', '.join(self.cimek())}")

    def leallit(self) -> None:
        self.szerver.leallit()
