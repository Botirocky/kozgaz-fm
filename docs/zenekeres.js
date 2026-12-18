"use strict";

const SZERVER = "https://kozgazfm-zenekeres.kozgazfm-zenekeres-worker.workers.dev";
const API = `${SZERVER}/api/zenekeres`;
const FOLYAMATBAN = ["kereses", "varakozik", "elfogadva"];
const MAX_POTTY = 8;

const hexa = (puffer) => Array.from(new Uint8Array(puffer), (b) => b.toString(16).padStart(2, "0")).join("");

function eszkozAzon() {
  let azon = "";
  try { azon = localStorage.getItem("kfm-eszkoz") || ""; } catch { azon = ""; }
  if (!/^[0-9a-f]{64}$/.test(azon)) azon = (document.cookie.match(/(?:^|; )kfm-eszkoz=([0-9a-f]{64})/) || [])[1] || "";
  if (!/^[0-9a-f]{64}$/.test(azon)) azon = hexa(crypto.getRandomValues(new Uint8Array(32)));
  try { localStorage.setItem("kfm-eszkoz", azon); } catch { }
  document.cookie = `kfm-eszkoz=${azon}; max-age=31536000; path=/; SameSite=Lax; Secure`;
  return azon;
}

function rajzJel() {
  const jelek = [];
  try {
    const v = document.createElement("canvas");
    v.width = 240;
    v.height = 60;
    const c = v.getContext("2d");
    c.textBaseline = "top";
    c.font = "16px Arial";
    c.fillStyle = "#f60";
    c.fillRect(100, 1, 62, 20);
    c.fillStyle = "#069";
    c.fillText("Közgáz FM ✓ 🎵 Ωπ", 2, 15);
    c.fillStyle = "rgba(102, 204, 0, 0.7)";
    c.fillText("Közgáz FM ✓ 🎵 Ωπ", 4, 17);
    jelek.push(v.toDataURL());
  } catch { jelek.push("-"); }
  try {
    const gl = document.createElement("canvas").getContext("webgl");
    const info = gl && gl.getExtension("WEBGL_debug_renderer_info");
    jelek.push(info ? `${gl.getParameter(info.UNMASKED_VENDOR_WEBGL)}|${gl.getParameter(info.UNMASKED_RENDERER_WEBGL)}` : "-");
  } catch { jelek.push("-"); }
  return jelek;
}

let ujjlenyomat = null;
function ujjAzon() {
  if (!ujjlenyomat) {
    const n = navigator;
    const adat = [n.userAgent, (n.languages || []).join(","), n.platform, n.hardwareConcurrency, n.deviceMemory, n.maxTouchPoints,
      screen.width, screen.height, screen.colorDepth, devicePixelRatio, Intl.DateTimeFormat().resolvedOptions().timeZone,
      ...rajzJel()].join("§");
    ujjlenyomat = crypto.subtle.digest("SHA-256", new TextEncoder().encode(adat)).then(hexa).catch(() => "");
  }
  return ujjlenyomat;
}
const ROBOT_KULCS = "0x4AAAAAAGq7BBeaRa1GWhf4";
let robotWidget = null;
function robotIndit() {
  if (robotWidget !== null) return;
  if (!window.turnstile) {
    setTimeout(robotIndit, 300);
    return;
  }
  robotWidget = window.turnstile.render("#robot", { sitekey: ROBOT_KULCS, language: "hu", theme: "auto" });
}
function robotToken() {
  const token = robotWidget !== null ? window.turnstile.getResponse(robotWidget) : "";
  if (!token) throw new Error("Előbb pipáld ki, hogy nem vagy robot.");
  return token;
}
const $ = (id) => document.getElementById(id);
const ido = (mp) => `${Math.floor(mp / 60)}:${String(mp % 60).padStart(2, "0")}`;
let uzenetIdozito = null;
let idozito = null;
let autoMod = false;
let betoltve = false;
let sajatKulcs = "";
let sorKulcs = "";

function elem(nev, osztaly, szoveg) {
  const e = document.createElement(nev);
  if (osztaly) e.className = osztaly;
  if (szoveg !== undefined) e.textContent = szoveg;
  return e;
}

async function keres(metodus, adat) {
  const ujj = await ujjAzon();
  const opciok = { method: metodus, headers: { "X-Kozgaz-FM": "1", "X-Kozgaz-FM-Eszkoz": eszkozAzon() }, credentials: "omit", cache: "no-store" };
  if (ujj) opciok.headers["X-Kozgaz-FM-Ujj"] = ujj;
  if (metodus === "POST") {
    opciok.headers["X-Kozgaz-FM-Robot"] = robotToken();
    window.turnstile.reset(robotWidget);
  }
  if (adat !== undefined) {
    opciok.headers["Content-Type"] = "application/json";
    opciok.body = JSON.stringify(adat);
  }
  let valasz;
  try {
    valasz = await fetch(API, opciok);
  } catch {
    throw new Error("Az iskolarádió szervere most nem érhető el. Próbáld újra később.");
  }
  let tartalom = null;
  try {
    tartalom = await valasz.json();
  } catch {
    tartalom = null;
  }
  if (valasz.ok) return tartalom ? tartalom.data : null;
  throw new Error(tartalom && tartalom.error ? tartalom.error.message : `Hiba (${valasz.status})`);
}

function uzenet(szoveg, hibas = false) {
  const doboz = $("uzenet");
  doboz.textContent = szoveg;
  doboz.classList.toggle("hibas", hibas);
  doboz.classList.add("latszik");
  clearTimeout(uzenetIdozito);
  uzenetIdozito = setTimeout(() => doboz.classList.remove("latszik"), hibas ? 6000 : 3500);
}

function allapotSzoveg(k) {
  if (k.ok) return `${k.allapot_nev}: ${k.ok}`;
  if (k.hely === 1) return "Következő szám";
  if (k.hely > 1) return `${k.hely}. a sorban`;
  return k.allapot_nev;
}

function sajatElem(k) {
  const li = elem("li", `keres ${k.allapot}`);
  const fej = elem("div", "keres-fej");
  fej.append(elem("strong", "", k.cim || k.szoveg), elem("time", "", k.ido));
  const allapot = elem("p", "keres-allapot");
  const jel = elem("span", k.allapot === "szol" ? "hangsav" : "jel");
  jel.setAttribute("aria-hidden", "true");
  if (k.allapot === "szol") jel.append(elem("i"), elem("i"), elem("i"));
  allapot.append(jel, elem("span", "", allapotSzoveg(k)));
  li.append(fej, allapot);
  return li;
}

async function szavaz(gomb, azon) {
  if (gomb.getAttribute("aria-busy") === "true") return;
  gomb.setAttribute("aria-busy", "true");
  try {
    megjelenit(await keres("POST", { szavaz: azon }));
  } catch (e) {
    uzenet(e.message, true);
    gomb.removeAttribute("aria-busy");
  }
}

function sorElem(k) {
  const li = elem("li", "sor-elem");
  const hely = elem("span", "hely", k.hely ? `${k.hely}.` : "–");
  if (!k.hely) hely.setAttribute("aria-hidden", "true");
  const cim = elem("strong", "", k.cim);
  li.append(hely, cim);
  if (k.sajat) {
    const sajat = elem("span", "sajat-jelzo");
    sajat.append(elem("span", "sajat-szam", String(k.szavazat)), elem("span", "", "a tiéd"));
    sajat.setAttribute("role", "img");
    sajat.setAttribute("aria-label", `A te kérésed, ${k.szavazat} szavazat`);
    li.append(sajat);
    return li;
  }
  const gomb = elem("button", `szavaz${k.szavaztam ? " aktiv" : ""}`);
  gomb.type = "button";
  gomb.dataset.azon = k.azon;
  const nyil = elem("span", "nyil");
  nyil.setAttribute("aria-hidden", "true");
  gomb.append(nyil, elem("span", "", String(k.szavazat)));
  gomb.setAttribute("aria-pressed", String(k.szavaztam));
  gomb.setAttribute("aria-label", `${k.szavaztam ? "Már szavaztál rá" : "Szavazok rá"}: ${k.cim}, ${k.szavazat} szavazat`);
  if (k.szavaztam) gomb.setAttribute("aria-disabled", "true");
  else gomb.addEventListener("click", () => szavaz(gomb, k.azon));
  li.append(gomb);
  return li;
}

const UZEMSZUNET = {
  karbantartas: "Karbantartás miatt a zenekérés jelenleg nem elérhető. Nézz vissza később!",
  terheles: "Túlterheltség miatt a zenekérés jelenleg nem elérhető. Nézz vissza később!",
};

function megjelenit(a) {
  betoltve = true;
  $("betolt").hidden = true;
  $("hiba").hidden = true;
  $("kapcsolat").hidden = true;
  $("cim").textContent = a.cim || "Közgáz FM";
  autoMod = a.auto;
  $("leiras").textContent = a.auto
    ? "Ha a szám rendben van, magától bekerül a szünetzenébe."
    : "Jóváhagyás után a következő szünetek egyikében szól.";
  $("szabaly-napi").textContent = a.min_mp
    ? `Naponta ${a.napi} számot kérhetsz, ${ido(a.min_mp)} és ${a.max_perc}:00 perc közötti hosszút.`
    : `Naponta ${a.napi} számot kérhetsz, legfeljebb ${a.max_perc} perceset.`;
  const szurok = [a.szuro_dalszoveg && "trágár szövegű", a.szuro_korhataros && "korhatáros"].filter(Boolean).join(" vagy ");
  $("szabaly-szuro").hidden = !szurok;
  if (szurok) $("szabaly-szuro").textContent = `${szurok[0].toUpperCase()}${szurok.slice(1)} szám nem kerül adásba, ezt a rendszer ellenőrzi.`;
  $("kikapcsolva").hidden = a.aktiv;
  $("kikapcsolva-szoveg").textContent = UZEMSZUNET[a.uzemszunet] || (a.elerheto
    ? "A zenekérés most nincs bekapcsolva. Nézz vissza később!"
    : "Az iskolarádió most nem elérhető (például tanítási időn kívül). Nézz vissza később!");
  $("urlap").hidden = !a.aktiv;
  if (a.aktiv) robotIndit();
  const maradek = $("maradek");
  maradek.textContent = a.maradek
    ? `Ma még ${a.maradek} számot kérhetsz.`
    : "Mára elfogytak a kéréseid, holnap újra kérhetsz.";
  if (a.tiltva) maradek.textContent = "Erről a telefonról most nem kérhetsz számot.";
  const pottyok = $("pottyok");
  pottyok.hidden = a.tiltva || a.napi > MAX_POTTY;
  pottyok.replaceChildren(...Array.from({ length: Math.min(a.napi, MAX_POTTY) }, (_, i) => elem("i", i < a.maradek ? "van" : "")));
  $("kuld").disabled = !a.maradek || a.tiltva;

  const ujSajat = JSON.stringify(a.sajat);
  $("sajat-blokk").hidden = !a.sajat.length;
  if (ujSajat !== sajatKulcs) {
    sajatKulcs = ujSajat;
    $("sajat").replaceChildren(...a.sajat.map(sajatElem));
  }

  const sor = a.sor || [];
  $("sor-blokk").hidden = !sor.length && !a.aktiv;
  $("sor-ures").hidden = sor.length > 0;
  $("szavazat-maradek").hidden = !sor.length;
  $("szavazat-maradek").textContent = "Koppints a nyílra, ha te is hallanád. Minden számra egyszer szavazhatsz, és a szavazat nem vonható vissza.";
  const ujSor = JSON.stringify(sor);
  if (ujSor !== sorKulcs) {
    sorKulcs = ujSor;
    const fokusz = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.azon : "";
    $("sor").replaceChildren(...sor.map(sorElem));
    if (fokusz) {
      const gomb = Array.from($("sor").querySelectorAll("button")).find((g) => g.dataset.azon === fokusz);
      if (gomb && !gomb.disabled) gomb.focus();
    }
  }

  const folyamatban = sor.length > 0 || a.sajat.some((k) => FOLYAMATBAN.includes(k.allapot));
  clearInterval(idozito);
  idozito = setInterval(frissit, folyamatban ? 4000 : 30000);
}

async function frissit() {
  if (document.hidden) return;
  try {
    megjelenit(await keres("GET"));
  } catch (e) {
    if (betoltve) {
      $("kapcsolat").hidden = false;
      return;
    }
    $("betolt").hidden = true;
    $("hiba-szoveg").textContent = e.message;
    $("hiba").hidden = false;
    clearInterval(idozito);
    idozito = setInterval(frissit, 10000);
  }
}

$("ujra").addEventListener("click", async () => {
  $("hiba").hidden = true;
  $("betolt").hidden = false;
  await frissit();
  if (!$("hiba").hidden) $("ujra").focus();
});

$("urlap").addEventListener("submit", async (esemeny) => {
  esemeny.preventDefault();
  const gomb = $("kuld");
  const szoveg = $("szoveg").value.trim();
  if (!szoveg) {
    $("szoveg").focus();
    return;
  }
  gomb.disabled = true;
  gomb.textContent = "Küldés…";
  try {
    megjelenit(await keres("POST", { szoveg, nev: $("nev").value.trim() }));
    $("szoveg").value = "";
    uzenet(autoMod ? "Kérés elküldve, ellenőrizzük a számot." : "Kérés elküldve, jóváhagyásra vár.");
  } catch (e) {
    uzenet(e.message, true);
    gomb.disabled = false;
  }
  gomb.textContent = "Kérés küldése";
});

document.addEventListener("visibilitychange", () => {
  if (!document.hidden) frissit();
});

async function indul() {
  const parameterek = new URLSearchParams(location.search);
  const szam = parameterek.get("szam");
  await frissit();
  if (!szam) return;
  history.replaceState(null, "", location.pathname);
  $("szoveg").value = szam.slice(0, 150);
  if (!$("urlap").hidden && !$("kuld").disabled) $("urlap").requestSubmit();
}

indul();
