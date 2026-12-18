import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash, randomBytes } from "node:crypto";

const CIM = process.env.KFM_WORKER_URL || "http://127.0.0.1:8787";
const KULCS = process.env.KFM_GEP_KULCS || "helyi-proba-kulcs-0123456789abcdef";
const ORIGIN = "https://botirocky.github.io";

const ujEszkoz = () => randomBytes(32).toString("hex");
const eszkozHash = async (e) => createHash("sha256").update(`kulso:${e}`).digest("hex");

async function diak(eszkoz, metodus = "GET", adat, extra = {}) {
  const r = await fetch(`${CIM}/api/zenekeres`, {
    method: metodus,
    headers: { Origin: ORIGIN, "X-Kozgaz-FM": "1", "X-Kozgaz-FM-Eszkoz": eszkoz, "Content-Type": "application/json", ...extra },
    body: adat === undefined ? undefined : JSON.stringify(adat),
  });
  return { statusz: r.status, fejlec: r.headers, test: await r.json() };
}

async function gepKor(beallitasok = {}, allapotok = [], kulcs = KULCS, extra = {}) {
  const r = await fetch(`${CIM}/api/gep`, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Kozgaz-FM-Kulcs": kulcs },
    body: JSON.stringify({ beallitasok: { aktiv: true, auto: true, cim: "Közgáz FM", napi: 3, max_perc: 7, min_mp: 80, ...beallitasok }, allapotok, verzio: "teszt", ...extra }),
  });
  return { statusz: r.status, test: await r.json() };
}

test("rossz kulcs 401", async () => {
  const r = await gepKor({}, [], "rossz");
  assert.equal(r.statusz, 401);
  assert.equal(r.test.error.code, "unauthorized");
});

test("CORS előzetes kérés", async () => {
  const r = await fetch(`${CIM}/api/zenekeres`, { method: "OPTIONS", headers: { Origin: ORIGIN } });
  assert.equal(r.status, 204);
  assert.equal(r.headers.get("access-control-allow-origin"), ORIGIN);
});

test("idegen origin tiltva", async () => {
  const r = await fetch(`${CIM}/api/zenekeres`, { headers: { Origin: "https://gonosz.example", "X-Kozgaz-FM-Eszkoz": ujEszkoz() } });
  assert.equal(r.status, 403);
});

test("a Worker nem dönt: kikapcsolt állapotban is továbbít", async () => {
  await gepKor({ aktiv: false });
  const r = await diak(ujEszkoz(), "POST", { szoveg: "Valami", nev: "" });
  assert.equal(r.statusz, 200);
});

test("teljes kör: kérés → gép → állapot vissza", async () => {
  await gepKor({ napi: 2 });
  const e = ujEszkoz();
  const elotte = await diak(e);
  assert.equal(elotte.test.data.aktiv, true);
  assert.equal(elotte.test.data.maradek, 2);
  const kuld = await diak(e, "POST", { szoveg: "  Wellhello   Apuveded ", nev: "Teszt" });
  assert.equal(kuld.statusz, 200);
  assert.equal(kuld.test.data.maradek, 1);
  const sajat = kuld.test.data.sajat[0];
  assert.equal(sajat.szoveg, "Wellhello Apuveded");
  assert.equal(sajat.allapot_nev, "Továbbítás a rádiónak…");
  assert.match(sajat.ido, /^\d\d:\d\d$/);

  const kor = await gepKor({ napi: 2 });
  const uj = kor.test.data.uj.find((k) => k.azon === sajat.azon);
  assert.ok(uj);
  assert.equal(uj.nev, "Teszt");
  assert.match(uj.ido, /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$/);

  const nyugta = await gepKor({ napi: 2 }, [{ azon: sajat.azon, allapot: "elfogadva", allapot_nev: "Elfogadva", cim: "Wellhello – Apuveded", ok: "", hely: 3 }]);
  assert.ok(!nyugta.test.data.uj.some((k) => k.azon === sajat.azon));
  const utana = await diak(e);
  assert.equal(utana.test.data.sajat[0].allapot_nev, "Elfogadva, hamarosan szól");
  assert.equal(utana.test.data.sajat[0].cim, "Wellhello – Apuveded");
  assert.equal(utana.test.data.sajat[0].hely, 3);
  await gepKor({ napi: 2 }, [{ azon: sajat.azon, allapot: "szol", allapot_nev: "Most szól", cim: "Wellhello – Apuveded", ok: "", hely: 1 }]);
  assert.equal((await diak(e)).test.data.sajat[0].hely, 0);
});

test("nincs napi korlát a Workerben, a maradékot a gép közli", async () => {
  await gepKor({ napi: 1 });
  const e = ujEszkoz();
  assert.equal((await diak(e, "POST", { szoveg: "Első", nev: "" })).statusz, 200);
  const masodik = await diak(e, "POST", { szoveg: "Második", nev: "" });
  assert.equal(masodik.statusz, 200);
  assert.equal(masodik.test.data.maradek, 0);
  await gepKor({ napi: 1 }, [], KULCS, { nyilvanos: { aktiv: true, napi: 1, sor: [], eszkozok: { [await eszkozHash(e)]: { maradek: 0, tiltva: true } } } });
  const utana = (await diak(e)).test.data;
  assert.equal(utana.tiltva, true);
});

test("csak YouTube-link", async () => {
  await gepKor();
  const r = await diak(ujEszkoz(), "POST", { szoveg: "https://example.com/zene", nev: "" });
  assert.equal(r.statusz, 422);
  assert.equal(r.test.error.code, "bad_link");
  const jo = await diak(ujEszkoz(), "POST", { szoveg: "youtu.be/dQw4w9WgXcQ", nev: "" });
  assert.equal(jo.statusz, 200);
});

test("X-Kozgaz-FM fejléc nélkül tiltva", async () => {
  await gepKor();
  const r = await diak(ujEszkoz(), "POST", { szoveg: "Valami", nev: "" }, { "X-Kozgaz-FM": "0" });
  assert.equal(r.statusz, 403);
});

test("zenék végpont 503", async () => {
  const r = await fetch(`${CIM}/api/zenek`, { headers: { "X-Kozgaz-FM-Kulcs": KULCS } });
  assert.equal(r.status, 503);
});

test("rádió elérhető", async () => {
  await gepKor();
  const r = await (await fetch(`${CIM}/egeszseg`)).json();
  assert.equal(r.data.radio, true);
  assert.equal(r.data.verzio, "teszt");
});

test("szavazás: számonként egyszer, nem vonható vissza", async () => {
  await gepKor();
  const kero = ujEszkoz();
  const azon = (await diak(kero, "POST", { szoveg: "Szavazós szám", nev: "" })).test.data.sajat[0].azon;
  await gepKor();
  const szavazo = ujEszkoz();
  assert.equal((await diak(szavazo, "POST", { szavaz: azon })).test.error.code, "not_votable");
  const sor = [{ azon, cim: "Szavazós – szám", hely: 1, szavazat: 0 }];
  await gepKor({}, [{ azon, allapot: "elfogadva", allapot_nev: "Elfogadva", cim: "Szavazós – szám", ok: "", hely: 1 }], KULCS,
    { nyilvanos: { aktiv: true, napi: 2, max_perc: 5, min_mp: 80, sor, eszkozok: {} } });
  assert.equal((await diak(kero, "POST", { szavaz: azon })).test.error.code, "own_request");
  const lista = (await diak(szavazo)).test.data;
  assert.deepEqual(lista.sor.map((k) => [k.cim, k.szavazat, k.szavaztam, k.sajat]), [["Szavazós – szám", 0, false, false]]);
  assert.deepEqual([lista.napi, lista.max_perc, lista.min_mp], [2, 5, 80]);
  const utana = (await diak(szavazo, "POST", { szavaz: azon })).test.data;
  assert.deepEqual([utana.sor[0].szavazat, utana.sor[0].szavaztam], [1, true]);
  assert.equal((await diak(szavazo, "POST", { szavaz: azon })).test.error.code, "already_voted");
  const kor = (await gepKor()).test.data;
  assert.equal(kor.szavazatok_uj.filter((s) => s.azon === azon).length, 1);
  const h = await eszkozHash(szavazo);
  await gepKor({}, [], KULCS, { szavazat_nyugta: Math.max(...kor.szavazatok_uj.map((s) => s.id)),
    nyilvanos: { aktiv: true, napi: 2, sor: [{ ...sor[0], szavazat: 1 }], eszkozok: { [h]: { szavaztam: [azon] } } } });
  assert.equal((await gepKor()).test.data.szavazatok_uj.length, 0);
  const vegleges = (await diak(szavazo)).test.data;
  assert.deepEqual([vegleges.sor[0].szavazat, vegleges.sor[0].szavaztam], [1, true]);
  assert.equal((await diak(szavazo, "POST", { szavaz: azon })).test.error.code, "already_voted");
});

test("új localStorage-azonosító ugyanazzal az ujjlenyomattal és IP-vel ugyanaz az eszköz", async () => {
  const ujj = ujEszkoz();
  const ip = { "X-Kozgaz-FM-Ujj": ujj, "CF-Connecting-IP": "2001:db8:aa:bb::1" };
  const elso = ujEszkoz();
  await gepKor({ napi: 3 });
  await diak(elso, "POST", { szoveg: "Alias próba", nev: "" }, ip);
  const torolt = await diak(ujEszkoz(), "GET", undefined, { ...ip, "CF-Connecting-IP": "2001:db8:aa:bb::99" });
  assert.equal(torolt.test.data.sajat[0]?.szoveg, "Alias próba");
  const masIp = await diak(elso, "GET", undefined, { ...ip, "CF-Connecting-IP": "203.0.113.7" });
  assert.equal(masIp.test.data.sajat[0]?.szoveg, "Alias próba");
  const idegen = await diak(ujEszkoz(), "GET", undefined, { "X-Kozgaz-FM-Ujj": ujj, "CF-Connecting-IP": "203.0.113.8" });
  assert.equal(idegen.test.data.sajat.length, 0);
});

test("szavazás: új link (új eszköz) ugyanarról az IP-ről nem szavazhat újra", async () => {
  await gepKor();
  const azon = (await diak(ujEszkoz(), "POST", { szoveg: "IP-szavazós szám", nev: "" })).test.data.sajat[0].azon;
  const sor = [{ azon, cim: "IP – szám", hely: 1, szavazat: 0 }];
  await gepKor({}, [{ azon, allapot: "elfogadva", allapot_nev: "Elfogadva", cim: "IP – szám", ok: "", hely: 1 }], KULCS,
    { nyilvanos: { aktiv: true, napi: 2, max_perc: 5, min_mp: 80, sor, eszkozok: {} } });
  const v6 = (ip) => ({ "CF-Connecting-IP": ip });
  assert.equal((await diak(ujEszkoz(), "POST", { szavaz: azon }, v6("2001:db8:1:2::5"))).statusz, 200);
  const ujLink = await diak(ujEszkoz(), "GET", undefined, v6("2001:db8:1:2::77"));
  assert.equal(ujLink.test.data.sor.find((k) => k.azon === azon).szavaztam, true);
  assert.equal((await diak(ujEszkoz(), "POST", { szavaz: azon }, v6("2001:db8:1:2::77"))).test.error.code, "already_voted");
  assert.equal((await diak(ujEszkoz(), "POST", { szavaz: azon }, v6("198.51.100.4"))).statusz, 200);
  assert.equal((await diak(ujEszkoz(), "POST", { szavaz: azon }, v6("198.51.100.4"))).test.error.code, "already_voted");
  assert.equal((await diak(ujEszkoz(), "POST", { szavaz: azon }, v6("198.51.100.5"))).statusz, 200);
});

test("üzemszünet oka a kérőoldalra jut, ismeretlen ok nem", async () => {
  await gepKor({ aktiv: false }, [], KULCS, { nyilvanos: { aktiv: false, uzemszunet: "terheles", napi: 2, sor: [], eszkozok: {} } });
  const a = (await diak(ujEszkoz())).test.data;
  assert.equal(a.aktiv, false);
  assert.equal(a.uzemszunet, "terheles");
  await gepKor({ aktiv: false }, [], KULCS, { nyilvanos: { aktiv: false, uzemszunet: "<b>x</b>", napi: 2, sor: [], eszkozok: {} } });
  assert.equal((await diak(ujEszkoz())).test.data.uzemszunet, "");
});
