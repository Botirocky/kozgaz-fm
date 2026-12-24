"use strict";

const API = "/api/v1/zenekeres";
const $ = (id) => document.getElementById(id);
let uzenetIdozito = null;
let idozito = null;
let autoMod = false;

const ido = (mp) => `${Math.floor(mp / 60)}:${String(mp % 60).padStart(2, "0")}`;
const hosszSzabaly = (a) => (a.min_mp
  ? `${ido(a.min_mp)} és ${a.max_perc}:00 perc közötti szám kérhető.`
  : `Legfeljebb ${a.max_perc} perces szám kérhető.`);

function ujj() {
  const n = navigator;
  return encodeURIComponent([n.userAgent, (n.languages || []).join(","), n.platform, n.hardwareConcurrency, n.maxTouchPoints,
    screen.width, screen.height, devicePixelRatio].join("|")).slice(0, 1000);
}

async function keres(metodus, adat) {
  const opciok = { method: metodus, headers: { "X-Kozgaz-FM": "1", "X-Kozgaz-FM-Ujj": ujj() }, credentials: "same-origin", cache: "no-store" };
  if (adat !== undefined) {
    opciok.headers["Content-Type"] = "application/json";
    opciok.body = JSON.stringify(adat);
  }
  const valasz = await fetch(API, opciok);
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
  uzenetIdozito = setTimeout(() => doboz.classList.remove("latszik"), hibas ? 5000 : 3000);
}

function megjelenit(a) {
  $("cim").textContent = a.cim || "Közgáz FM";
  autoMod = a.auto;
  $("leiras").textContent = a.auto
    ? "Írd be a szám előadóját és címét, vagy másold be a YouTube-linkjét. Ha a szöveg rendben van, automatikusan bekerül a szünetzenébe."
    : "Írd be a szám előadóját és címét, vagy másold be a YouTube-linkjét. A kérést jóváhagyás után játsszuk le, a következő szünetek egyikében.";
  $("kikapcsolva").hidden = a.aktiv;
  $("kikapcsolva").textContent = {
    karbantartas: "Karbantartás miatt a zenekérés jelenleg nem elérhető. Nézz vissza később!",
    terheles: "Túlterheltség miatt a zenekérés jelenleg nem elérhető. Nézz vissza később!",
  }[a.uzemszunet] || "A zenekérés most nincs bekapcsolva. Nézz vissza később!";
  $("urlap").hidden = !a.aktiv;
  $("maradek").textContent = a.maradek
    ? `Ma még ${a.maradek} számot kérhetsz. ${hosszSzabaly(a)}`
    : "Mára elfogytak a kéréseid, holnap újra kérhetsz.";
  if (a.tiltva) $("maradek").textContent = "Erről a telefonról most nem kérhetsz számot.";
  $("urlap").querySelector("button").disabled = !a.maradek || a.tiltva;
  $("sajat-blokk").hidden = !a.sajat.length;
  $("sajat").replaceChildren(...a.sajat.map((k) => {
    const li = document.createElement("li");
    li.className = `keres-elem ${k.allapot}`;
    const cim = document.createElement("strong");
    cim.textContent = k.cim || k.szoveg;
    const allapot = document.createElement("span");
    allapot.className = "keres-allapot";
    allapot.textContent = k.ok ? `${k.allapot_nev}: ${k.ok}` : k.allapot_nev;
    const ido = document.createElement("time");
    ido.textContent = k.ido;
    li.append(cim, allapot, ido);
    return li;
  }));
  const folyamatban = a.sajat.some((k) => ["kereses", "varakozik", "elfogadva"].includes(k.allapot));
  clearInterval(idozito);
  idozito = folyamatban ? setInterval(frissit, 5000) : null;
}

async function frissit() {
  try {
    megjelenit(await keres("GET"));
  } catch (e) {
    uzenet(e.message, true);
  }
}

$("urlap").addEventListener("submit", async (esemeny) => {
  esemeny.preventDefault();
  const gomb = esemeny.submitter || esemeny.target.querySelector("button");
  const szoveg = $("szoveg").value.trim();
  if (!szoveg) {
    $("szoveg").focus();
    return;
  }
  gomb.disabled = true;
  try {
    megjelenit(await keres("POST", { szoveg, nev: $("nev").value.trim() }));
    $("szoveg").value = "";
    uzenet(autoMod ? "Kérés elküldve, ellenőrizzük a számot." : "Kérés elküldve, jóváhagyásra vár.");
  } catch (e) {
    uzenet(e.message, true);
    gomb.disabled = false;
  }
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
  if (!$("urlap").hidden && !$("urlap").querySelector("button").disabled) $("urlap").requestSubmit();
}

indul();
