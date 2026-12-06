<?php

declare(strict_types=1);

use KozgazFM\Hatter;
use KozgazFM\Szam;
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
    $v->b = ['zenekeres' => true, 'zenekeres_auto' => true, 'kijelzo_cim' => 'Közgáz FM', 'zenekeres_napi' => 3,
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
    egyezik(['a1' => 1, 'a2' => 1], $sz->szavazatok->szamok());
    egyezik(6, (new ReflectionProperty($sz, 'nyugta'))->getValue($sz));
    $ny = (new ReflectionMethod($sz, 'nyilvanos'))->invoke($sz);
    egyezik(['a1'], $ny['eszkozok']->s1['szavaztam']);
    egyezik(4, $ny['eszkozok']->s1['szavazat_maradek']);
    egyezik(2, $ny['eszkozok']->e1['maradek']);
    $kuldendo = new ReflectionMethod($sz, 'kuldendo');
    $nyJson = json_encode($ny, JSON_UNESCAPED_UNICODE);
    $adat = $kuldendo->invoke($sz, [], $nyJson);
    egyezik(6, $adat['szavazat_nyugta']);
    igaz(isset($adat['nyilvanos']));
    (new ReflectionMethod($sz, 'kesz'))->invoke($sz, ['uj' => []], [], $nyJson);
    igaz(!isset($kuldendo->invoke($sz, [], $nyJson)['nyilvanos']));
}
