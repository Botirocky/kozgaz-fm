<?php

declare(strict_types=1);

use KozgazFM\Hatter;
use KozgazFM\Szam;
use KozgazFM\Szavazatok;
use KozgazFM\YouTube;
use KozgazFM\Vezerlo;
use KozgazFM\Zenekeres;
use KozgazFM\ZenekeresSzerver;

function teszt_zenekeres_szerver_hely_a_sorban(): void
{
    $z = kert_lejatszo(['A', 'B'], 0);
    $z->szamok[] = new Szam('Más', null, 'yt0', true, true);
    $z->szamok[] = new Szam('Queen', null, 'yt1', true, true);
    $v = (new ReflectionClass(Vezerlo::class))->newInstanceWithoutConstructor();
    $v->zene = $z;
    $v->keresek = new Zenekeres();
    $v->keresek->lista = [['azon' => 'a1', 'szoveg' => 'Queen', 'cim' => 'Queen', 'allapot' => 'elfogadva', 'ok' => '',
        'ido' => '2026-11-08T10:00:00+01:00', 'yt' => 'yt1']];
    $sz = new ZenekeresSzerver(new Hatter(), $v);
    (new ReflectionProperty($sz, 'tavoli'))->setValue($sz, ['a1' => true]);
    $allapotok = new ReflectionMethod($sz, 'allapotok');
    egyezik(2, $allapotok->invoke($sz)[0]['hely']);
    $v->keresek->lista[0]['allapot'] = 'szol';
    egyezik(0, $allapotok->invoke($sz)[0]['hely']);
}

function teszt_zenekeres_szerver_szavazas_a_gepen(): void
{
    $z = kert_lejatszo(['A', 'B'], 0);
    $z->szamok[] = new Szam('Queen', null, 'yt1', true, true);
    $z->szamok[] = new Szam('Abba', null, 'yt2', true, true);
    $v = (new ReflectionClass(Vezerlo::class))->newInstanceWithoutConstructor();
    $v->zene = $z;
    $v->b = ['zenekeres' => true, 'zenekeres_auto' => true, 'kijelzo_cim' => 'Közgáz FM', 'zenekeres_napi' => 3, 'zenekeres_min_mp' => 80, 'szuro_dalszoveg' => true, 'szuro_korhataros' => true,
        'zenekeres_max_perc' => 7, 'tiltott_telefonok' => []];
    $v->keresek = new Zenekeres();
    $ma = date('Y-m-d') . 'T10:00:00+01:00';
    $v->keresek->lista = [
        ['azon' => 'a1', 'szoveg' => 'Queen', 'cim' => 'Queen', 'allapot' => 'elfogadva', 'ok' => '', 'ido' => $ma, 'yt' => 'yt1', 'eszkoz' => 'e1'],
        ['azon' => 'a2', 'szoveg' => 'Abba', 'cim' => 'Abba', 'allapot' => 'elfogadva', 'ok' => '', 'ido' => $ma, 'yt' => 'yt2', 'eszkoz' => 'e2'],
    ];
    $sz = new ZenekeresSzerver(new Hatter(), $v);
    (new ReflectionProperty($sz, 'tavoli'))->setValue($sz, ['a1' => true, 'a2' => true]);
    $esemenyek = [['id' => 1, 'azon' => 'a1', 'eszkoz' => 's1'], ['id' => 2, 'azon' => 'a1', 'eszkoz' => 'e1'],
        ['id' => 3, 'azon' => 'nincs', 'eszkoz' => 's1'], ['id' => 4, 'azon' => 'a2', 'eszkoz' => 's2'],
        ['id' => 5, 'azon' => 'a2', 'eszkoz' => 's1'], ['id' => 6, 'azon' => 'a2', 'eszkoz' => 's1']];
    (new ReflectionMethod($sz, 'kesz'))->invoke($sz, ['uj' => [], 'szavazatok_uj' => $esemenyek], []);
    egyezik(['a1' => 1, 'a2' => 2], $sz->szavazatok->szamok());
    egyezik(6, (new ReflectionProperty($sz, 'nyugta'))->getValue($sz));
    $ny = (new ReflectionMethod($sz, 'nyilvanos'))->invoke($sz);
    egyezik(['a1', 'a2'], $ny['eszkozok']->s1['szavaztam']);
    egyezik(2, $ny['eszkozok']->e1['maradek']);
    igaz(!isset($ny['eszkozok']->s1['szavazat_maradek']));
    $kuldendo = new ReflectionMethod($sz, 'kuldendo');
    $nyJson = json_encode($ny, JSON_UNESCAPED_UNICODE);
    $adat = $kuldendo->invoke($sz, [], $nyJson);
    egyezik(6, $adat['szavazat_nyugta']);
    igaz(isset($adat['nyilvanos']));
    (new ReflectionMethod($sz, 'kesz'))->invoke($sz, ['uj' => []], [], $nyJson);
    igaz(!isset($kuldendo->invoke($sz, [], $nyJson)['nyilvanos']));
}

function teszt_egy_szamra_egyszer_szavazhat(): void
{
    $k = new Zenekeres();
    $k->lista[] = ['azon' => 'a0', 'szoveg' => 'x', 'cim' => 'x', 'allapot' => 'elfogadva', 'ok' => '', 'ido' => date('c'), 'yt' => 'y0', 'eszkoz' => 'k0'];
    $sz = new Szavazatok();
    igaz($sz->szavaz('a0', 's', $k));
    igaz(!$sz->szavaz('a0', 's', $k));
    igaz(!$sz->szavaz('a0', 'k0', $k));
    egyezik(['a0' => 1], $sz->szamok());
}

function teszt_tul_rovid_szam(): void
{
    $k = new Zenekeres();
    $r = $k->uj('Rövid', '', 'e', 'ip', 3, []);
    $eredmeny = $k->talalat($r['azon'], 'yt', 'Intro', 79, 5, [], 0, null, true, false, false, 80);
    egyezik('elutasitva', $eredmeny['allapot']);
    igaz(str_contains($eredmeny['ok'], '1:20'));
}

function teszt_ip_kulcs_ipv6_tartomany(): void
{
    egyezik(Zenekeres::ipKulcs('2001:db8:1:2::5'), Zenekeres::ipKulcs('2001:db8:1:2:ffff::9'));
    igaz(Zenekeres::ipKulcs('2001:db8:1:3::5') !== Zenekeres::ipKulcs('2001:db8:1:2::5'));
    egyezik('', Zenekeres::ipKulcs('szerver'));
    egyezik(Zenekeres::ipKulcs('10.0.0.5'), Zenekeres::ipKulcs('::ffff:10.0.0.5'));
    igaz(Zenekeres::ipKulcs('::ffff:10.0.0.6') !== Zenekeres::ipKulcs('::ffff:10.0.0.5'));
    igaz(str_starts_with(Zenekeres::ipKulcs('10.0.0.5'), 'ip:'));
}

function teszt_helyi_talalat(): void
{
    $t = sys_get_temp_dir() . '/kfm-helyi-' . bin2hex(random_bytes(4));
    mkdir("{$t}/kert", 0777, true);
    mkdir("{$t}/zenek/magyar", 0777, true);
    touch("{$t}/zenek/magyar/Wellhello - Apuveded.mp3");
    touch("{$t}/kert/" . YouTube::kertFajlnev('Valaki - Dal (Official Video)'));
    egyezik("{$t}/kert/Valaki - Dal (Official Video).mp3", YouTube::helyiTalalat('Valaki - Dal (Official Video)', ["{$t}/kert", "{$t}/zenek"]));
    egyezik("{$t}/zenek/magyar/Wellhello - Apuveded.mp3", YouTube::helyiTalalat('WELLHELLO - Apuveded (Official Music Video)', ["{$t}/kert", "{$t}/zenek"]));
    egyezik(null, YouTube::helyiTalalat('Wellhello - Más', ["{$t}/kert", "{$t}/zenek"]));
    exec('rm -rf ' . escapeshellarg($t));
}

function teszt_uzemszunet_lezarja_a_kerest(): void
{
    $b = ['zenekeres' => true, 'zenekeres_uzemszunet' => 'terheles'];
    egyezik(false, Zenekeres::nyitva($b));
    egyezik(true, Zenekeres::nyitva(['zenekeres' => true, 'zenekeres_uzemszunet' => '']));
    egyezik(true, Zenekeres::nyitva(['zenekeres' => true, 'zenekeres_uzemszunet' => 'ismeretlen']));
    $v = (new ReflectionClass(Vezerlo::class))->newInstanceWithoutConstructor();
    $v->b = $b;
    try {
        $v->zenekeresUj('Queen', '', 'e', '1.2.3.4');
        egyezik('hiba', 'nincs hiba');
    } catch (KozgazFM\Hiba $h) {
        egyezik(Zenekeres::UZEMSZUNET['terheles'], $h->getMessage());
    }
}
