__lazy_modules__ = [
    "PySide6.QtCore",
    "PySide6.QtWidgets",
    "kozgaz_fm.plakat",
    "kozgaz_fm.ui.elemek",
    "kozgaz_fm.ui.qr",
    "kozgaz_fm.ui.tema",
    "kozgaz_fm.vezerlo",
    "kozgaz_fm.zenekeres",
    "kozgaz_fm.zenekeres_szerver",
]

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QFileDialog,
    QGridLayout,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPlainTextEdit,
    QSpinBox,
)

from kozgaz_fm.plakat import zenekeres_plakat
from kozgaz_fm.ui.elemek import Kartya, cimke, gomb, kapcsolo, sor
from kozgaz_fm.ui.qr import qr_pixmap, qr_png
from kozgaz_fm.ui.tema import SZIN, ikon
from kozgaz_fm.vezerlo import Vezerlo
from kozgaz_fm.zenekeres import UZEMSZUNET, KeresHiba, szam_cim
from kozgaz_fm.zenekeres_szerver import SzerverHiba, szerver_cim

QR_MERET = 180


class ZenekeresKartya(Kartya):
    def __init__(self, v: Vezerlo) -> None:
        super().__init__("Zenekérés diákoktól")
        self.v = v
        b = v.b
        self.add(cimke("A diákok telefonról kérhetnek számot a QR-kóddal (a folyosói kijelzőn és a nyomtatható "
                       "plakáton is rajta van). Automatikus módban az ellenőrzött szám azonnal a sorba kerül; amit "
                       "nem sikerült ellenőrizni, az itt vár jóváhagyásra. Zenekérő szerverrel a telefonok "
                       "mobilnetről is elérik az oldalt; nélküle csak az iskolai hálózatról, a webes vezérlésen át.",
                       "halvany", sortores=True))
        self.be = kapcsolo("Zenekérés bekapcsolása", b.zenekeres)
        self.be.toggled.connect(self._bekapcsol)
        self.karbantartas = gomb("Karbantartás", tipp="A kérőoldal kiírja: karbantartás miatt jelenleg nem elérhető")
        self.terheles = gomb("Túlterheltség", tipp="A kérőoldal kiírja: túlterheltség miatt jelenleg nem elérhető")
        for g, ok in ((self.karbantartas, "karbantartas"), (self.terheles, "terheles")):
            g.setCheckable(True)
            g.setChecked(b.zenekeres_uzemszunet == ok)
            g.clicked.connect(lambda be, ok=ok: self._uzemszunet(ok if be else ""))
        self.auto = kapcsolo("Automatikus hozzáadás jóváhagyás nélkül", b.zenekeres_auto,
                             "A cím-, korhatár- és dalszöveg-szűrőn átment szám azonnal a lejátszási sorba kerül")
        self.auto.toggled.connect(lambda e: self._allit("zenekeres_auto", e))
        self.napi = QSpinBox(minimum=1, maximum=20, suffix=" szám")
        self.napi.setValue(b.zenekeres_napi)
        self.napi.valueChanged.connect(lambda e: self._allit("zenekeres_napi", e))
        self.max_perc = QSpinBox(minimum=2, maximum=15, suffix=" perc")
        self.max_perc.setValue(b.zenekeres_max_perc)
        self.max_perc.valueChanged.connect(lambda e: self._allit("zenekeres_max_perc", e))
        self.min_mp = QSpinBox(minimum=0, maximum=300, singleStep=10, suffix=" mp")
        self.min_mp.setValue(b.zenekeres_min_mp)
        self.min_mp.valueChanged.connect(lambda e: self._allit("zenekeres_min_mp", e))
        self.tiltott = QPlainTextEdit("\n".join(b.zenekeres_tiltott))
        self.tiltott.setPlaceholderText("Soronként egy tiltott szó vagy előadó")
        self.tiltott.setMaximumHeight(90)
        self._tiltott_mento = QTimer(self)
        self._tiltott_mento.setSingleShot(True)
        self._tiltott_mento.setInterval(800)
        self._tiltott_mento.timeout.connect(self._tiltott_mentes)
        self.tiltott.textChanged.connect(self._tiltott_mento.start)
        self.szerver = QLineEdit(b.zenekeres_szerver)
        self.szerver.setPlaceholderText("pl. https://zene.iskola.hu – üresen az iskolai hálózaton át")
        self.szerver.editingFinished.connect(self._szerver_mentes)
        self.kulcs = QLineEdit(b.zenekeres_szerver_kulcs)
        self.kulcs.setEchoMode(QLineEdit.EchoMode.Password)
        self.kulcs.setPlaceholderText("A szerver telepítésekor megadott titkos kulcs")
        self.kulcs.editingFinished.connect(self._szerver_mentes)
        self.szerver_allapot = cimke("", "halvany", sortores=True)
        self.oldal = QLineEdit(b.zenekeres_oldal)
        self.oldal.setPlaceholderText("pl. https://botirocky.github.io/kozgaz-fm/ – üresen a szerver címe")
        self.oldal.editingFinished.connect(self._oldal_mentes)
        self.mp3 = kapcsolo("Elfogadott kért számok mentése MP3-ként", b.zenekeres_mp3,
                            "Minden elfogadott kért szám MP3-ként a megadott mappába kerül (a címe lesz a fájlnév)")
        self.mp3.toggled.connect(lambda e: self._allit("zenekeres_mp3", e))
        self.ejjel = kapcsolo("Kért számok törlése minden éjjel", b.zenekeres_ejjeli_torles,
                              "Éjfélkor kiürül a kérések sora, másnap újra kell kérni")
        self.ejjel.toggled.connect(lambda e: self._allit("zenekeres_ejjeli_torles", e))
        self.mp3_mappa = QLineEdit(str(v.kert_mp3_mappa()))
        self.mp3_mappa.editingFinished.connect(
            lambda: self._allit("zenekeres_mp3_mappa", self.mp3_mappa.text().strip()))
        mp3_valaszt = gomb("Mappa…", tipp="Hova kerüljenek a kért számok")
        mp3_valaszt.clicked.connect(self._mp3_mappa_valaszt)
        racs = QGridLayout()
        racs.setVerticalSpacing(10)
        racs.addWidget(cimke("Naponta ennyit kérhet egy telefon:"), 0, 0)
        racs.addWidget(self.napi, 0, 1)
        racs.addWidget(cimke("A kért szám legfeljebb:"), 1, 0)
        racs.addWidget(self.max_perc, 1, 1)
        racs.addWidget(cimke("A kért szám legalább:"), 2, 0)
        racs.addWidget(self.min_mp, 2, 1)
        racs.addWidget(cimke("Tiltólista (cím, előadó, szó):"), 3, 0, 1, 2)
        racs.addWidget(self.tiltott, 4, 0, 1, 2)
        racs.addWidget(cimke("Zenekérő szerver:"), 5, 0, 1, 2)
        racs.addWidget(self.szerver, 6, 0, 1, 2)
        racs.addWidget(cimke("Szerver kulcsa:"), 7, 0, 1, 2)
        racs.addWidget(self.kulcs, 8, 0, 1, 2)
        racs.addWidget(self.szerver_allapot, 9, 0, 1, 2)
        racs.addWidget(cimke("Kérő oldal címe (QR-kód, plakát, kijelző):"), 10, 0, 1, 2)
        racs.addWidget(self.oldal, 11, 0, 1, 2)
        racs.addWidget(self.mp3, 12, 0, 1, 2)
        racs.addLayout(sor(self.mp3_mappa, mp3_valaszt), 13, 0, 1, 2)
        racs.addWidget(self.ejjel, 14, 0, 1, 2)
        racs.setColumnStretch(0, 1)
        self.qr = cimke()
        self.qr.setFixedSize(QR_MERET, QR_MERET)
        self.qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cim = cimke("", "halvany")
        self.cim.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.qr_mentes = gomb("QR-kód mentése", "le", tipp="Nagy felbontású PNG")
        self.qr_mentes.clicked.connect(self._qr_mentes)
        self.plakat = gomb("Plakát (PDF)", "le", tipp="Nyomtatható A4-es plakát a QR-kóddal és a tudnivalókkal")
        self.plakat.clicked.connect(self._plakat_mentes)
        bal = QGridLayout()
        bal.addWidget(self.be, 0, 0)
        bal.addWidget(self.auto, 1, 0)
        bal.addLayout(sor(cimke("Kérőoldal szüneteltetése:"), self.karbantartas, self.terheles, None), 2, 0)
        bal.addLayout(racs, 3, 0)
        bal.addWidget(self.qr, 0, 1, 4, 1, Qt.AlignmentFlag.AlignTop)
        bal.setColumnStretch(0, 1)
        bal.setHorizontalSpacing(24)
        self.add(bal)
        self.add(sor(self.cim, None, self.qr_mentes, self.plakat))
        self.szam = QLineEdit()
        self.szam.setPlaceholderText("Egy konkrét szám címe vagy YouTube-linkje")
        szam_qr = gomb("A szám QR-kódja", "le", tipp="Ezt beolvasva a telefon rögtön kéri ezt a számot")
        szam_qr.clicked.connect(self._szam_qr_mentes)
        self.add(sor(self.szam, szam_qr))
        self.lista = QListWidget()
        self.lista.setMinimumHeight(150)
        self.lista.itemDoubleClicked.connect(lambda _: self._dont(True))
        elfogad = gomb("Elfogadás", "pipa", "fo", "A szám a szünetzene következő helyére kerül")
        elfogad.clicked.connect(lambda: self._dont(True))
        elutasit = gomb("Elutasítás", "kuka")
        elutasit.clicked.connect(lambda: self._dont(False))
        self.add(cimke("Jóváhagyásra váró kérések", "alcim"))
        self.add(self.lista)
        self.add(sor(elfogad, elutasit, None))
        v.keresek_valtoztak.connect(self.frissit)
        v.frissult.connect(self._cim_frissit)
        v.keres_szerver.valtozott.connect(self._szerver_frissit)
        self._utolso_cim: str | None = None
        self.frissit()
        self._szerver_frissit()

    def _allit(self, mezo: str, ertek) -> None:
        setattr(self.v.b, mezo, ertek)
        self.v.mentes_kesobb()

    def _uzemszunet(self, ok: str) -> None:
        self.v.b.zenekeres_uzemszunet = ok
        self.karbantartas.setChecked(ok == "karbantartas")
        self.terheles.setChecked(ok == "terheles")
        self.v.log(f"Zenekérés: {UZEMSZUNET[ok]}" if ok else "Zenekérés: újra elérhető")
        self.v.mentes()

    def _bekapcsol(self, be: bool) -> None:
        self.v.b.zenekeres = be
        self.v.log(f"Zenekérés {'bekapcsolva' if be else 'kikapcsolva'}")
        self.v.mentes()
        if be and not self.v.web.fut and not self.v.keres_szerver.beallitva:
            QMessageBox.information(self, "Zenekérés", "A zenekéréshez kapcsold be a webes vezérlést is "
                                    "(Beállítások → Webes vezérlés), különben a telefonok nem érik el a gépet.")
        self.frissit()

    def _tiltott_mentes(self) -> None:
        self.v.b.zenekeres_tiltott = [s.strip() for s in self.tiltott.toPlainText().splitlines() if s.strip()]
        self.v.mentes_kesobb()

    def _cim_frissit(self) -> None:
        cim = self.v.web.keres_cim() if self.v.b.zenekeres else ""
        if cim == self._utolso_cim:
            return
        self._utolso_cim = cim
        self.qr_mentes.setEnabled(bool(cim))
        self.plakat.setEnabled(bool(cim))
        if cim:
            self.qr.setPixmap(qr_pixmap(cim, QR_MERET))
            self.cim.setText(f"Kérés oldala: <b>{cim}</b>")
        else:
            self.qr.clear()
            self.qr.setText("")
            self.cim.setText("" if self.v.b.zenekeres and (self.v.web.fut or self.v.keres_szerver.beallitva) else
                             "A QR-kód a zenekérés bekapcsolása után jelenik meg (szerver nélkül a webes "
                             "vezérlés is kell).")

    def _oldal_mentes(self) -> None:
        cim = self.oldal.text().strip()
        if cim and not cim.startswith(("http://", "https://")):
            QMessageBox.warning(self, "Zenekérés", "A kérő oldal címe http:// vagy https:// kezdetű legyen.")
            return
        if cim == self.v.b.zenekeres_oldal:
            return
        self.v.b.zenekeres_oldal = cim
        self.v.log(f"Zenekérő oldal: {cim or 'alapértelmezett'}")
        self.v.mentes()
        self._cim_frissit()

    def _mp3_mappa_valaszt(self) -> None:
        mappa = QFileDialog.getExistingDirectory(self, "Kért számok mappája", self.mp3_mappa.text())
        if mappa:
            self.mp3_mappa.setText(mappa)
            self._allit("zenekeres_mp3_mappa", mappa)

    def _szerver_mentes(self) -> None:
        b = self.v.b
        try:
            cim = szerver_cim(self.szerver.text())
        except SzerverHiba as e:
            QMessageBox.warning(self, "Zenekérés", str(e))
            return
        kulcs = self.kulcs.text().strip()
        if cim == b.zenekeres_szerver and kulcs == b.zenekeres_szerver_kulcs:
            return
        self.szerver.setText(cim)
        b.zenekeres_szerver, b.zenekeres_szerver_kulcs = cim, kulcs
        self.v.log(f"Zenekérő szerver: {cim or 'nincs (iskolai hálózat)'}")
        self.v.mentes()
        self.v.keres_szerver.ujraindit()
        self._cim_frissit()

    def _szerver_frissit(self) -> None:
        sz = self.v.keres_szerver
        if not sz.beallitva:
            szoveg = "Nincs szerver: a kérések az iskolai hálózaton, a webes vezérlésen át érkeznek."
        elif self.v.tartalek.passziv:
            szoveg = "Tartalékgép: a szerverrel csak átvétel után kapcsolódik."
        elif sz.hiba:
            szoveg = f"<span style='color:{SZIN['hiba']}'>{sz.hiba}</span>"
        elif sz.utolso:
            szoveg = f"<span style='color:{SZIN['szol']}'>Kapcsolódva</span> · utolsó egyeztetés {sz.utolso:%H:%M:%S}"
        else:
            szoveg = "Kapcsolódás…"
        self.szerver_allapot.setText(szoveg)

    def frissit(self) -> None:
        self._cim_frissit()
        kijelolt = self._kijelolt()
        self.lista.clear()
        for k in self.v.keresek.fuggo():
            hossz = f"{k.hossz // 60}:{k.hossz % 60:02d}" if k.hossz else ""
            reszletek = " · ".join(x for x in (k.ido.strftime("%H:%M"), k.nev, hossz, f"kérés: „{k.szoveg}”",
                                               k.megjegyzes) if x)
            szoveg = "Keresés a YouTube-on…" if k.allapot == "kereses" else k.cim
            elem = QListWidgetItem(ikon("youtube", SZIN["szoveg"]), f"{szoveg}\n{reszletek}")
            elem.setData(Qt.ItemDataRole.UserRole, k.azon)
            if k.allapot == "kereses":
                elem.setForeground(Qt.GlobalColor.gray)
            self.lista.addItem(elem)
            if k.azon == kijelolt:
                self.lista.setCurrentItem(elem)
        if not self.lista.count():
            self.lista.addItem("Nincs jóváhagyásra váró kérés.")

    def _kijelolt(self) -> str | None:
        elem = self.lista.currentItem()
        return elem.data(Qt.ItemDataRole.UserRole) if elem else None

    def _dont(self, elfogad: bool) -> None:
        azon = self._kijelolt()
        if not azon:
            return
        try:
            self.v.zenekeres_dontes(azon, elfogad, "a programból")
        except KeresHiba as e:
            QMessageBox.warning(self, "Zenekérés", str(e))

    def _szam_qr_mentes(self) -> None:
        try:
            cim = szam_cim(self.v.web.keres_cim(), self.szam.text())
        except KeresHiba as e:
            QMessageBox.warning(self, "Zenekérés", str(e))
            return
        ut, _ = QFileDialog.getSaveFileName(self, "A szám QR-kódja", "szam-qr.png", "PNG-kép (*.png)")
        if ut:
            with open(ut, "wb") as f:
                f.write(qr_png(cim, 24))

    def _plakat_mentes(self) -> None:
        cim = self.v.web.keres_cim()
        if not cim:
            return
        ut, _ = QFileDialog.getSaveFileName(self, "Zenekérés plakát", "zenekeres-plakat.pdf", "PDF (*.pdf)")
        if ut:
            zenekeres_plakat(ut, cim, self.v.b.kijelzo_cim or "Közgáz FM")

    def _qr_mentes(self) -> None:
        cim = self.v.web.keres_cim()
        if not cim:
            return
        ut, _ = QFileDialog.getSaveFileName(self, "QR-kód mentése", "zenekeres-qr.png", "PNG-kép (*.png)")
        if ut:
            with open(ut, "wb") as f:
                f.write(qr_png(cim, 24))
