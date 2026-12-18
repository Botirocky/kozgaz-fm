const MAX_SZOVEG = 150;
const MAX_NEV = 30;
const BEJOVO_MAX = 500;
const GEP_ELAVULT_MP = 90;
const GEP_IRAS_MP = 30;
const ATADATLAN_LEJAR_MP = 7200;
const MEGORZES_NAP = 2;
const ALIAS_MEGORZES_NAP = 60;
const IDOZONA = "Europe/Budapest";
const YOUTUBE_GAZDAK = ["youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"];
const ERVENYES_ALLAPOTOK = ["kereses", "varakozik", "elfogadva", "szol", "elutasitva", "levett"];
const GEP_ALAP = { aktiv: false, auto: true, cim: "Közgáz FM", napi: 2, max_perc: 5, min_mp: 80, utolso: 0, verzio: "" };

class KeresHiba extends Error {
  constructor(statusz, kod, uzenet) {
    super(uzenet);
    this.statusz = statusz;
    this.kod = kod;
  }
}

const most = () => Math.floor(Date.now() / 1000);

const reszek = (ts) => {
  const r = {};
  for (const p of new Intl.DateTimeFormat("en-GB", {
    timeZone: IDOZONA, year: "numeric", month: "2-digit", day: "2-digit",
    hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23",
  }).formatToParts(new Date(ts * 1000))) {
    r[p.type] = p.value;
  }
  return r;
};

const ma = () => {
  const r = reszek(most());
  return `${r.year}-${r.month}-${r.day}`;
};

const oraPerc = (ts) => {
  const r = reszek(ts);
  return `${r.hour}:${r.minute}`;
};

const isoIdo = (ts) => {
  const r = reszek(ts);
  const helyi = Date.UTC(+r.year, +r.month - 1, +r.day, +r.hour, +r.minute, +r.second) / 1000;
  const elteres = Math.round((helyi - ts) / 60);
  const elojel = elteres < 0 ? "-" : "+";
  const a = Math.abs(elteres);
  const ketto = (n) => String(n).padStart(2, "0");
  return `${r.year}-${r.month}-${r.day}T${r.hour}:${r.minute}:${r.second}${elojel}${ketto(Math.floor(a / 60))}:${ketto(a % 60)}`;
};

const szokoz = (s) => s.replace(/\s+/gu, " ").trim();
const hossz = (s) => Array.from(s).length;
const vag = (s, n) => Array.from(String(s)).slice(0, n).join("");

const hex = (puffer) => Array.from(new Uint8Array(puffer), (b) => b.toString(16).padStart(2, "0")).join("");
const sha256 = async (s) => hex(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)));

const veletlenAzon = () => {
  const b = new Uint8Array(9);
  crypto.getRandomValues(b);
  return btoa(String.fromCharCode(...b)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
};

function youtubeEllenoriz(szoveg) {
  const kis = szoveg.toLowerCase();
  const gazdaEleje = YOUTUBE_GAZDAK.some((g) => kis.startsWith(g));
  if (!szoveg.includes("://") && !gazdaEleje) {
    return;
  }
  const hibas = new KeresHiba(422, "bad_link", "Csak YouTube-link vagy a szám címe adható meg.");
  let url;
  try {
    url = new URL(szoveg.includes("://") ? szoveg : `https://${szoveg}`);
  } catch {
    throw hibas;
  }
  if (!["http:", "https:"].includes(url.protocol) || !YOUTUBE_GAZDAK.includes(url.hostname.toLowerCase())) {
    throw hibas;
  }
}

function ipTartomany(ip) {
  if (!ip.includes(":") || ip.includes(".")) {
    return ip.slice(ip.lastIndexOf(":") + 1);
  }
  const [eleje, vege = ""] = ip.toLowerCase().split("::");
  const a = eleje ? eleje.split(":") : [];
  const b = vege ? vege.split(":") : [];
  const teljes = [...a, ...Array(Math.max(0, 8 - a.length - b.length)).fill("0"), ...b];
  return `${teljes.slice(0, 4).map((r) => r.replace(/^0+(?=.)/, "")).join(":")}::/64`;
}

async function eszkozFeloldas(db, fejlec, ujj, ip) {
  const kulcsok = [await sha256(`kulso:${fejlec}`)];
  if (/^[0-9a-f]{64}$/.test(ujj) && ip) {
    kulcsok.push(await sha256(`ujj:${ujj}|${ipTartomany(ip)}`));
  }
  const talalt = await db.prepare(`SELECT kulcs, eszkoz, ido FROM eszkoz_alias WHERE kulcs IN (${kulcsok.map(() => "?").join(",")})`)
    .bind(...kulcsok).all();
  const terkep = new Map(talalt.results.map((r) => [r.kulcs, r]));
  const eszkoz = kulcsok.map((k) => terkep.get(k)?.eszkoz).find(Boolean) || kulcsok[0];
  const t = most();
  const irando = kulcsok.filter((k) => !terkep.has(k) || Number(terkep.get(k).ido) < t - 86400);
  if (irando.length) {
    await db.batch(irando.map((k) => db.prepare(`INSERT INTO eszkoz_alias (kulcs, eszkoz, ido) VALUES (?, ?, ?)
      ON CONFLICT(kulcs) DO UPDATE SET ido = excluded.ido`).bind(k, eszkoz, t)));
  }
  return eszkoz;
}

function orszagEngedett(request, env) {
  const lista = String(env.KFM_ORSZAGOK ?? "HU").split(",").map((s) => s.trim().toUpperCase()).filter(Boolean);
  return lista.includes("*") || lista.includes(String(request.cf?.country || "").toUpperCase());
}

async function ertek(db, kulcs, alap) {
  const sor = await db.prepare("SELECT ertek FROM ertekek WHERE kulcs = ?").bind(kulcs).first();
  return sor ? JSON.parse(sor.ertek) : alap;
}

async function gep(db) {
  const g = await ertek(db, "gep", {});
  return { ...GEP_ALAP, ...(g && typeof g === "object" ? g : {}) };
}

const gepElerheto = (g) => most() - Number(g.utolso) <= GEP_ELAVULT_MP;

const szam = async (db, sql, ...p) => Number((await db.prepare(sql).bind(...p).first()).n);

function nyilvanos(k) {
  const nevek = {
    kereses: k.atadva ? "Keresés és ellenőrzés…" : "Továbbítás a rádiónak…",
    varakozik: "Jóváhagyásra vár",
    elfogadva: "Elfogadva, hamarosan szól",
    szol: "Most szól",
    elutasitva: "Elutasítva",
    levett: "Levették a sorból",
  };
  return {
    azon: k.azon,
    szoveg: k.szoveg,
    cim: k.cim,
    allapot: k.allapot,
    allapot_nev: nevek[k.allapot] ?? (k.allapot_nev || k.allapot),
    ok: k.ok,
    hely: k.allapot === "elfogadva" ? Number(k.hely) | 0 : 0,
    ido: oraPerc(Number(k.ido)),
  };
}

const lista = (v) => (Array.isArray(v) ? v : []);

async function kozzetett(db) {
  const ny = await ertek(db, "nyilvanos", null);
  return ny && typeof ny === "object" && !Array.isArray(ny) ? ny : null;
}

async function fuggoSzavazatok(db, eszkoz) {
  const { results } = await db.prepare("SELECT DISTINCT azon FROM szavazat_esemenyek WHERE eszkoz = ?").bind(eszkoz).all();
  return new Set(results.map((r) => r.azon));
}

async function eszkozNezet(db, eszkoz, ny, g) {
  const sajatAdat = (ny && ny.eszkozok && typeof ny.eszkozok === "object" && ny.eszkozok[eszkoz]) || {};
  const napi = Math.max(1, Number(ny?.napi ?? g.napi) | 0);
  const szavaztam = new Set(lista(sajatAdat.szavaztam).filter((a) => typeof a === "string"));
  const elteres = new Map();
  for (const azon of await fuggoSzavazatok(db, eszkoz)) {
    if (!szavaztam.has(azon)) {
      szavaztam.add(azon);
      elteres.set(azon, 1);
    }
  }
  const fuggo = await szam(db, "SELECT COUNT(*) AS n FROM keresek WHERE eszkoz = ? AND atadva = 0 AND allapot = 'kereses'", eszkoz);
  return {
    napi,
    maradek: Math.max(0, (Number(sajatAdat.maradek ?? napi) | 0) - fuggo),
    tiltva: Boolean(sajatAdat.tiltva),
    szavaztam,
    elteres,
  };
}

async function ipSzavazatok(db, ip) {
  if (!ip) {
    return new Set();
  }
  const { results } = await db.prepare("SELECT azon FROM szavazat_ip WHERE ip = ?").bind(await ipSzavazoKulcs(ip)).all();
  return new Set(results.map((r) => r.azon));
}

const ipSzavazoKulcs = (ip) => sha256(`szavazo:${ipTartomany(ip)}`);

async function diakAllapot(db, eszkoz, ip = "") {
  const g = await gep(db);
  const ny = await kozzetett(db);
  const elerheto = gepElerheto(g);
  const nap = ma();
  const n = await eszkozNezet(db, eszkoz, ny, g);
  for (const azon of await ipSzavazatok(db, ip)) {
    n.szavaztam.add(azon);
  }
  const [sajat, sajatSor] = await Promise.all([
    db.prepare("SELECT * FROM keresek WHERE eszkoz = ? AND nap = ? ORDER BY ido DESC LIMIT 30").bind(eszkoz, nap).all(),
    db.prepare("SELECT azon FROM keresek WHERE eszkoz = ? AND allapot = 'elfogadva'").bind(eszkoz).all(),
  ]);
  const enyem = new Set(sajatSor.results.map((r) => r.azon));
  const sor = elerheto ? lista(ny?.sor).filter((k) => k && typeof k.azon === "string").slice(0, 30).map((k) => ({
    azon: k.azon,
    cim: vag(String(k.cim ?? ""), 200),
    hely: Number(k.hely) | 0,
    szavazat: Math.max(0, (Number(k.szavazat) | 0) + (n.elteres.get(k.azon) ?? 0)),
    sajat: enyem.has(k.azon),
    szavaztam: n.szavaztam.has(k.azon),
  })) : [];
  return {
    aktiv: elerheto && Boolean(ny?.aktiv ?? g.aktiv),
    uzemszunet: elerheto && ["karbantartas", "terheles"].includes(ny?.uzemszunet) ? ny.uzemszunet : "",
    elerheto,
    auto: Boolean(ny?.auto ?? g.auto),
    cim: String(ny?.cim ?? g.cim),
    napi: n.napi,
    maradek: n.maradek,
    max_perc: Number(ny?.max_perc ?? g.max_perc) | 0,
    min_mp: Math.max(0, Number(ny?.min_mp ?? g.min_mp) | 0),
    szuro_dalszoveg: Boolean(ny?.szuro_dalszoveg ?? true),
    szuro_korhataros: Boolean(ny?.szuro_korhataros ?? true),
    tiltva: n.tiltva,
    sajat: sajat.results.map(nyilvanos),
    sor,
  };
}

async function ujKeres(db, eszkoz, ip, nyersSzoveg, nyersNev) {
  if (typeof nyersSzoveg !== "string" || typeof nyersNev !== "string") {
    throw new KeresHiba(422, "validation_error", "Hibás kérés.");
  }
  if (!gepElerheto(await gep(db))) {
    throw new KeresHiba(503, "offline", "Az iskolarádió most nem elérhető, próbáld később.");
  }
  const szoveg = szokoz(nyersSzoveg);
  const nev = szokoz(nyersNev);
  if (szoveg === "") {
    throw new KeresHiba(422, "validation_error", "Írd be a szám címét vagy a YouTube-linkjét.");
  }
  if (hossz(szoveg) > MAX_SZOVEG || hossz(nev) > MAX_NEV) {
    throw new KeresHiba(422, "validation_error", `Legfeljebb ${MAX_SZOVEG} karakter lehet a kérés, ${MAX_NEV} a név.`);
  }
  youtubeEllenoriz(szoveg);
  const eredmeny = await db.prepare(
    `INSERT INTO keresek (azon, szoveg, nev, eszkoz, ip, ido, nap)
     SELECT ?, ?, ?, ?, ?, ?, ? WHERE (SELECT COUNT(*) FROM keresek WHERE atadva = 0) < ?`,
  ).bind(veletlenAzon(), szoveg, nev, eszkoz, ip, most(), ma(), BEJOVO_MAX).run();
  if (!eredmeny.meta.changes) {
    throw new KeresHiba(503, "busy", "A rádió most nem győzi feldolgozni a kéréseket, próbáld később.");
  }
}

async function szavaz(db, eszkoz, azon, ip = "") {
  const ny = await kozzetett(db);
  if (typeof azon !== "string" || !lista(ny?.sor).some((k) => k && k.azon === azon)) {
    throw new KeresHiba(409, "not_votable", "Erre a kérésre most nem lehet szavazni.");
  }
  const k = await db.prepare("SELECT eszkoz FROM keresek WHERE azon = ?").bind(azon).first();
  if (k && k.eszkoz === eszkoz) {
    throw new KeresHiba(409, "own_request", "A saját kérésedre nem szavazhatsz.");
  }
  const n = await eszkozNezet(db, eszkoz, ny, await gep(db));
  const marSzavazott = new KeresHiba(409, "already_voted", "Erre a számra már szavaztál.");
  if (n.szavaztam.has(azon)) {
    throw marSzavazott;
  }
  const ipKulcs = ip ? await ipSzavazoKulcs(ip) : "";
  if (ipKulcs) {
    const foglal = await db.prepare("INSERT INTO szavazat_ip (azon, ip, ido) VALUES (?, ?, ?) ON CONFLICT DO NOTHING")
      .bind(azon, ipKulcs, most()).run();
    if (!foglal.meta.changes) {
      throw marSzavazott;
    }
  }
  const eredmeny = await db.prepare(`INSERT INTO szavazat_esemenyek (azon, eszkoz, ido)
    SELECT ?, ?, ? WHERE (SELECT COUNT(*) FROM szavazat_esemenyek) < ?`).bind(azon, eszkoz, most(), BEJOVO_MAX).run();
  if (!eredmeny.meta.changes) {
    if (ipKulcs) {
      await db.prepare("DELETE FROM szavazat_ip WHERE azon = ? AND ip = ?").bind(azon, ipKulcs).run();
    }
    throw new KeresHiba(503, "busy", "A rádió most nem győzi feldolgozni a szavazatokat, próbáld később.");
  }
}

async function lejartTakaritas(db) {
  const t = most();
  await db.batch([
    db.prepare("DELETE FROM keresek WHERE ido < ?").bind(t - MEGORZES_NAP * 86400),
    db.prepare("DELETE FROM szavazat_esemenyek WHERE ido < ?").bind(t - 86400),
    db.prepare("DELETE FROM szavazat_ip WHERE ido < ?").bind(t - MEGORZES_NAP * 86400),
    db.prepare("DELETE FROM eszkoz_alias WHERE ido < ?").bind(t - ALIAS_MEGORZES_NAP * 86400),
    db.prepare(`UPDATE keresek SET allapot = 'elutasitva', allapot_nev = 'Elutasítva',
      ok = 'A rádió nem tudta feldolgozni, próbáld újra.' WHERE allapot = 'kereses' AND ido < ?`).bind(t - ATADATLAN_LEJAR_MP),
  ]);
}

async function gepSzinkron(db, adat) {
  const b = adat.beallitasok;
  if (!b || typeof b !== "object" || Array.isArray(b)) {
    throw new KeresHiba(422, "validation_error", "Hiányoznak a beállítások.");
  }
  const korlat = (v, alap, min, max) => {
    const n = Number.parseInt(v ?? alap, 10);
    return Math.max(min, Math.min(max, Number.isFinite(n) ? n : 0));
  };
  const uj = {
    aktiv: Boolean(b.aktiv ?? false),
    auto: Boolean(b.auto ?? true),
    cim: vag(szokoz(String(b.cim ?? "Közgáz FM")), 60),
    napi: korlat(b.napi, 2, 1, 20),
    max_perc: korlat(b.max_perc, 5, 1, 30),
    min_mp: korlat(b.min_mp, 80, 0, 600),
    verzio: vag(String(adat.verzio ?? ""), 20),
  };
  const regi = await gep(db);
  const t = most();
  const { utolso, ...regiTartalom } = regi;
  const valtozott = JSON.stringify(regiTartalom) !== JSON.stringify(uj);
  const muveletek = [];
  if (valtozott || t - Number(utolso) >= GEP_IRAS_MP) {
    muveletek.push(db.prepare(`INSERT INTO ertekek (kulcs, ertek) VALUES ('gep', ?)
      ON CONFLICT(kulcs) DO UPDATE SET ertek = excluded.ertek`).bind(JSON.stringify({ ...uj, utolso: t })));
  }
  if (adat.nyilvanos && typeof adat.nyilvanos === "object" && !Array.isArray(adat.nyilvanos)) {
    const szoveg = JSON.stringify(adat.nyilvanos);
    if (szoveg.length > 500_000) {
      throw new KeresHiba(413, "too_large", "Túl nagy közzétett állapot.");
    }
    muveletek.push(db.prepare(`INSERT INTO ertekek (kulcs, ertek) VALUES ('nyilvanos', ?)
      ON CONFLICT(kulcs) DO UPDATE SET ertek = excluded.ertek`).bind(szoveg));
  }
  const nyugta = Number.parseInt(adat.szavazat_nyugta ?? 0, 10);
  if (Number.isFinite(nyugta) && nyugta > 0) {
    muveletek.push(db.prepare("DELETE FROM szavazat_esemenyek WHERE id <= ?").bind(nyugta));
  }
  for (const a of (Array.isArray(adat.allapotok) ? adat.allapotok : []).slice(0, 500)) {
    if (!a || typeof a.azon !== "string" || !ERVENYES_ALLAPOTOK.includes(a.allapot)) {
      continue;
    }
    muveletek.push(db.prepare("UPDATE keresek SET allapot = ?, allapot_nev = ?, cim = ?, ok = ?, hely = ?, atadva = 1 WHERE azon = ?")
      .bind(a.allapot, vag(a.allapot_nev ?? "", 60), vag(a.cim ?? "", 200), vag(a.ok ?? "", 200),
        Math.min(Math.max(Number(a.hely) | 0, 0), 999), a.azon));
  }
  if (muveletek.length) {
    await db.batch(muveletek);
  }
  await lejartTakaritas(db);
  const { results } = await db.prepare(`SELECT azon, szoveg, nev, eszkoz, ip, ido FROM keresek
    WHERE atadva = 0 AND allapot = 'kereses' ORDER BY ido LIMIT 20`).all();
  const szavazatok = await db.prepare("SELECT id, azon, eszkoz FROM szavazat_esemenyek ORDER BY id LIMIT 200").all();
  return {
    uj: results.map((k) => ({ azon: k.azon, szoveg: k.szoveg, nev: k.nev, eszkoz: k.eszkoz, ip: k.ip, ido: isoIdo(Number(k.ido)) })),
    szavazatok_uj: szavazatok.results.map((s) => ({ id: Number(s.id), azon: s.azon, eszkoz: s.eszkoz })),
    ido: isoIdo(t),
  };
}

const BIZTONSAGI = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Frame-Options": "DENY",
  "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'; base-uri 'none'",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
  "Cache-Control": "no-store",
};

function valasz(statusz, test, extra = {}) {
  return new Response(JSON.stringify(test), {
    status: statusz,
    headers: { ...BIZTONSAGI, "Content-Type": "application/json; charset=utf-8", ...extra },
  });
}

const hiba = (statusz, kod, uzenet, extra) => valasz(statusz, { error: { code: kod, message: uzenet } }, extra);

function engedettOrigin(request, env) {
  const origin = request.headers.get("Origin") || "";
  const lista = String(env.KFM_ENGEDETT_ORIGIN || "https://botirocky.github.io").split(",").map((s) => s.trim()).filter(Boolean);
  return origin !== "" && lista.includes(origin) ? origin : null;
}

async function kulcsRendben(request, env) {
  const kulcs = String(env.KFM_GEP_KULCS || "");
  const kapott = request.headers.get("X-Kozgaz-FM-Kulcs") || "";
  if (kulcs.length < 24) {
    return false;
  }
  const [a, b] = await Promise.all([sha256(kulcs), sha256(kapott)]);
  let kul = 0;
  for (let i = 0; i < a.length; i++) {
    kul |= a.charCodeAt(i) ^ b.charCodeAt(i);
  }
  return kul === 0;
}

async function jsonTest(request) {
  const szoveg = await request.text();
  if (szoveg.length > 1_000_000) {
    throw new KeresHiba(413, "too_large", "Túl nagy kérés.");
  }
  let adat;
  try {
    adat = JSON.parse(szoveg);
  } catch {
    adat = null;
  }
  if (!adat || typeof adat !== "object" || Array.isArray(adat)) {
    throw new KeresHiba(400, "bad_json", "Hibás kérés.");
  }
  return adat;
}

async function robotRendben(request, env, ip) {
  if (!env.KFM_TURNSTILE_TITOK) {
    return true;
  }
  const token = request.headers.get("X-Kozgaz-FM-Robot") || "";
  if (!token || token.length > 2048) {
    return false;
  }
  const urlap = new FormData();
  urlap.append("secret", env.KFM_TURNSTILE_TITOK);
  urlap.append("response", token);
  if (ip) {
    urlap.append("remoteip", ip);
  }
  try {
    const v = await fetch("https://challenges.cloudflare.com/turnstile/v0/siteverify", { method: "POST", body: urlap });
    return Boolean((await v.json()).success);
  } catch {
    return false;
  }
}

async function kezel(request, env) {
  const db = env.DB;
  const ut = new URL(request.url).pathname;
  const modszer = request.method;

  if (ut === "/api/zenek" || ut === "/api/zenek/fajl") {
    if (!(await kulcsRendben(request, env))) {
      await new Promise((r) => setTimeout(r, 300));
      return hiba(401, "unauthorized", "Hibás kulcs.");
    }
    return hiba(503, "no_music", "Ezen a szerveren nincs zenemappa.");
  }

  if (ut === "/api/gep") {
    if (!(await kulcsRendben(request, env))) {
      await new Promise((r) => setTimeout(r, 300));
      return hiba(401, "unauthorized", "Hibás kulcs.");
    }
    if (modszer !== "POST") {
      return hiba(405, "method_not_allowed", "Csak POST.");
    }
    return valasz(200, { data: await gepSzinkron(db, await jsonTest(request)) });
  }

  if (ut === "/api/zenekeres") {
    const origin = request.headers.get("Origin");
    const kulso = engedettOrigin(request, env);
    if (origin && !kulso) {
      return hiba(403, "forbidden", "Hibás kérés.");
    }
    const cors = kulso ? {
      "Access-Control-Allow-Origin": kulso,
      "Vary": "Origin",
      "Access-Control-Allow-Headers": "Content-Type, X-Kozgaz-FM, X-Kozgaz-FM-Eszkoz, X-Kozgaz-FM-Ujj, X-Kozgaz-FM-Robot",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Max-Age": "600",
    } : {};
    if (modszer === "OPTIONS") {
      return new Response(null, { status: 204, headers: { ...BIZTONSAGI, ...cors } });
    }
    if (!orszagEngedett(request, env)) {
      return hiba(403, "not_hungary", "A zenekérés csak magyarországi internetről érhető el. Ha VPN-t használsz, kapcsold ki.", cors);
    }
    const fejlec = request.headers.get("X-Kozgaz-FM-Eszkoz") || "";
    if (!/^[0-9a-f]{64}$/.test(fejlec)) {
      return hiba(400, "bad_device", "Hibás kérés.", cors);
    }
    const ip = request.headers.get("CF-Connecting-IP") || "";
    const eszkoz = await eszkozFeloldas(db, fejlec, request.headers.get("X-Kozgaz-FM-Ujj") || "", ip);
    try {
      if (modszer === "GET") {
        return valasz(200, { data: await diakAllapot(db, eszkoz, ip) }, cors);
      }
      if (modszer !== "POST") {
        return hiba(405, "method_not_allowed", "Nem támogatott művelet.", cors);
      }
      if (request.headers.get("X-Kozgaz-FM") !== "1") {
        return hiba(403, "forbidden", "Hibás kérés.", cors);
      }
      if (!(await robotRendben(request, env, ip))) {
        return hiba(403, "robot", "Pipáld ki újra, hogy nem vagy robot.", cors);
      }
      const adat = await jsonTest(request);
      if (adat.szavaz !== undefined) {
        await szavaz(db, eszkoz, adat.szavaz, ip);
        return valasz(200, { data: await diakAllapot(db, eszkoz, ip) }, cors);
      }
      await ujKeres(db, eszkoz, ip || "ismeretlen", adat.szoveg ?? "", adat.nev ?? "");
      return valasz(200, { data: await diakAllapot(db, eszkoz, ip) }, cors);
    } catch (e) {
      if (e instanceof KeresHiba) {
        return hiba(e.statusz, e.kod, e.message, cors);
      }
      throw e;
    }
  }

  if (ut === "/egeszseg") {
    const g = await gep(db);
    return valasz(200, { data: { ok: true, radio: gepElerheto(g), verzio: g.verzio } });
  }

  if (ut === "/" || ut === "/keres") {
    return Response.redirect(`https://botirocky.github.io/kozgaz-fm/${new URL(request.url).search}`, 302);
  }

  return new Response("Nincs ilyen oldal.", { status: 404, headers: { ...BIZTONSAGI, "Content-Type": "text/plain; charset=utf-8" } });
}

export default {
  async fetch(request, env) {
    try {
      return await kezel(request, env);
    } catch (e) {
      if (e instanceof KeresHiba) {
        return hiba(e.statusz, e.kod, e.message);
      }
      console.error("zenekeres:", e && e.stack ? e.stack : e);
      return hiba(500, "server_error", "Váratlan hiba, próbáld újra.");
    }
  },
};
